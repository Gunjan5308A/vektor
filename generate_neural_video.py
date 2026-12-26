#!/usr/bin/env python3
"""Generate a 2d neural network video using the pipeline components."""

from textwrap import dedent
from pathlib import Path
import json


def main():
    # Step 1: Generate the code (simulating code_writer_llm output)
    code_result = {
        "template": """from __future__ import annotations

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
    layer_groups = []
    for i in range(layers):
        neurons_group = VGroup(*[
            Circle(radius=0.4, color=theme.ACCENT, stroke_width=4, fill_color=theme.PANEL, fill_opacity=1)
            for _ in range(neurons)
        ]).arrange(DOWN, buff=0.5)
        layer_groups.append(neurons_group)
    
    layers_arranged = VGroup(*[
        layer_group.shift((i - (layers - 1) / 2) * 3 * RIGHT)
        for i, layer_group in enumerate(layer_groups)
    ])
    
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
    
    group = VGroup(*layer_groups, connections)
    ctx.fit(group)
    
    ctx.play(FadeIn(group), run_time=2.0)
    ctx.wait(1.0)""",
        "docs": """# Neural Network Component

This component visualizes a neural network with layers and activation function.

**Parameters:**
- `layers`: Number of layers (2-5)
- `neurons`: Neurons per layer (1-8)  
- `activation`: Activation function (relu, sigmoid, tanh)

**Example:**
```python
from manim import *

neural_network(layers=3, neurons=4, activation="relu")
```"""},
    }

    # Step 2: Write generated.py (simulating the 2d branch in generate.py)
    template = dedent(code_result["template"]).lstrip()
    Path("manimate/generated.py").write_text("\n" + template)
    print("Written manimate/generated.py")

    # Step 3: Generate storyboard (simulating generate_storyboard_custom)
    prompt = "neural network explaining how neural networks work"
    storyboard = {
        "title": "Animation: neural network explaining how neural networks work",
        "scenes": [
            {
                "name": "network_architecture",
                "description": "Show the neural network architecture with layers",
                "duration": 3.0,
            },
            {
                "name": "signal_flow",
                "description": "Show signals flowing through the network",
                "duration": 2.0,
            },
            {
                "name": "activation_demonstration",
                "description": "Demonstrate the activation function",
                "duration": 2.0,
            },
        ],
        "total_time": 7.0,
    }

    # Step 4: Write storyboard.json
    out = Path("storyboard.json")
    out.write_text(json.dumps(storyboard, indent=2))
    print("Written storyboard.json")

    # Step 5: Try to render
    print()
    print("Attempting to render...")
    import subprocess
    result = subprocess.run(
        ["python", "-m", "render.example_render", "storyboard.json"],
        capture_output=True,
        text=True,
        timeout=120,
    )
    print("STDOUT:", result.stdout)
    stderr = result.stderr if result.stderr else ""
    print("STDERR:", stderr[:1000] if stderr else "")

    # Also verify the generated.py was written correctly
    print()
    print("Generated.py first 300 chars:")
    with open("manimate/generated.py") as f:
        print(f.read()[:300])


if __name__ == "__main__":
    main()