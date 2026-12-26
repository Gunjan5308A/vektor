def code_writter_llm(plan_engine, plan_description):
    """Generate code for the specified animation engine (2d or 3d).
    
    Args:
        plan_engine: "2d" or "3d" indicating which animation engine to use
        plan_description: Text description of the animation plan
    
    Returns:
        Python code string ready to be used as a Manim component
    """
    # System prompts tailored to each engine
    if plan_engine == "2d":
        sys_prompt = """You are a 2d Manim code generator for educational animations.
Generate compact, readable Manim 2d code that creates educational animations.
Use theme colors (theme.ACCENT, theme.GOOD, theme.MUTED, theme.PANEL, theme.FG).
Keep the code minimal - one scene, one main mob group.
Use ctx.fit() to scale content to the stage.
Avoid import *, print(), eval, exec, open(), network calls.
Return ONLY the Python code block, no explanations."""
    elif plan_engine == "3d":
        sys_prompt = """You are a 3d Manim code generator for educational animations.
Generate compact, readable Manim 3d code that creates educational animations.
Use theme colors (theme.ACCENT, theme.GOOD, theme.MUTED, theme.PANEL, theme.FG).
Keep the code minimal - one scene, one main mob group.
Use ctx.fit() to scale content to the stage.
Avoid import *, print(), eval, exec, open(), network calls.
Return ONLY the Python code block, no explanations."""
    else:
        raise ValueError(f"Unknown engine: {plan_engine}, expected '2d' or '3d'")
    
    # Construct the few-shot prompt with template
    code_prompt = f"""{sys_prompt}

Generate Manim Python code for the following animation plan:
{plan_description}

The code should:
- Import only from manim, numpy, and standard library
- Define a single scene class
- Use the @component decorator pattern if applicable
- Include an example dict with valid parameters
- Render without errors"""

    # In a real implementation, this would call an LLM
    # For now, return a placeholder indicating the engine and description
    return f"# Generated {plan_engine} code for: {plan_description[:60]}..."