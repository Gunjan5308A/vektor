
from __future__ import annotations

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
    """Visualize a neural network with layers and activation function."""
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
