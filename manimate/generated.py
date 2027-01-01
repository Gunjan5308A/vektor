
from manim import *
from manimate.ctx import Ctx, label
from manimate import theme
from manimate.registry import Param as P, component

example = {
    "input_size": 3,
    "hidden_layers": 2,
    "output_value": 10,
}

@component(
    "forward_propagation_flow",
    "Illustrates the forward propagation process in a neural network.",
    {
        "input_size": {"type": "integer", "description": "Number of input features", "default": 3},
        "hidden_layers": {"type": "integer", "description": "Number of hidden layers", "default": 2},
        "output_value": {"type": "integer", "description": "The final calculated output value", "default": 10},
    },
    {"input_size": 3, "hidden_layers": 2, "output_value": 10},
    domain="general",
)
def forward_propagation_flow(ctx: Ctx, input_size: int = 3, hidden_layers: int = 2, output_value: int = 10) -> None:
    # Setup initial elements
    input_nodes = VGroup()
    for i in range(input_size):
        node = Circle(radius=0.3, color=theme.ACCENT)
        input_nodes.add(node)
        node.move_to(np.array([-3 + i*1, 0, 0]))

    hidden_layers_group = VGroup()
    for i in range(hidden_layers):
        layer_nodes = VGroup()
        for j in range(input_size):
            weight = Rectangle(width=0.5, height=0.1, color=theme.GOOD)
            weight.move_to(np.array([0, i * 1.5, 0]))
            layer_nodes.add(weight)
        hidden_layers_group.add(layer_nodes)

    output_node = Circle(radius=0.5, color=theme.GOOD)
    output_node.move_to(np.array([3, hidden_layers * 1.5, 0]))

    # 1. Show Input Entering
    ctx.play(FadeIn(input_nodes, shift=UP))
    ctx.wait(0.5)

    # 2. Show Propagation through Hidden Layers
    for i in range(hidden_layers):
        layer_group = hidden_layers_group[i]
        
        # Animate inputs moving towards the weights
        for j in range(input_size):
            input_nodes[j].move_to(layer_group[j].get_center())
            
        # Animate multiplication concept (weights interacting with inputs)
        for k in range(input_size):
            weight = layer_group[k]
            # Simulate multiplication by scaling the weight based on input presence
            weight.scale(1.5)
            weight.set_color(theme.PANEL)
            
        ctx.play(
            LaggedStart(
                *[
                    Transform(input_nodes[j], layer_group[j], run_time=0.5)
                    for j in range(input_size)
                ],
                lag_ratio=0.1
            )
        )
        ctx.wait(0.5)
        
        # Show the result moving forward
        layer_group.move_to(np.array([3, (i + 1) * 1.5, 0]))
        ctx.play(FadeOut(layer_group, shift=DOWN))


    # 3. Final Output Calculation
    ctx.play(
        Transform(output_node, VGroup(output_node), run_time=1.5)
    )
    
    final_label = Text(f"Output: {output_value}", font_size=24, color=theme.ACCENT).to_edge(DOWN)
    ctx.play(FadeIn(final_label))
    
    ctx.wait(2)

from manim import *
from manimate.ctx import Ctx, label
from manimate import theme
from manimate.registry import Param as P, component

example = {
    "num_layers": 3,
    "adjustment_magnitude": 0.1,
}

@component(
    "backpropagation_flow",
    "Visualizes the backward flow of an error signal during backpropagation.",
    {
        "num_layers": {"type": "integer", "description": "Number of layers in the network", "default": 3},
        "adjustment_magnitude": {"type": "float", "description": "Magnitude of the weight adjustment", "default": 0.1},
    },
    {"num_layers": 3, "adjustment_magnitude": 0.1},
    domain="general",
)
def backpropagation_flow(ctx: Ctx, num_layers: int = 3, adjustment_magnitude: float = 0.1) -> None:
    # Setup: Create layers (nodes)
    layers = VGroup()
    for i in range(num_layers):
        layer = Circle(radius=0.5, color=theme.MUTED, fill_opacity=1)
        layers.add(layer)
        # Position layers horizontally
        layer.move_to(np.array([i * 2.5, 0, 0]))

    # Create the error signal (a line/arrow)
    error_signal = Arrow(
        start=layers[0].get_center(),
        end=layers[-1].get_center(),
        buff=0.2,
        color=theme.ACCENT,
        stroke_width=4
    )

    # Animation sequence
    
    # 1. Show the initial error signal flow (Forward pass error visualization)
    ctx.play(
        error_signal.animate.move_to(layers[-1].get_center()),
        run_time=2
    )
    ctx.wait(0.5)

    # 2. Simulate backpropagation through layers
    for i in range(num_layers - 1):
        current_layer = layers[i]
        next_layer = layers[i+1]
        
        # The error signal moves backward from the next layer to the current layer
        signal = Arrow(
            start=next_layer.get_center(),
            end=current_layer.get_center(),
            buff=0.1,
            color=theme.GOOD,
            stroke_width=2
        )
        
        # Animate the signal flow
        ctx.play(
            signal.animate.move_to(current_layer.get_center()),
            run_time=1.5
        )
        
        # Simulate weight adjustment at the current layer
        # We visualize the adjustment by slightly scaling the layer or changing its color briefly
        
        # Create a temporary adjustment effect (e.g., a subtle pulse)
        adjustment_effect = current_layer.animate.scale(1.05).set_color(theme.FG)
        ctx.play(adjustment_effect, run_time=0.3)
        ctx.wait(0.2)
        
        # Return the layer to normal
        ctx.play(current_layer.animate.scale(1.0).set_color(theme.MUTED), run_time=0.3)
        
        ctx.wait(0.5)


    # Final state: Show the completed flow
    ctx.play(
        error_signal.animate.set_color(theme.GOOD).set_stroke(width=5),
        run_time=1
    )
    
    label(
        "Backpropagation: Error signal flows backward, adjusting weights.",
        position=layers[0].get_center(),
        color=theme.FG
    )
    ctx.wait(2)

from manim import *
from manimate.ctx import Ctx, label
from manimate import theme
from manimate.registry import Param as P, component

example = {
    "param1": "Initial Text",
    "param2": 10,
}

@component(
    "simple_moving_dot",
    "Displays a dot that moves across the screen.",
    {
        "speed": {"type": "integer", "description": "Speed of movement", "default": 1.5},
        "duration": {"type": "integer", "description": "Duration of the animation", "default": 2},
    },
    {"speed": 1.5, "duration": 2},
    domain="general",
)
def simple_moving_dot(ctx: Ctx, speed: float = 1.5, duration: int = 2) -> None:
    # Create a dot Mobject
    dot = Circle(radius=0.15, color=theme.ACCENT)
    dot.move_to(ORIGIN)
    
    # Create a label for context
    label = Text("Moving Dot", font_size=20).to_edge(DOWN)

    # Animate the dot movement
    ctx.play(
        dot.animate.move_to(DOWN * 3),
        run_time=duration
    )
    
    # Wait for the animation to finish
    ctx.wait(duration)
    
    # Fade out the dot
    ctx.play(
        dot.animate.set_color(theme.MUTED),
        run_time=0.5
    )
    
    # Clean up the dot (optional, but good practice)
    ctx.remove(dot)
    ctx.remove(label)
    
    # Beat the scene to show the result
    ctx.beat()

from manim import *
from manimate.ctx import Ctx, label
from manimate import theme
from manimate.registry import Param as P, component

example = {
    "text_content": "Hello Manim",
    "duration": 2.0,
}

@component(
    "color_square_animation",
    "Displays a colored square whose size and color depend on parameters.",
    {
        "text_content": {"type": "string", "description": "The text to display inside the square.", "default": "Square"},
        "size": {"type": "integer", "description": "The side length of the square.", "default": 2},
        "color_mode": {"type": "string", "description": "The color scheme to use.", "default": "ACCENT"},
    },
    {"text_content": "Default Square", "size": 2, "color_mode": "ACCENT"},
    domain="general",
)
def color_square_animation(ctx: Ctx, text_content: str = "Square", size: int = 2, color_mode: str = "ACCENT") -> None:
    # Define colors based on the theme
    color = theme.ACCENT if color_mode == "ACCENT" else theme.GOOD
    
    # Create the square
    square = Square(side_length=size, fill_color=color)
    
    # Create a label for the text
    text_label = Text(text_content, font_size=20).to_edge(DOWN)
    
    # Animate the appearance
    ctx.play(
        FadeIn(square, shift=UP),
        FadeIn(text_label, shift=UP),
        run_time=ctx.remaining.get_time()
    )
    
    # Hold the animation briefly
    ctx.wait(0.5)
    
    # Fade out
    ctx.play(
        FadeOut(square),
        FadeOut(text_label),
        run_time=ctx.remaining.get_time()
    )
    
    # Beat the context
    ctx.beat()
