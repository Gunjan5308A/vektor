"""Code writer and storyboard generator for animation pipeline."""

from __future__ import annotations

import json
import re

from langchain_openai import ChatOpenAI

# ~150 words per minute spoken narration -> seconds per word
WORDS_PER_MINUTE = 150

from langchain_core.messages import HumanMessage, SystemMessage

# Import prompts from the prompts module at the repo root.
try:  # relative import when pipeline is treated as a package
    from ..prompts import code_writer as code_writer_prompt
    from ..prompts import review as review_prompt
    from ..prompts import storyboard_prompt as storyboard_prompt_text
except ImportError:  # fallback to absolute import (root on sys.path)
    from prompts import code_writer as code_writer_prompt
    from prompts import review as review_prompt
    from prompts import storyboard_prompt as storyboard_prompt_text


# Configure Ollama LLM (gemma4:e2b) via the OpenAI-compatible endpoint.
llm = ChatOpenAI(
    model="gemma4:e2b",
    temperature=0,
    base_url="http://localhost:11434/v1",
    api_key="ollama",
)

# Import component registry for storyboard param validation.
try:  # relative import when pipeline is treated as a package
    from ..components_registry import COMPONENT_PARAMS
except ImportError:  # fallback: build from manimate registry at import time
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
        "string[]": ["Item 1", "Item 2"],
        "number[]": [1, 2],
    }
    TYPE_CHECKERS = {
        "string": lambda v: isinstance(v, str),
        "integer": lambda v: isinstance(v, int) and not isinstance(v, bool),
        "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
        "boolean": lambda v: isinstance(v, bool),
        "string[]": lambda v: isinstance(v, list) and all(isinstance(x, str) for x in v),
        "number[]": lambda v: isinstance(v, list) and all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in v),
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
                # Wrong type (after coercion attempt) -> replace with type default
                corrected[pname] = TYPE_DEFAULTS.get(pinfo["type"], "")
                continue
            # Component-specific format validation
            if component == "timeline" and pname == "events" and isinstance(val, list):
                # Each event should be "year: description"; truncate to fit validator limits
                fixed_events = []
                for ev in val:
                    if isinstance(ev, str) and ":" in ev:
                        when, _, what = ev.partition(":")
                        when = when.strip()[:10]
                        what = what.strip()[:30]
                        fixed_events.append(f"{when}: {what}")
                    elif isinstance(ev, str):
                        fixed_events.append(f"2024: {ev.strip()[:30]}")
                    else:
                        fixed_events.append("2024: Event")
                corrected[pname] = fixed_events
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


def extract_code_from_response(text: str) -> str:
    """Strip markdown code fences (```python ... ```) from an LLM response."""
    pattern = r"```(?:python)?\s*\n?(.*?)\n?```"
    match = re.search(pattern, text, re.DOTALL)
    if match:
        return match.group(1).strip()
    return text.strip()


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
    return {"template": _FALLBACK_CODE, "docs": _FALLBACK_DOCS}


def _review_failed(review_text: str) -> bool:
    """Heuristically determine whether a review response indicates failure."""
    text = review_text.lower()
    indicators = ["fail", "invalid", "error", "incorrect", "does not", "problem", "issue", "broken"]
    return any(indicator in text for indicator in indicators)


def _build_docs(code: str) -> str:
    """Build a short docs string for the generated code."""
    name_match = re.search(r'@component\(\s*"([^"]+)"', code)
    comp_name = name_match.group(1) if name_match else "component"
    return f"""# {comp_name.replace('_', ' ').title()} Component

Generated Manim component.

```python
{code}
```"""


def code_writer_llm(plan: str) -> dict:
    """Generate Manim Python code for a given animation plan.

    Calls the Ollama LLM (gemma4:e2b) with the code_writer system prompt plus the
    plan, extracts the Python code, reviews it with the review prompt, and retries
    once with feedback if the review fails. Falls back to the hardcoded
    neural_network code if the LLM is unavailable or errors.

    Args:
        plan: Text description of the animation plan.

    Returns:
        Dict with 'template' (Python code) and 'docs' (documentation).
    """
    try:
        # Call the LLM with the code_writer system prompt + plan.
        response = _call_llm(code_writer_prompt, f"Generate Manim Python code for the following animation plan:\n\n{plan}")
        code = extract_code_from_response(response)

        # Call the review prompt to validate the code.
        review_response = _call_llm(review_prompt, f"Review the following Manim Python code:\n\n{code}")

        # If review fails, retry once with the review feedback.
        if _review_failed(review_response):
            retry_response = _call_llm(
                code_writer_prompt,
                f"The previous code failed review. Feedback:\n{review_response}\n\n"
                f"Original plan:\n{plan}\n\n"
                f"Please regenerate the code fixing the issues.",
            )
            code = extract_code_from_response(retry_response)

        docs = _build_docs(code)
        return {"template": code, "docs": docs}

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


def generate_storyboard_custom(prompt: str, max_retries: int = 2) -> dict:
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

    Returns:
        Dict with 'title', 'scenes', and 'total_time'.
    """
    title = "Animation: " + (prompt[:50] + "..." if len(prompt) > 50 else prompt)

    try:
        response = _call_llm(storyboard_prompt_text, prompt)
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
                f"Original plan: {prompt}"
            )
            retry_response = _call_llm(storyboard_prompt_text, fix_prompt)
            retry_data = _parse_storyboard_json(retry_response)
            retry_scenes = retry_data.get("scenes", [])
            retry_validated = []
            for scene in retry_scenes:
                if not isinstance(scene, dict):
                    continue
                if all(k in scene for k in ("component", "params", "duration", "narration")):
                    corrected_params, _ = _validate_scene_params(
                        scene["component"], scene.get("params", {})
                    )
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
