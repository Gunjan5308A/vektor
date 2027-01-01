"""2d animation generation pipeline — planner agent with context-scoped sub-agents (tools).

Flow:
    1. Accept user prompt (parameter or default).
    2. Planner agent orchestrates; delegates to sub-agent tools.
    3. Each sub-agent receives only the minimal context it needs.
    4. Write storyboard.json.
    5. Render via render.example_render storyboard.json.
    6. Copy scene/final_vid.mp4 to final_vid.mp4 (global), always overwriting.

Context rule: no sub-agent receives more than its row in AGENTS.md.
"""

from __future__ import annotations

from pathlib import Path
import argparse
import json
import re
import shutil
import subprocess
import sys
import time

from langchain_openai import ChatOpenAI
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.messages import SystemMessage, HumanMessage

from config import (
    ROOT_DIR,
    STORYBOARD_PATH,
    SCENE_DIR,
    FINAL_VIDEO_PATH,
    GENERATED_CODE_PATH,
    OLLAMA_HOST,
    OLLAMA_BASE_URL,
    OLLAMA_API_KEY,
    LLM_MODEL,
    VIDEO_MIN_DURATION,
    VIDEO_MAX_DURATION,
    WORDS_PER_MINUTE,
    RENDER_QUALITY,
    RENDER_TIMEOUT,
    DEFAULT_PROMPT,
    MAX_REFINE_ROUNDS,
    MAX_RENDER_RETRIES,
    MAX_STORYBOARD_RETRIES,
    TTS_ENABLED,
    TTS_MODEL,
    TTS_VOICE,
    TTS_OUTPUT_DIR,
)
from pipeline.llm_routing import plan_llm_2d
from pipeline.code_writer import (
    code_writer_llm,
    code_writer_llm_with_render,
    generate_storyboard_custom,
    reload_component_params,
    _review_explanation_quality,
    _estimate_duration,
    _call_llm,
    _has_placeholder_params,
    _parse_storyboard_json,
    _validate_scene_params,
)
from pipeline.tts import tts_client
from pipeline.context import get_storyboard_context
from prompts import workflow_router, storyboard_prompt
from manimate.registry import get as get_component, all_components
from manimate.components import load_all

# ---------------------------------------------------------------------------
# Planner agent LLM (shared, low temperature for deterministic routing)
# ---------------------------------------------------------------------------

_planner_llm = ChatOpenAI(
    model=LLM_MODEL,
    temperature=0,
    base_url=OLLAMA_BASE_URL,
    api_key=OLLAMA_API_KEY,
)


def _ensure_ollama_running(timeout: int = 30) -> bool:
    """Start ollama serve if the API is not reachable, wait up to timeout seconds."""
    import urllib.request

    def _reachable() -> bool:
        try:
            urllib.request.urlopen(OLLAMA_HOST + "/api/tags", timeout=2)
            return True
        except Exception:
            return False

    if _reachable():
        return True

    print("🔧 Ollama not reachable; starting ollama serve ...")
    subprocess.Popen(["ollama", "serve"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    deadline = time.time() + timeout
    while time.time() < deadline:
        if _reachable():
            print("   ✅ Ollama is up.")
            return True
        time.sleep(1)

    print(f"   ⚠️  Ollama did not become reachable within {timeout}s.")
    return False


# ---------------------------------------------------------------------------
# Sub-agent tools (each receives only minimal context)
# ---------------------------------------------------------------------------

def plan_tool(user_prompt: str) -> dict:
    """Sub-agent: planner.
    Receives: user prompt only.
    Returns: {engine, plan_text}.
    """
    plan = plan_llm_2d(user_prompt)
    data = plan.model_dump() if hasattr(plan, "model_dump") else dict(plan)
    return {
        "engine": data.get("engine", "2d"),
        "plan_text": data.get("plan", ""),
    }


def route_tool(user_prompt: str) -> str:
    """Sub-agent: router.
    Receives: user prompt + component catalog (names + params only). NOT the plan.
    Returns: "storyboard" | "code".
    """
    load_all()
    comps = []
    for comp in all_components():
        params_str = ", ".join(comp.params.keys()) or "none"
        comps.append(f"  - {comp.name}: {comp.description} (params: {params_str})")
    component_list = "\n".join(comps) if comps else "No components available."

    route_chain = ChatPromptTemplate.from_messages([
        ("system", workflow_router),
        ("user", "{text}"),
    ]) | _planner_llm

    route_input = f"""User wants to animate: {user_prompt}

Available components (use these if possible — only route to "code" if NO existing component can handle the request):
{component_list}

Decide: should this use an existing component from the list above ("storyboard"), or does it need a custom component ("code")? If any existing component can visualize the request, choose "storyboard"."""

    route_response = route_chain.invoke({"text": route_input})
    route = str(route_response.content).strip().lower()
    if "storyboard" in route:
        return "storyboard"
    if "code" in route:
        return "code"
    return "storyboard"


def _regenerate_storyboard_with_strict_instructions(
    plan_text: str, component_hint: str | None = None, previous_issues: list[str] | None = None
) -> dict | None:
    """Regenerate storyboard with explicit instructions to use plan content."""
    hint_text = ""
    if component_hint:
        hint_text = f"\n\nIMPORTANT: Include component '{component_hint}' in at least one scene."

    issues_text = ""
    if previous_issues:
        issues_text = (
            "\n\nPREVIOUS ATTEMPT HAD THESE PROBLEMS - FIX THEM ALL:\n"
            + "\n".join(f"- {issue}" for issue in previous_issues)
            + "\n\nDo NOT use generic placeholders like 'Item 1', 'Item 2', 'placeholder', etc.\n"
            "Use ACTUAL content from the plan in every param and narration field.\n"
        )

    strict_prompt = (
        get_storyboard_context(plan_text)
        + f"\n\n{hint_text}"
        + issues_text
        + "\n\nMake every scene specific to this plan. Use real names, numbers, formulas, and concepts."
    )

    response = _call_llm(storyboard_prompt, strict_prompt)

    from pipeline.code_writer import _parse_storyboard_json, _validate_scene_params

    data = _parse_storyboard_json(response)
    scenes = data.get("scenes", [])
    validated_scenes = []
    for scene in scenes:
        if not isinstance(scene, dict):
            continue
        if all(k in scene for k in ("component", "params", "duration", "narration")):
            corrected_params, had_missing = _validate_scene_params(
                scene["component"], scene.get("params", {})
            )
            if had_missing or _has_placeholder_params(corrected_params):
                continue
            duration = float(scene["duration"])
            narration = scene["narration"]
            if duration < 1.0:
                duration = 2.0
            validated_scenes.append({
                "component": scene["component"],
                "params": corrected_params,
                "duration": duration,
                "narration": narration,
            })

    if not validated_scenes:
        return None

    total_time = sum(s["duration"] for s in validated_scenes)
    title = data.get("title", "Animation")

    return {
        "title": title,
        "scenes": validated_scenes,
        "total_time": total_time,
    }


def storyboard_tool(plan_text: str, component_hint: str | None = None) -> dict:
    """Sub-agent: storyboard writer.
    Receives: plan + component catalog + video-structure guidance. NOT design docs.
    Returns: storyboard dict {title, scenes, total_time}.
    """
    reload_component_params()

    # Part A: Enrich context with video-structure guidance so the LLM breaks the
    # plan into multiple meaningful scenes instead of a single title card.
    structure_guidance = (
        "\n\nVIDEO STRUCTURE GUIDANCE:\n"
        "Break the plan into 4-6 scenes following this structure:\n"
        "  1. Overview/Title — introduce the topic and what the viewer will learn.\n"
        "  2. Key Concept 1 — explain the first main concept with specific details.\n"
        "  3. Key Concept 2 — explain the second main concept with specific details.\n"
        "  4. Process/Flow — show how things work step by step.\n"
        "  5. Summary/Takeaway — conclude with the key takeaway.\n"
        "Each scene must use SPECIFIC content from the plan (real names, numbers, formulas).\n"
        "Do NOT use generic placeholders like 'Item 1', 'Item 2', 'placeholder'.\n"
        "Ensure total duration is reasonable (15-45 seconds).\n"
    )
    enriched_plan = plan_text + structure_guidance

    storyboard = generate_storyboard_custom(enriched_plan, component_hint=component_hint)

    # Validate scenes use actual plan content, not generic placeholders.
    is_generic, issues = _scenes_are_generic(storyboard)
    if is_generic:
        for retry in range(2):
            storyboard = _regenerate_storyboard_with_strict_instructions(
                plan_text, component_hint=component_hint, previous_issues=issues
            )
            if storyboard is None:
                continue
            is_generic, issues = _scenes_are_generic(storyboard)
            if not is_generic:
                break

    # Explanation quality review.
    explanation_passed, explanation_feedback = _review_explanation_quality(
        plan_text, storyboard
    )
    if not explanation_passed:
        explanation_prompt = (
            f"The user asked: '{plan_text}'\n\n"
            f"The previous storyboard did not properly explain the answer. "
            f"Feedback: {explanation_feedback}\n\n"
            f"Regenerate the storyboard so that EACH scene's narration actually teaches/explains "
            f"a specific part of the answer. No generic labels. Use real concepts from the plan.\n"
            f"Plan: {plan_text}\n\n"
            f"Output VALID JSON only with scenes array."
        )
        explanation_response = _call_llm(storyboard_prompt, explanation_prompt)
        explanation_data = _parse_storyboard_json(explanation_response)
        explanation_scenes = explanation_data.get("scenes", [])
        explanation_validated = []
        for scene in explanation_scenes:
            if not isinstance(scene, dict):
                continue
            if all(k in scene for k in ("component", "params", "duration", "narration")):
                corrected_params, had_missing = _validate_scene_params(
                    scene["component"], scene.get("params", {})
                )
                if had_missing or _has_placeholder_params(corrected_params):
                    continue
                duration = float(scene["duration"])
                narration = scene["narration"]
                estimated = _estimate_duration(narration)
                if duration == 3.0 and narration.strip():
                    duration = estimated
                explanation_validated.append({
                    "component": scene["component"],
                    "params": corrected_params,
                    "duration": duration,
                    "narration": narration,
                })
        if explanation_validated:
            storyboard = {
                "title": explanation_data.get("title", "Animation"),
                "scenes": explanation_validated,
                "total_time": sum(s["duration"] for s in explanation_validated),
            }

    # Part B: Ensure minimum scene count so the video isn't just a title card.
    min_scenes = 3
    if len(storyboard.get("scenes", [])) < min_scenes:
        existing_scenes = storyboard.get("scenes", [])
        existing_titles = [s.get("component", "") for s in existing_scenes]
        expansion_prompt = (
            f"The user asked: '{plan_text}'\n\n"
            f"The current storyboard only has {len(existing_scenes)} scene(s): {existing_titles}.\n"
            f"Add more scenes to reach at least {min_scenes} scenes total. "
            f"Do NOT repeat components already used unless necessary. "
            f"Each new scene must use SPECIFIC content from the plan.\n"
            f"Output VALID JSON only with a full 'scenes' array (existing + new scenes).\n"
        )
        for _ in range(3):  # max 3 expansion attempts
            expansion_response = _call_llm(storyboard_prompt, expansion_prompt)
            expansion_data = _parse_storyboard_json(expansion_response)
            expansion_scenes = expansion_data.get("scenes", [])
            expansion_validated = []
            for scene in expansion_scenes:
                if not isinstance(scene, dict):
                    continue
                if all(k in scene for k in ("component", "params", "duration", "narration")):
                    corrected_params, had_missing = _validate_scene_params(
                        scene["component"], scene.get("params", {})
                    )
                    if had_missing or _has_placeholder_params(corrected_params):
                        continue
                    duration = float(scene["duration"])
                    narration = scene["narration"]
                    estimated = _estimate_duration(narration)
                    if duration == 3.0 and narration.strip():
                        duration = estimated
                    expansion_validated.append({
                        "component": scene["component"],
                        "params": corrected_params,
                        "duration": duration,
                        "narration": narration,
                    })
            if expansion_validated and len(expansion_validated) >= min_scenes:
                storyboard = {
                    "title": expansion_data.get("title", storyboard.get("title", "Animation")),
                    "scenes": expansion_validated,
                    "total_time": sum(s["duration"] for s in expansion_validated),
                }
                break

    return storyboard


def code_tool(plan_text: str) -> dict:
    """Sub-agent: code writer (custom component).
    Receives: plan + component docs. NOT full design docs.
    Returns: code result dict {template, docs, component_name, ...}.
    """
    result = code_writer_llm_with_render(plan_text)
    # If rendering failed, log a clear warning but still return the result
    # so the caller can decide what to do.
    if not result.get("render_passed"):
        print(f"   ⚠️  Code generation render failed: {result.get('render_error', 'unknown error')}")
    return result


# ---------------------------------------------------------------------------
# Helper: generic-scene detection
# ---------------------------------------------------------------------------

def _scenes_are_generic(storyboard: dict) -> tuple[bool, list[str]]:
    """Detect if storyboard scenes use generic placeholders instead of plan content."""
    scenes = storyboard.get("scenes", [])
    issues: list[str] = []

    generic_indicators = [
        "item 1", "item 2", "item 3",
        "placeholder", "example",
        "generic", "sample",
        "content here", "description here",
        "title here", "text here",
    ]

    for i, scene in enumerate(scenes):
        params = scene.get("params", {})
        narration = scene.get("narration", "")
        comp = scene.get("component", "")

        for pkey, pval in params.items():
            pval_str = str(pval).lower()
            if any(ind in pval_str for ind in generic_indicators):
                issues.append(f"Scene {i} ({comp}): param '{pkey}'={pval!r} is generic placeholder")

        narration_lower = narration.lower()
        if any(ind in narration_lower for ind in generic_indicators):
            issues.append(f"Scene {i} ({comp}): narration is generic: {narration[:60]!r}")

        if not params or (isinstance(params, dict) and not any(params.values())):
            issues.append(f"Scene {i} ({comp}): no meaningful params provided")

        if len(narration.strip()) < 10:
            issues.append(f"Scene {i} ({comp}): narration too short: {narration!r}")

    return (len(issues) > 0, issues)


# ---------------------------------------------------------------------------
# Design principles for educational animation review
# ---------------------------------------------------------------------------

DESIGN_PRINCIPLES = """
DESIGN PRINCIPLES FOR EDUCATIONAL ANIMATIONS:

1. Teaches, doesn't just label: Each scene's narration must explain a concept,
   not just name it. Use complete sentences that teach something specific.
2. Uses actual plan content: Every param and narration must use real names,
   numbers, formulas, and concepts from the user's plan. No generic placeholders
   like "Item 1", "Item 2", "example", "placeholder", "content here".
3. Logical flow: Scenes should follow a clear structure — overview → key concepts
   → process/flow → summary/takeaway. The viewer should follow step by step.
4. Visual clarity: Use theme colors consistently (theme.ACCENT, theme.GOOD,
   theme.MUTED, theme.PANEL, theme.FG). No hex colors. Clean layout, proper spacing.
5. Educational pacing: Total video length 15-45 seconds. Each scene should have
   sufficient duration for the viewer to absorb the content.
6. Component appropriateness: Use the right component for each concept. Don't
   force complex ideas into title_card when flowchart/equation would be clearer.
7. Accessibility: Text readable, colors with sufficient contrast, animations
   not too rapid to follow.
8. Single responsibility: Each scene teaches ONE concept clearly.
"""


def review_tool(
    artifact_type: str,
    artifact: str | dict,
    plan_text: str,
    design_principles: str = DESIGN_PRINCIPLES,
) -> dict:
    """Sub-agent: design reviewer.

    Receives: artifact (code or storyboard) + plan + design principles.
    Returns: {passed: bool, feedback: str}.
    """
    if artifact_type == "code":
        system_prompt = """You are a design reviewer for educational animations. Review the provided Manim component code against the design principles below.

DESIGN PRINCIPLES:
{design_principles}

PLAN (context for what the code should teach):
{plan_text}

CODE TO REVIEW:
{artifact}

Check for these design issues:
- Does the code teach the concept clearly, or just show visuals without explanation?
- Does it use actual plan content (real names, numbers, formulas) or generic placeholders?
- Is the visual structure logical and easy to follow?
- Are theme colors used consistently (no hex colors)?
- Is the pacing appropriate (not too fast, not too slow)?
- Is the component appropriate for the concept being taught?
- Is the code clean, well-structured, and follows the @component pattern?

Output format: PASS if all design checks pass; otherwise FAIL followed by a bulleted list of specific design issues found. No markdown fences."""

        user_prompt = f"Review this code against the design principles:\n\n{artifact}"

    elif artifact_type == "storyboard":
        system_prompt = """You are a design reviewer for educational animations. Review the provided storyboard against the design principles below.

DESIGN PRINCIPLES:
{design_principles}

PLAN (context for what the storyboard should teach):
{plan_text}

STORYBOARD TO REVIEW:
{artifact}

Check for these design issues:
- Does each scene's narration actually explain a concept, not just label it?
- Do scenes use actual plan content (real names, numbers, formulas) or generic placeholders?
- Is the scene structure logical (overview → concepts → process → summary)?
- Is total duration reasonable (15-45 seconds)?
- Are narrations complete sentences that teach something?
- Is each scene teaching one concept clearly?
- Are components appropriate for what they're teaching?

Output format: PASS if all design checks pass; otherwise FAIL followed by a bulleted list of specific design issues found. No markdown fences."""

        user_prompt = f"Review this storyboard against the design principles:\n\n{json.dumps(artifact, indent=2)}"

    else:
        return {"passed": False, "feedback": f"Unknown artifact type: {artifact_type}"}

    full_prompt = system_prompt.format(
        design_principles=design_principles,
        plan_text=plan_text,
        artifact=artifact if isinstance(artifact, str) else json.dumps(artifact, indent=2),
    )

    response = _call_llm(full_prompt, user_prompt)
    passed = response.strip().upper().startswith("PASS")

    return {"passed": passed, "feedback": response}


# ---------------------------------------------------------------------------
# Planner agent — orchestrator only
# ---------------------------------------------------------------------------

class PlannerAgent:
    """Orchestrates the video pipeline by delegating to context-scoped sub-agents (tools).

    The planner never writes code or storyboards itself. It decides the route
    and calls the appropriate sub-agent tool, passing only the minimal context
    each sub-agent needs for its specific task.
    """

    def __init__(self, verbose: bool = False):
        self.verbose = verbose

    def run(self, user_prompt: str | None = None, verbose: bool | None = None) -> None:
        """Main orchestrator entry point.

        Steps:
          1. plan_tool        -> plan (engine + plan_text)
          2. route_tool       -> route (storyboard | code)
          3. storyboard_tool  -> storyboard JSON
          4. code_tool        -> custom component (if route == "code")
          5. storyboard_tool  -> regenerate storyboard with custom component hint
          6. duration adjust  -> enforce min/max video length
          7. missing components -> generate + register any missing components
          8. TTS              -> synthesize per-scene audio
          9. render           -> render storyboard.json to video
          10. copy            -> copy scene/final_vid.mp4 to root final_vid.mp4
        """
        if verbose is not None:
            self.verbose = verbose
        if user_prompt is None:
            user_prompt = DEFAULT_PROMPT

        if self.verbose:
            print(f"🚀 Planner agent starting for prompt: {user_prompt!r}")

        # 0. Ensure Ollama is running.
        if not _ensure_ollama_running():
            print("❌ Cannot proceed without Ollama. Start it with: ollama serve")
            sys.exit(1)

        # 1. Plan tool — receives only the user prompt.
        if self.verbose:
            print("🧠 [planner] calling plan_tool ...")
        plan_result = plan_tool(user_prompt)
        engine = plan_result["engine"]
        plan_text = plan_result["plan_text"]
        if self.verbose:
            print(f"   engine={engine!r}")
            print(f"   plan={plan_text!r}")

        if engine != "2d":
            if self.verbose:
                print(f"⚠️  Engine is {engine!r}, expected 2d; continuing with 2d path.")

        # 2. Route tool — receives user prompt + component catalog. NOT the plan.
        if self.verbose:
            print("🔀 [planner] calling route_tool ...")
        route = route_tool(user_prompt)
        if self.verbose:
            print(f"   route={route!r}")

        # 3. Delegate to sub-agents based on route.
        storyboard: dict | None = None
        code_result: dict | None = None

        if route == "storyboard":
            if self.verbose:
                print("🎬 [planner] calling storyboard_tool ...")
            storyboard = storyboard_tool(plan_text)

            # Review storyboard against design principles.
            if self.verbose:
                print("🔍 [planner] calling review_tool (storyboard) ...")
            review = review_tool("storyboard", storyboard, plan_text)
            if self.verbose:
                print(f"   review passed={review['passed']}")
            if not review["passed"]:
                if self.verbose:
                    print(f"   📋 Review feedback: {review['feedback'][:200]}...")
                for round_num in range(3):
                    regen_prompt = (
                        f"The previous storyboard failed design review. Feedback:\n"
                        f"{review['feedback']}\n\n"
                        f"Please regenerate the storyboard fixing all the design issues "
                        f"mentioned above.\n\nPlan: {plan_text}"
                    )
                    storyboard = generate_storyboard_custom(regen_prompt)
                    review = review_tool("storyboard", storyboard, plan_text)
                    if self.verbose:
                        print(f"   review round {round_num + 1} passed={review['passed']}")
                    if review["passed"]:
                        break

        else:
            # Code path — custom component not in catalog.
            if self.verbose:
                print("💻 [planner] calling code_tool ...")
            code_result = code_tool(plan_text)
            component_name = code_result.get("component_name", "component")

            # Review custom component code against design principles.
            if self.verbose:
                print("🔍 [planner] calling review_tool (code) ...")
            review = review_tool("code", code_result["template"], plan_text)
            if self.verbose:
                print(f"   review passed={review['passed']}")
            if not review["passed"]:
                if self.verbose:
                    print(f"   📋 Review feedback: {review['feedback'][:200]}...")
                for round_num in range(3):
                    regen_prompt = (
                        f"The previous code failed design review. Feedback:\n"
                        f"{review['feedback']}\n\n"
                        f"Please regenerate the code fixing all the design issues "
                        f"mentioned above.\n\nPlan: {plan_text}"
                    )
                    code_result = code_writer_llm_with_render(regen_prompt)
                    component_name = code_result.get("component_name", component_name)
                    review = review_tool("code", code_result["template"], plan_text)
                    if self.verbose:
                        print(f"   review round {round_num + 1} passed={review['passed']}")
                    if review["passed"]:
                        break

            docs = code_result.get("docs", "")
            if docs:
                if self.verbose:
                    print(f"   📄 Component docs ({len(docs)} chars) generated.")

            if self.verbose:
                print(f"   ✅ Registered custom component: {component_name} "
                      f"(review={code_result.get('review_passed')}, "
                      f"render={code_result.get('render_passed')})")
                if code_result.get("render_error"):
                    print(f"   ⚠️  Render warning: {code_result['render_error'][:200]}")
                print("🎬 [planner] calling storyboard_tool with component_hint ...")

            storyboard = storyboard_tool(
                plan_text + "\n\n" + docs,
                component_hint=component_name,
            )

            # Review storyboard against design principles.
            if self.verbose:
                print("🔍 [planner] calling review_tool (storyboard) ...")
            review = review_tool("storyboard", storyboard, plan_text)
            if self.verbose:
                print(f"   review passed={review['passed']}")
            if not review["passed"]:
                if self.verbose:
                    print(f"   📋 Review feedback: {review['feedback'][:200]}...")
                for round_num in range(3):
                    regen_prompt = (
                        f"The previous storyboard failed design review. Feedback:\n"
                        f"{review['feedback']}\n\n"
                        f"Please regenerate the storyboard fixing all the design issues "
                        f"mentioned above.\n\nPlan: {plan_text}\n\nDocs: {docs}"
                    )
                    storyboard = generate_storyboard_custom(regen_prompt, component_hint=component_name)
                    review = review_tool("storyboard", storyboard, plan_text)
                    if self.verbose:
                        print(f"   review round {round_num + 1} passed={review['passed']}")
                    if review["passed"]:
                        break

        # 4. Write storyboard.json.
        if storyboard is None:
            raise RuntimeError("No storyboard was produced by the pipeline.")
        out = Path("storyboard.json")
        out.write_text(json.dumps(storyboard, indent=2))
        if self.verbose:
            print(f"📝 [planner] wrote storyboard to {out}")

        # 5. Duration adjustment (min/max video length).
        total_duration = sum(s.get("duration", 3.0) for s in storyboard.get("scenes", []))
        min_duration = VIDEO_MIN_DURATION
        max_duration = VIDEO_MAX_DURATION
        if total_duration < min_duration:
            if self.verbose:
                print(f"⚠️  Video too short ({total_duration:.1f}s). Extending to {min_duration}s...")
            if total_duration > 0:
                scale = min_duration / total_duration
                for s in storyboard.get("scenes", []):
                    s["duration"] = s.get("duration", 3.0) * scale
                total_duration = sum(s.get("duration", 3.0) for s in storyboard.get("scenes", []))
            if total_duration > max_duration:
                scenes_sorted = sorted(
                    storyboard.get("scenes", []),
                    key=lambda s: s.get("duration", 3.0),
                    reverse=True,
                )
                excess = total_duration - max_duration
                for s in scenes_sorted:
                    if excess <= 0:
                        break
                    reduce = min(excess, s["duration"] - 2.0)
                    s["duration"] = max(2.0, s["duration"] - reduce)
                    excess -= reduce
            out.write_text(json.dumps(storyboard, indent=2))
            if self.verbose:
                final_duration = sum(s.get("duration", 3.0) for s in storyboard.get("scenes", []))
                storyboard["total_time"] = final_duration
                print(f"   ✅ Adjusted video length to {final_duration:.1f}s")

        # 6. Missing components — generate + register any not in the registry.
        used_components = {s.get("component") for s in storyboard.get("scenes", [])}
        missing_components = sorted(
            c for c in used_components
            if c and get_component(c) is None
        )
        if missing_components:
            if self.verbose:
                print(f"🔧 [planner] missing components detected: {missing_components}")
            for comp_name in missing_components:
                scene_for_comp = next(
                    (s for s in storyboard["scenes"] if s.get("component") == comp_name),
                    None,
                )
                scene_desc = (
                    scene_for_comp.get("narration", "")
                    if scene_for_comp
                    else f"Create a {comp_name} component for: {plan_text}"
                )
                if self.verbose:
                    print(f"   💻 [planner] calling code_tool for custom component: {comp_name}")
                code_result = code_tool(scene_desc)
                example_match = re.search(
                    r'example\s*=\s*(\{.*?\})',
                    code_result["template"],
                    re.DOTALL,
                )
                example_params = {}
                if example_match:
                    try:
                        example_params = json.loads(example_match.group(1))
                    except json.JSONDecodeError:
                        pass
                for s in storyboard["scenes"]:
                    if s.get("component") == comp_name:
                        # Update scene to use the actual registered component name
                        # (the LLM may name it differently in @component vs storyboard).
                        actual_name = code_result.get("component_name", comp_name)
                        if self.verbose:
                            print(f"      🔗 Updating scene '{comp_name}' -> '{actual_name}'")
                        s["component"] = actual_name
                        s["params"] = example_params if example_params else s.get("params", {})
                if self.verbose:
                    print(f"   ✅ Component '{comp_name}' registered "
                          f"(review={code_result.get('review_passed')}, "
                          f"render={code_result.get('render_passed')})")
                    if code_result.get("render_error"):
                        print(f"   ⚠️  Render warning: {code_result['render_error'][:200]}")
            out.write_text(json.dumps(storyboard, indent=2))

        # 7. TTS — synthesize per-scene narration audio.
        if TTS_ENABLED and tts_client.is_available():
            if self.verbose:
                print("🔊 [planner] synthesizing TTS audio for scenes ...")
            storyboard["scenes"] = tts_client.synthesize_scenes(storyboard.get("scenes", []))
            out.write_text(json.dumps(storyboard, indent=2))
            if self.verbose:
                narrated = sum(1 for s in storyboard.get("scenes", []) if s.get("audio_available"))
                print(f"   ✅ TTS audio generated for {narrated}/{len(storyboard.get('scenes', []))} scenes")
        elif TTS_ENABLED and not tts_client.is_available():
            if self.verbose:
                print("⚠️  TTS enabled but no model available. Download a TTS model and set TTS_MODEL in config.py.")

        # 8. Render via render.example_render storyboard.json.
        if self.verbose:
            print("🎞️  [planner] rendering storyboard.json ...")
        render_cmd = ["python", "-m", "render.example_render", "storyboard.json"]
        result = subprocess.run(render_cmd, capture_output=True, text=True, timeout=RENDER_TIMEOUT)
        print(result.stdout)
        if result.stderr:
            print("STDERR:", result.stderr[:1000])
        if result.returncode != 0:
            print(f"⚠️  Render command exited with code {result.returncode}")

        # 9. Copy scene/final_vid.mp4 to root final_vid.mp4, always overwriting.
        if self.verbose:
            print("📋 [planner] copying final video ...")
        global_final = Path("final_vid.mp4")
        scene_final = Path("scene/final_vid.mp4")
        if scene_final.exists():
            shutil.copyfile(scene_final, global_final)
            if self.verbose:
                print(f"✅ Final video at {global_final.resolve()}")
        else:
            print(f"   ⚠️  {scene_final} not found; nothing to copy.")

        if self.verbose:
            print("🎉 Planner agent complete.")


# ---------------------------------------------------------------------------
# Backward-compatible main() — delegates to PlannerAgent
# ---------------------------------------------------------------------------

def main(prompt: str | None = None, verbose: bool = False) -> None:
    """Backward-compatible entry point. Delegates to PlannerAgent."""
    agent = PlannerAgent(verbose=verbose)
    agent.run(user_prompt=prompt, verbose=verbose)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="2d animation generation pipeline")
    parser.add_argument("prompt", nargs="?", default=None,
                        help="User prompt describing the animation (default: neural network explainer)")
    parser.add_argument("--verbose", "-v", action="store_true",
                        help="Show detailed step-by-step output")
    args = parser.parse_args()
    main(args.prompt, args.verbose)
