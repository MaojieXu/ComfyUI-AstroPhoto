"""Bind Siril parameters without opening files or starting a process."""

import pytest

from astrophoto.nodes import HostNodeDefinition, NodeExecutionContext
from astrophoto_software.siril.adapter.driver import SirilFrameAdapter


@pytest.fixture
def execute_siril_node():
    """Collect commands from one registered callback."""

    def run_siril_node_backend(
        siril_node_definition: HostNodeDefinition, **parameter_value_overrides: object
    ) -> SirilFrameAdapter:
        """Resolve parameter values for a single isolated node.

        Args:
            siril_node_definition: Declaration to inspect.
            parameter_value_overrides: Values keyed by parameter identifier.
        """
        frame_command_adapter = SirilFrameAdapter()
        input_values_by_declaration = {
            declared_node_parameter: parameter_value_overrides.pop(
                declared_node_parameter.declared_parameter_identifier, declared_node_parameter.default_parameter_value
            )
            for declared_node_parameter in siril_node_definition.declared_parameter_descriptors
        }
        assert not parameter_value_overrides
        node_execution_context = NodeExecutionContext(input_values_by_declaration, {}, frame_command_adapter, lambda: None)
        assert siril_node_definition.execution_backend_callback is not None
        siril_node_definition.execution_backend_callback(node_execution_context)
        return frame_command_adapter

    return run_siril_node_backend
