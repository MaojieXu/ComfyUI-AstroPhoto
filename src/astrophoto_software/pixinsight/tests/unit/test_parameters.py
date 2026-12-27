"""Exercise LRGB parameter binding without launching PixInsight."""

from astrophoto.nodes import NodeExecutionContext
from astrophoto_software.pixinsight.adapter.driver import PixInsightFrameAdapter
from astrophoto_software.pixinsight.nodes.color.lrgb_combination import PIXINSIGHT_LRGB_COMBINATION_NODE_DEFINITION


def test_lrgb_weights_preserve_native_order_without_luminance():
    """Map RGB weights by port, keep zero distinct from disconnected and pass nondefault settings."""
    declared_node_definition = PIXINSIGHT_LRGB_COMBINATION_NODE_DEFINITION
    frame_operation_adapter = PixInsightFrameAdapter(frozenset({"blue", "red", "green"}))
    selected_parameter_values = {
        "red_weight": 0.25,
        "green_weight": 0,
        "blue_weight": 0.75,
        "luminance_weight": 0.125,
        "lightness": 0.4,
        "saturation": 0.35,
        "uniform_ranges": False,
        "noise_reduction": True,
        "smoothed_layers": 5,
        "protected_layers": 3,
    }
    node_execution_context = NodeExecutionContext(
        {
            node_parameter_descriptor: selected_parameter_values[node_parameter_descriptor.declared_parameter_identifier]
            for node_parameter_descriptor in declared_node_definition.declared_parameter_descriptors
        },
        {},
        frame_operation_adapter,
        lambda: None,
    )
    assert declared_node_definition.execution_backend_callback is not None
    declared_node_definition.execution_backend_callback(node_execution_context)
    assert frame_operation_adapter.native_process_request == {
        "process": "LRGBCombination",
        "parameters": {
            "channels": [(True, "red", 0.25), (True, "green", 0.0), (True, "blue", 0.75), (False, "", 0.125)],
            "mL": 0.4,
            "mc": 0.35,
            "clipHighlights": False,
            "noiseReduction": True,
            "layersRemoved": 5,
            "layersProtected": 3,
            "inheritAstrometricSolution": False,
        },
    }
