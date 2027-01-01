
from manim import *
from manimate.ctx import Ctx, label
from manimate import theme
from manimate.registry import Param as P, component

example = {
    "num_layers": 3,
    "nodes_per_layer": 4,
}

@component(
    "neural_network_viz",
    "Visualizes a simple layered neural network structure and forward propagation.",
    {
        "num_layers": {"type": "integer", "description": "Number of hidden layers", "default": 3},
        "nodes_per_layer": {"type": "integer", "description": "Number of nodes per layer", "default": 4},
    },
    {"num_layers": 3, "nodes_per_layer": 4},
    domain="general",
)
def neural_network_viz(ctx: Ctx, num_layers: int = 3, nodes_per_layer: int = 4) -> None:
    # Define constants for layout
    NODE_RADIUS = 0.3
    LAYER_HEIGHT = 1.5
    X_SPACING = 2.5
    Y_SPACING = 2.0

    # --- 1. Setup Network Structure ---
    
    layers = []
    for i in range(num_layers):
        layer_nodes = []
        for j in range(nodes_per_layer):
            x_pos = - (nodes_per_layer - 1) / 2 * X_SPACING + j * X_SPACING
            y_pos = i * Y_SPACING
            
            node = Circle(radius=NODE_RADIUS, color=theme.ACCENT, fill_opacity=1)
            layer_nodes.append(node)
        layers.append(layer_nodes)

    # Create the network visualization
    network_group = VGroup()
    for layer in layers:
        network_group.add(VGroup(*layer))

    # --- 2. Animate Forward Propagation ---
    
    input_data = Dot(radius=0.1, color=theme.GOOD, fill_opacity=1)
    input_data.move_to([-X_SPACING, 0])
    
    # Animate data flow through layers
    for i in range(num_layers):
        current_layer = layers[i]
        
        # Animate data entering the current layer
        if i == 0:
            input_data.animate.move_to(current_layer[0].get_center())
        else:
            # Move data from the previous layer's output to the current layer's input
            prev_layer = layers[i-1]
            output_node = prev_layer[-1]
            input_node = current_layer[0]
            
            input_data.animate.move_to(output_node.get_center())
            input_data.animate.move_to(input_node.get_center())

        # Briefly highlight the activity in the current layer
        current_layer.animate.set_color(theme.GOOD)
        ctx.wait(0.5)
        current_layer.animate.set_color(theme.ACCENT)


    # Final state: Show the completed structure
    network_group.set_color(theme.PANEL)
    
    # Labeling the structure
    title = Text(f"Neural Network ({num_layers} Layers)", font_size=30).to_edge(UP)
    
    self.play(
        FadeIn(title, shift=UP),
        FadeIn(network_group, scale=0.5),
        run_time=3
    )
    
    ctx.wait(2)
