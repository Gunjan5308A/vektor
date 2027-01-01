"""
Context builder for the animation pipeline.

Each LLM call gets only the context it needs for its specific step:
- Planner: just the user topic
- Router: topic + available components list
- Storyboard writer: plan + available components with descriptions
- Code writer: plan + available components + component-specific context
"""

from __future__ import annotations

from pathlib import Path

from manimate.components import load_all
from manimate.registry import all_components, get as get_component


def _load_registry() -> dict[str, dict]:
    """Load all components and return a dict of name -> {description, params}."""
    load_all()
    comps = {}
    for comp in all_components():
        comps[comp.name] = {
            "description": comp.description,
            "params": {
                name: {
                    "type": p.type,
                    "required": p.required,
                    "default": p.default,
                }
                for name, p in comp.params.items()
            },
        }
    return comps


# Load once at module import
_COMPONENT_REGISTRY = _load_registry()


def get_component_list() -> str:
    """Return a formatted list of available components for the router."""
    if not _COMPONENT_REGISTRY:
        return "No components available."

    lines = ["Available components:"]
    for name, info in sorted(_COMPONENT_REGISTRY.items()):
        params_str = ", ".join(info["params"].keys()) or "none"
        lines.append(f"  - {name}: {info['description']} (params: {params_str})")
    return "\n".join(lines)


def get_component_details(component_name: str) -> str:
    """Return detailed info about a specific component for code generation."""
    if component_name not in _COMPONENT_REGISTRY:
        return f"Component '{component_name}' not found in registry."

    info = _COMPONENT_REGISTRY[component_name]
    lines = [
        f"Component: {component_name}",
        f"Description: {info['description']}",
        "Parameters:",
    ]
    for pname, pinfo in info["params"].items():
        req = "required" if pinfo["required"] else "optional"
        default = pinfo.get("default", "none")
        lines.append(f"  - {pname}: {pinfo['type']} ({req}), default={default}")
    return "\n".join(lines)


def get_planner_context(user_prompt: str) -> str:
    """Context for the planner: just the user's topic."""
    return f"User wants to create an animation about: {user_prompt}\n"


def get_router_context(user_prompt: str) -> str:
    """Context for the router: topic + available components."""
    return f"""User wants to animate: {user_prompt}

{get_component_list()}

Decide: should this use an existing component from the list above, or does it need a custom component?"""


def get_storyboard_context(plan_text: str) -> str:
    """Context for storyboard generation: plan + available components."""
    return f"""Animation plan:
{plan_text}

Available components:
{get_component_list()}

Break this plan into scenes using the available components above. Use exact component names and valid parameters."""


def get_code_writer_context(plan_text: str, component_name: str | None = None) -> str:
    """Context for code generation: plan + component details if known."""
    lines = [f"Animation plan:\n{plan_text}\n"]

    if component_name and component_name in _COMPONENT_REGISTRY:
        lines.append(f"Component to write: {component_name}")
        lines.append(get_component_details(component_name))
    else:
        lines.append("Create a new custom component. Use the @component decorator pattern.")
        lines.append("Include an example dict with valid parameters.")
        lines.append("Use theme colors only (theme.ACCENT, theme.GOOD, theme.MUTED, theme.PANEL, theme.FG).")
        lines.append("No hex colors, no import *, no print(), no eval/exec/open/network.")
        lines.append("Use ctx.fit() and ctx.beat() for animations.")

    return "\n".join(lines)