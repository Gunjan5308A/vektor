"""Code writer and storyboard generator for animation pipeline."""

from __future__ import annotations

import json
import re
import importlib
import subprocess
import sys
from pathlib import Path

from langchain_openai import ChatOpenAI

# Import config values
from config import (
    OLLAMA_BASE_URL,
    OLLAMA_API_KEY,
    LLM_MODEL,
    WORDS_PER_MINUTE,
    ROOT_DIR,
    GENERATED_CODE_PATH,
)

from langchain_core.messages import HumanMessage, SystemMessage

# Import prompts from the prompts module at the repo root.
try:  # relative import when pipeline is treated as a package
    from ..prompts import code_writer as code_writer_prompt
    from ..prompts import review as review_prompt
    from ..prompts import storyboard_prompt as storyboard_prompt_text
    from ..prompts import explanation_review as explanation_review_prompt
except ImportError:  # fallback to absolute import (root on sys.path)
    from prompts import code_writer as code_writer_prompt
    from prompts import review as review_prompt
    from prompts import storyboard_prompt as storyboard_prompt_text
    from prompts import explanation_review as explanation_review_prompt


# Configure Ollama LLM via OpenAI-compatible endpoint.
llm = ChatOpenAI(
    model=LLM_MODEL,
    temperature=0,
    base_url=OLLAMA_BASE_URL,
    api_key=OLLAMA_API_KEY,
)

# Import component registry for storyboard param validation and custom component loading.
try:  # relative import when pipeline is treated as a package
    from ..components_registry import COMPONENT_PARAMS
except ImportError:  # fallback: build from manimate registry at import time
    try:
        from manimate.components import load_all as _load_all
        from manimate.registry import all_components as _all_components, get as _get_component
        _COMPONENT_PARAMS: dict[str, dict] = {}
        _load_all()
        for _comp in _all_components():
            for _pname, _p in _comp.params.items():
                _COMPONENT_PARAMS.setdefault(_comp.name, {})[_pname] = {
                    "type": _p.type,
                    "required": _p.required,
                    "default": _p.default,
                }
        COMPONENT_PARAMS = _COMPONENT_PARAMS
    except Exception:
        COMPONENT_PARAMS = {}


def reload_component_params() -> None:
    """Rebuild COMPONENT_PARAMS from the live manimate registry.

    Call this after writing new component code so storyboard validation
    knows about newly registered components.
    """
    global COMPONENT_PARAMS
    try:
        from manimate.components import load_all as _load_all
        from manimate.registry import all_components as _all_components
        _COMPONENT_PARAMS: dict[str, dict] = {}
        _load_all()
        for _comp in _all_components():
            for _pname, _p in _comp.params.items():
                _COMPONENT_PARAMS.setdefault(_comp.name, {})[_pname] = {
                    "type": _p.type,
                    "required": _p.required,
                    "default": _p.default,
                }
        COMPONENT_PARAMS = _COMPONENT_PARAMS
    except Exception:
        COMPONENT_PARAMS = {}


def register_custom_component(code: str, component_name: str) -> Path:
    """Write generated Manim component code and register it with the renderer.

    Writes the code to manimate/generated.py, imports the module so its
    @component decorator runs, then reloads the component registry so the
    render pipeline can discover and render the new component.

    Args:
        code: The Python code string for the component.
        component_name: The @component name.

    Returns:
        The path to the written file.
    """
    gen_path = write_custom_component(code, component_name)

    # Import the generated module so its @component decorator runs and
    # registers the component in the global registry.
    module_name = "manimate.generated"
    if module_name in sys.modules:
        del sys.modules[module_name]
    importlib.import_module(module_name)

    # Reset load_all's guard and reload so the renderer discovers the new component.
    from manimate.components import _loaded as _loaded_flag
    import manimate.components as _components_mod
    _components_mod._loaded = False

    from manimate.components import load_all as _load_all
    _load_all()

    # Also refresh COMPONENT_PARAMS for storyboard validation.
    reload_component_params()

    return gen_path


def write_custom_component(code: str, component_name: str) -> Path:
    """Write generated Manim component code to manimate/generated.py.

    Args:
        code: The Python code string for the component.
        component_name: The @component name (used for the file/storyboard ref).

    Returns:
        The path to the written file.
    """
    gen_path = GENERATED_CODE_PATH
    gen_path.parent.mkdir(parents=True, exist_ok=True)
    # Remove any existing block for this component name to avoid duplicates,
    # then append the new block. This prevents stale broken code from
    # accumulating across retries.
    component_block = "\n" + code.strip() + "\n"
    if gen_path.exists():
        existing = gen_path.read_text()
        # Remove any previous @component block with the same name.
        pattern = rf'\n@component\(\s*"{re.escape(component_name)}"[\s\S]*?(?=\n@component\(|\nfrom manim|\Z)'
        existing = re.sub(pattern, '', existing)
        existing = existing.rstrip() + "\n"
        gen_path.write_text(existing + component_block)
    else:
        gen_path.write_text(component_block)
    # Register the module so it can be imported by the renderer
    module_name = "manimate.generated"
    if module_name in sys.modules:
        del sys.modules[module_name]
    return gen_path


def _estimate_duration(narration: str, min_sec: float = 2.0, max_sec: float = 6.0) -> float:
    """Estimate scene duration from narration word count (~150 words/minute).

    Args:
        narration: The scene's voice-over text.
        min_sec: Minimum duration regardless of word count.
        max_sec: Maximum duration regardless of word count.

    Returns:
        Estimated duration in seconds, clamped to [min_sec, max_sec].
    """
    word_count = len(narration.split())
    seconds = (word_count / WORDS_PER_MINUTE) * 60.0
    return max(min_sec, min(max_sec, seconds))


def _validate_scene_params(component: str, params: dict) -> tuple[dict, bool]:
    """Validate and correct scene params against the component registry schema.

    Returns (corrected_params, had_missing_required). The flag is True if any
    required param was missing and had to be filled with a default.
    """
    if component not in COMPONENT_PARAMS:
        return params, False
    schema = COMPONENT_PARAMS[component]
    corrected: dict = {}
    had_missing_required = False
    TYPE_DEFAULTS = {
        "string": "",
        "integer": 0,
        "number": 0.0,
        "boolean": False,
        "string[]": [],
        "number[]": [],
    }
    TYPE_CHECKERS = {
        "string": lambda v: isinstance(v, str) and v.strip() != "",
        "integer": lambda v: isinstance(v, int) and not isinstance(v, bool),
        "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
        "boolean": lambda v: isinstance(v, bool),
        "string[]": lambda v: isinstance(v, list) and len(v) > 0 and all(isinstance(x, str) and x.strip() != "" for x in v),
        "number[]": lambda v: isinstance(v, list) and len(v) > 0 and all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in v),
    }
    for pname, pinfo in schema.items():
        if pname in params:
            val = params[pname]
            # Type coercion: try to convert strings to expected types
            if pinfo["type"] == "integer" and isinstance(val, str):
                try:
                    val = int(val)
                except (ValueError, TypeError):
                    val = 0
            elif pinfo["type"] == "number" and isinstance(val, str):
                try:
                    val = float(val)
                except (ValueError, TypeError):
                    val = 0.0
            checker = TYPE_CHECKERS.get(pinfo["type"])
            if checker is not None and not checker(val):
                # Wrong type or empty value after coercion -> treat as missing required
                corrected[pname] = TYPE_DEFAULTS.get(pinfo["type"], "")
                had_missing_required = True
                continue
            corrected[pname] = val
        elif not pinfo["required"] and pinfo["default"] is not None:
            corrected[pname] = pinfo["default"]
        elif pinfo["required"]:
            had_missing_required = True
            corrected[pname] = TYPE_DEFAULTS.get(pinfo["type"], "")
    for pname, val in params.items():
        if pname not in corrected:
            corrected[pname] = val
    return corrected, had_missing_required


def _has_placeholder_params(params: dict) -> bool:
    """Check if any param values look like placeholder text (e.g., "Item 1", "Item 2")."""
    placeholder_indicators = ["item 1", "item 2", "item 3", "placeholder", "example", "example text"]
    for pname, val in params.items():
        if isinstance(val, str):
            val_lower = val.lower().strip()
            if not val_lower or any(ind in val_lower for ind in placeholder_indicators):
                return True
        elif isinstance(val, list):
            if not val or any(isinstance(x, str) and x.strip().lower() in placeholder_indicators for x in val):
                return True
    return False


def extract_code_from_response(text: str) -> str:
    """Strip markdown code fences and LLM artifacts from a response."""
    # Strip markdown fences
    pattern = r"```(?:python)?\s*\n?(.*?)\n?```"
    match = re.search(pattern, text, re.DOTALL)
    if match:
        text = match.group(1).strip()
    else:
        text = text.strip()

    # Remove LLM artifacts like <unused56>, <unused123>, etc.
    text = re.sub(r"<unused\d+>", "", text)

    # Remove lines that are just artifacts (start with < and end with >)
    lines = text.split("\n")
    cleaned = []
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("<") and stripped.endswith(">") and len(stripped) > 2:
            continue  # Skip artifact lines
        cleaned.append(line)
    return "\n".join(cleaned).strip()


def _call_llm(system_prompt: str, user_prompt: str) -> str:
    """Invoke the LLM with a system prompt and user prompt, return content string."""
    response = llm.invoke([
        SystemMessage(content=system_prompt),
        HumanMessage(content=user_prompt),
    ])
    if hasattr(response, "content"):
        return response.content
    return str(response)


# Hardcoded fallback (the previous neural_network implementation).
_FALLBACK_CODE = '''from __future__ import annotations

from manim import *

from ...ctx import Ctx, label
from ... import theme
from ...registry import Param as P, component


@component(
    "neural_network",
    "A neural network visualization with layers and signal flow",
    {
        "layers": {"type": "integer", "description": "Number of layers (2-5)", "default": 3},
        "neurons": {"type": "integer", "description": "Neurons per layer", "default": 4},
        "activation": {"type": "string", "description": "Activation function", "default": "relu"},
    },
    {"layers": 3, "neurons": 4, "activation": "relu"},
    domain="computer-science",
)
def neural_network(ctx: Ctx, layers: int = 3, neurons: int = 4, activation: str = "relu") -> None:
    \"\"\"Visualize a neural network with layers and activation function.\"\"\"
    # Create layer groups
    layer_groups = []
    for i in range(layers):
        neurons_group = VGroup(*[
            Circle(radius=0.4, color=theme.ACCENT, stroke_width=4, fill_color=theme.PANEL, fill_opacity=1)
            for _ in range(neurons)
        ]).arrange(DOWN, buff=0.5)
        layer_groups.append(neurons_group)
    
    # Arrange layers horizontally with some spacing
    layers_arranged = VGroup(*[
        layer_group.shift((i - (layers - 1) / 2) * 3 * RIGHT)
        for i, layer_group in enumerate(layer_groups)
    ])
    
    # Connect neurons between adjacent layers
    connections = VGroup()
    for i in range(len(layer_groups) - 1):
        left_layer = layer_groups[i]
        right_layer = layer_groups[i + 1]
        for left_node in left_layer:
            for right_node in right_layer:
                connections.add(
                    Line(left_node.get_right(), right_node.get_left(), 
                         color=theme.MUTED, stroke_width=2, opacity=0.5)
                )
    
    # Animate
    group = VGroup(*layer_groups, connections)
    ctx.fit(group)
    
    ctx.play(FadeIn(group), run_time=2.0)
    ctx.wait(1.0)
'''

_FALLBACK_DOCS = """# Neural Network Component

This component visualizes a neural network with layers and activation function.

**Parameters:**
- `layers`: Number of layers (2-5)
- `neurons`: Neurons per layer (1-8)  
- `activation`: Activation function (relu, sigmoid, tanh)

**Example:**
```python
from manim import *

neural_network(layers=3, neurons=4, activation="relu")
```"""

_FALLBACK_SCENES = [
    {"component": "title_card", "params": {"title": "Neural Networks", "subtitle": "How they work"}, "duration": 3.0, "narration": "Let's explore how neural networks process information."},
    {"component": "flowchart", "params": {"steps": ["Input", "Hidden Layer", "Output"], "title": "Network Architecture"}, "duration": 3.0, "narration": "Data flows from input through hidden layers to output."},
    {"component": "neural_network", "params": {"layers": [4, 8, 4], "forward_pass": True}, "duration": 4.0, "narration": "Each neuron processes signals and passes them forward."},
    {"component": "callout", "params": {"text": "Weights adjust during training to minimize error.", "kind": "takeaway"}, "duration": 2.0, "narration": "The network learns by adjusting its weights."},
]


def _fallback_result() -> dict:
    """Return the hardcoded neural_network fallback result."""
    return {
        "template": _FALLBACK_CODE,
        "docs": _FALLBACK_DOCS,
        "component_name": "neural_network",
        "review_passed": False,
        "render_passed": False,
    }


def _review_failed(review_text: str) -> bool:
    """Heuristically determine whether a review response indicates failure."""
    text = review_text.lower()
    indicators = ["fail", "invalid", "error", "incorrect", "does not", "problem", "issue", "broken"]
    return any(indicator in text for indicator in indicators)


def _review_explanation_failed(review_text: str) -> bool:
    """Heuristically determine whether an explanation review indicates failure."""
    text = review_text.lower()
    indicators = ["fail", "invalid", "error", "incorrect", "does not", "problem", "issue", "broken", "vague", "unclear", "missing"]
    return any(indicator in text for indicator in indicators)


def _review_explanation_quality(question: str, storyboard: dict) -> tuple[bool, str]:
    """Review whether the storyboard properly explains the user's question.

    Returns (passed, feedback).
    """
    scenes_json = json.dumps(storyboard.get("scenes", []), indent=2)
    prompt = (
        f"User's question: {question}\n\n"
        f"Storyboard scenes:\n{scenes_json}"
    )
    response = _call_llm(explanation_review_prompt, prompt)
    return (not _review_explanation_failed(response)), response


def _build_docs(code: str) -> str:
    """Build a short docs string for the generated code."""
    name_match = re.search(r'@component\(\s*"([^"]+)"', code)
    comp_name = name_match.group(1) if name_match else "component"
    return f"""# {comp_name.replace('_', ' ').title()} Component

Generated Manim component.

```python
{code}
```"""


def code_writer_llm(plan: str, max_refine_rounds: int = 3) -> dict:
    """Generate Manim Python code for a given animation plan.

    Calls the Ollama LLM (gemma4:e2b) with the code_writer system prompt plus the
    plan, extracts the Python code, reviews it with the review prompt, and runs a
    review->refine loop until the code passes review or max_refine_rounds is reached.
    Falls back to the hardcoded neural_network code if the LLM is unavailable or errors.

    Args:
        plan: Text description of the animation plan.
        max_refine_rounds: Maximum number of review-refine iterations.

    Returns:
        Dict with 'template' (Python code), 'docs' (documentation),
        'component_name' (the @component name extracted from the code), and
        'review_passed' (whether the final code passed review).
    """
    try:
        # Initial code generation.
        response = _call_llm(code_writer_prompt, f"Generate Manim Python code for the following animation plan:\n\n{plan}")
        code = extract_code_from_response(response)

        # Review-refine loop.
        review_passed = False
        review_feedback = ""
        for round_num in range(max_refine_rounds + 1):
            review_response = _call_llm(review_prompt, f"Review the following Manim Python code:\n\n{code}")
            if not _review_failed(review_response):
                review_passed = True
                review_feedback = review_response
                break

            review_feedback = review_response
            if round_num < max_refine_rounds:
                # Refine based on review feedback.
                retry_response = _call_llm(
                    code_writer_prompt,
                    f"The previous code failed review. Feedback:\n{review_feedback}\n\n"
                    f"Original plan:\n{plan}\n\n"
                    f"Please regenerate the code fixing all the issues mentioned above.",
                )
                code = extract_code_from_response(retry_response)

        docs = _build_docs(code)

        # Extract component name, write to disk, and register so the renderer can load it.
        name_match = re.search(r'@component\(\s*"([^"]+)"', code)
        component_name = name_match.group(1) if name_match else "component"
        register_custom_component(code, component_name)

        return {
            "template": code,
            "docs": docs,
            "component_name": component_name,
            "review_passed": review_passed,
            "review_feedback": review_feedback,
        }

    except Exception:
        # LLM unavailable or errored -> fall back to hardcoded neural_network code.
        return _fallback_result()


def render_component_standalone(component_name: str, params: dict | None = None, seconds: float = 3.0) -> tuple[bool, str]:
    """Render a single registered component standalone to verify it works.

    Runs `manim preview.py PreviewScene` with the component's env vars and checks
    whether an MP4 is produced. Returns (success, error_message).
    """
    import tempfile
    import shutil
    from pathlib import Path

    try:
        _load_all()
        comp = _get_component(component_name)
        if comp is None:
            return False, f"Component '{component_name}' not found in registry."

        quality_flag = "-ql"
        media_dir = Path(tempfile.mkdtemp(prefix="manim_standalone_"))

        env = {
            **{"PYTHONPATH": str(Path(__file__).resolve().parents[1])},
            "PATH": "/usr/bin:/bin",
            "MANIMATER_COMPONENT": component_name,
            "MANIMATER_SECONDS": str(seconds),
            "MANIMATER_PARAMS": json.dumps(params) if params else "",
        }

        preview_script = str(Path(__file__).resolve().parents[1] / "manimater-components" / "manimate" / "preview.py")

        cmd = [
            sys.executable, "-m", "manim",
            quality_flag,
            "--media_dir", str(media_dir),
            "-o", component_name,
            preview_script,
            "PreviewScene",
        ]

        proc = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=120)
        videos = sorted(media_dir.rglob(f"{component_name}.mp4"))
        shutil.rmtree(media_dir, ignore_errors=True)

        if proc.returncode != 0 or not videos:
            return False, proc.stderr[-500:] if proc.stderr else "No video produced."

        return True, ""

    except Exception as exc:
        return False, str(exc)


def code_writer_llm_with_render(plan: str, max_refine_rounds: int = 3, max_render_retries: int = 2) -> dict:
    """Generate Manim code with a full review->refine->render->refine loop.

    This is the complete pipeline for custom template creation:
    1. Generate code via LLM.
    2. Review -> refine loop (max_refine_rounds).
    3. Register component.
    4. Render standalone to verify it works.
    5. If rendering fails, refine based on render error and retry (max_render_retries).

    Args:
        plan: Text description of the animation plan.
        max_refine_rounds: Max review-refine iterations before render test.
        max_render_retries: Max render-fail -> refine iterations.

    Returns:
        Dict with 'template', 'docs', 'component_name', 'review_passed',
        'render_passed', 'review_feedback', 'render_error'.
    """
    try:
        # Step 1: Generate + review-refine.
        result = code_writer_llm(plan, max_refine_rounds=max_refine_rounds)
        code = result["template"]
        component_name = result["component_name"]

        # Step 2: Render standalone to verify it actually works.
        render_passed = False
        render_error = ""
        for render_try in range(max_render_retries + 1):
            ok, err = render_component_standalone(component_name)
            if ok:
                render_passed = True
                render_error = ""
                break

            render_error = err
            if render_try < max_render_retries:
                # Refine based on render error.
                retry_response = _call_llm(
                    code_writer_prompt,
                    f"The previous code failed to render. Error:\n{render_error}\n\n"
                    f"Original plan:\n{plan}\n\n"
                    f"Please fix the code so it renders without errors.",
                )
                code = extract_code_from_response(retry_response)

                # Re-register the fixed code.
                name_match = re.search(r'@component\(\s*"([^"]+)"', code)
                if name_match:
                    component_name = name_match.group(1)
                    register_custom_component(code, component_name)

        docs = _build_docs(code)

        return {
            "template": code,
            "docs": docs,
            "component_name": component_name,
            "review_passed": result["review_passed"],
            "render_passed": render_passed,
            "review_feedback": result.get("review_feedback", ""),
            "render_error": render_error,
        }

    except Exception:
        # LLM unavailable or errored -> fall back to hardcoded neural_network code.
        return _fallback_result()


def _fix_json_escapes(text: str) -> str:
    """Fix invalid JSON escape sequences (e.g., LaTeX \\cos, \\theta) by doubling backslashes."""
    # Valid JSON escape chars: " \ / b f n r t u
    valid_escapes = set('"\\/bfnrtu')
    result = []
    i = 0
    while i < len(text):
        if text[i] == "\\" and i + 1 < len(text):
            nxt = text[i + 1]
            if nxt in valid_escapes:
                result.append("\\" + nxt)
                i += 2
            else:
                # Invalid escape: double the backslash
                result.append("\\\\" + nxt)
                i += 2
        else:
            result.append(text[i])
            i += 1
    return "".join(result)


def _parse_storyboard_json(text: str) -> dict:
    """Parse a JSON storyboard object from an LLM response, stripping fences.
    
    The LLM may return either a JSON array of scenes or an object with a
    "scenes" key. Both are normalized to an object with a "scenes" key.
    Handles invalid JSON escape sequences (e.g., LaTeX \\cos, \\theta).
    """
    cleaned = extract_code_from_response(text)
    # Fix invalid escape sequences before parsing
    cleaned = _fix_json_escapes(cleaned)
    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError:
        match = re.search(r"\[.*\]|\{.*\}", cleaned, re.DOTALL)
        if match:
            inner = _fix_json_escapes(match.group(0))
            data = json.loads(inner)
        else:
            raise
    # Normalize: if the LLM returned a bare array, wrap it.
    if isinstance(data, list):
        return {"scenes": data, "title": "Animation"}
    return data


def generate_storyboard_custom(prompt: str, max_retries: int = 2, component_hint: str | None = None) -> dict:
    """Generate a storyboard from a prompt.

    Calls the Ollama LLM (gemma4:e2b) with the storyboard_prompt system prompt plus
    the user prompt, parses the JSON response, validates that each scene has
    component, params, duration, and narration, and returns the storyboard dict.
    Falls back to a default three-scene storyboard if the LLM is unavailable,
    returns invalid JSON, or validation fails.

    Args:
        prompt: The user's animation request prompt.
        max_retries: Number of times to ask the LLM to fix scenes with missing
                     required params before accepting defaults.
        component_hint: Optional name of a custom component to include in at least
                        one scene (e.g., a newly registered component).

    Returns:
        Dict with 'title', 'scenes', and 'total_time'.
    """
    title = "Animation: " + (prompt[:50] + "..." if len(prompt) > 50 else prompt)

    # If a custom component was just registered, tell the LLM to use it.
    hint_text = ""
    if component_hint:
        hint_text = (
            f"\n\nIMPORTANT: A new custom component '{component_hint}' has just been "
            f"registered and is available for use. Include it in at least one scene "
            f"with appropriate params."
        )

    try:
        response = _call_llm(storyboard_prompt_text, prompt + hint_text)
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
                # Skip scenes where required params are missing/empty or contain placeholders
                if had_missing or _has_placeholder_params(corrected_params):
                    continue
                # Estimate duration from narration if the LLM gave a placeholder
                duration = float(scene["duration"])
                narration = scene["narration"]
                estimated = _estimate_duration(narration)
                # If duration looks like a default (e.g., exactly 3.0) and we have
                # narration, prefer the estimate.
                if duration == 3.0 and narration.strip():
                    duration = estimated
                validated_scenes.append({
                    "component": scene["component"],
                    "params": corrected_params,
                    "duration": duration,
                    "narration": narration,
                })

        # If too many scenes had missing required params, ask the LLM to fix them.
        missing_count = sum(
            1 for s in validated_scenes
            if _validate_scene_params(s["component"], s["params"])[1]
        )
        if missing_count > 0 and max_retries > 0:
            fix_prompt = (
                f"The following scenes have missing or invalid params. "
                f"Please regenerate the storyboard with correct params for each component:\n"
                f"{json.dumps(validated_scenes, indent=2)}\n\n"
                f"Original plan: {prompt}{hint_text}"
            )
            retry_response = _call_llm(storyboard_prompt_text, fix_prompt)
            retry_data = _parse_storyboard_json(retry_response)
            retry_scenes = retry_data.get("scenes", [])
            retry_validated = []
            for scene in retry_scenes:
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
                    retry_validated.append({
                        "component": scene["component"],
                        "params": corrected_params,
                        "duration": duration,
                        "narration": narration,
                    })
            if retry_validated:
                validated_scenes = retry_validated

        if not validated_scenes:
            validated_scenes = list(_FALLBACK_SCENES)

        total_time = sum(s["duration"] for s in validated_scenes)
        title = data.get("title", title)

        return {
            "title": title,
            "scenes": validated_scenes,
            "total_time": total_time,
        }

    except Exception:
        return {
            "title": title,
            "scenes": list(_FALLBACK_SCENES),
            "total_time": sum(s["duration"] for s in _FALLBACK_SCENES),
        }
