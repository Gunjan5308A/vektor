
from manim import *
from manimate.ctx import Ctx, label
from manimate import theme
from manimate.registry import Param as P, component

example = {
    "num_hidden_layers": 2,
    "num_neurons_per_layer": 5,
}

from manim import *
from manimate.ctx import Ctx, label
from manimate import theme
from manimate.registry import Param as P, component

example = {
    "num_input_neurons": 2,
    "num_hidden_neurons": 3,
    "num_output_neurons": 1,
}

from manim import *
from manimate.ctx import Ctx, label
from manimate import theme
from manimate.registry import Param as P, component

example = {
    "input_nodes": 2,
    "hidden_layers": 2,
    "output_nodes": 1,
    "data_speed": 1.5,
}

@component(
    "neural_network_visualization",
    "Visualizes the structure and forward propagation of a simple neural network.",
    {
        "input_nodes": {"type": "integer", "description": "Number of nodes in the input layer", "default": 2},
        "hidden_layers": {"type": "integer", "description": "Number of hidden layers", "default": 2},
        "output_nodes": {"type": "integer", "description": "Number of nodes in the output layer", "default": 1},
        "data_speed": {"type": "float", "description": "Speed of data propagation", "default": 1.5},
    },
    {"input_nodes": 2, "hidden_layers": 2, "output_nodes": 1, "data_speed": 1.5},
    domain="general",
)
def neural_network_visualization(ctx: Ctx, input_nodes: int = 2, hidden_layers: int = 2, output_nodes: int = 1, data_speed: float = 1.5) -> None:
    # Define constants for layout
    NODE_WIDTH = 1.5
    NODE_HEIGHT = 1.0
    LAYER_SPACING = 1.5
    X_START = -4
    Y_START = 3

    # 1. Create Layers (Nodes)
    layers = []
    
    # Input Layer
    input_layer = VGroup()
    for i in range(input_nodes):
        node = Rectangle(
            width=NODE_WIDTH, 
            height=NODE_HEIGHT, 
            color=theme.PANEL, 
            fill_opacity=0.8, 
            fill_color=theme.MUTED,
            x=X_START + i * (NODE_WIDTH + LAYER_SPACING),
            y=Y_START,
        )
        input_layer.add(node)
        layers.add(node)

    # Hidden Layers
    current_x = X_START + input_nodes * (NODE_WIDTH + LAYER_SPACING)
    for layer_idx in range(hidden_layers):
        hidden_layer = VGroup()
        for i in range(input_nodes + (layer_idx * 2)): # Slightly wider layers for visual separation
            node = Rectangle(
                width=NODE_WIDTH * 1.5, 
                height=NODE_HEIGHT * 1.5, 
                color=theme.PANEL, 
                fill_opacity=0.7, 
                fill_color=theme.GOOD,
                x=current_x + i * (NODE_WIDTH * 1.5 + LAYER_SPACING),
                y=Y_START - (layer_idx * (NODE_HEIGHT * 1.5 + LAYER_SPACING)),
            )
            hidden_layer.add(node)
        layers.add(hidden_layer)
        current_x += (input_nodes + (layer_idx * 2)) * (NODE_WIDTH * 1.5 + LAYER_SPACING)

    # Output Layer
    output_layer = VGroup()
    for i in range(output_nodes):
        node = Rectangle(
            width=NODE_WIDTH, 
            height=NODE_HEIGHT, 
            color=theme.ACCENT, 
            fill_opacity=1.0, 
            fill_color=theme.ACCENT,
            x=current_x + i * (NODE_WIDTH + LAYER_SPACING),
            y=Y_START - (hidden_layers * (NODE_HEIGHT * 1.5 + LAYER_SPACING)),
        )
        output_layer.add(node)
        layers.add(node)

    network_structure = VGroup(*layers)
    
    # 2. Animate Forward Propagation (Data Flow)
    
    data_points = VGroup()
    for i in range(input_nodes):
        dot = Dot(
            point=network_structure[i],
            radius=0.1,
            color=theme.FG,
            stroke_width=0
        )
        data_points.add(dot)

    # Animate data moving through the network
    for i, start_node in enumerate(input_layer):
        # Define path: Input -> Hidden 1 -> Hidden 2 -> Output
        path = VGroup()
        
        # Path 1: Input to first hidden layer
        if hidden_layers > 0:
            first_hidden_layer = layers[i+1]
            path.add(start_node)
            for j in range(len(first_hidden_layer)):
                path.add(first_hidden_layer[j])
        
        # Path 2: Hidden layers to output layer
        if hidden_layers > 1:
            # Simplified path: just move to the final output layer
            final_output_layer = layers[-1]
            path.add(final_output_layer[0]) # Target the first output node

        if path:
            data_point = data_points[i]
            
            # Use MoveAlongPath for smooth movement
            animation = MoveAlongPath(
                data_point, 
                path, 
                run_time=2 * data_speed, 
                rate_func=linear,
                curve=lambda t: t
            )
            
            # Animate the movement
            ctx.play(animation)
            ctx.wait(1)


    # 3. Final Labeling
    title = Text("Neural Network Forward Propagation", font_size=30).to_edge(UP)
    ctx.play(FadeIn(title, shift=UP))
    ctx.wait(1)
    
    # Show parameters
    params_text = Text(f"Input: {input_nodes}, Hidden: {hidden_layers}, Output: {output_nodes}", font_size=20).to_edge(DOWN)
    ctx.play(FadeIn(params_text, shift=DOWN))
    ctx.wait(2)
    
    ctx.fit(network_structure, rate_func=linear)
    ctx.beat()
