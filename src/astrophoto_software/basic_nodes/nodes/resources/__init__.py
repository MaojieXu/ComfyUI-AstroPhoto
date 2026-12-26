"""Built-in resource nodes."""

from pathlib import Path
from typing import Any

from astrophoto.nodes import NodeInputPort, NodeParameterDescriptor, NodeResourceControlKind


def create_resource_parameter(
    declared_parameter_identifier: str,
    localized_help_record: Any,
    *,
    resource_control_kind: NodeResourceControlKind,
    default_parameter_value: str = "",
    relative_input_port: NodeInputPort[tuple[Path, ...]] | None = None,
) -> NodeParameterDescriptor[str]:
    """Bind a resource editor to its workflow field and bilingual help.

    Args:
        declared_parameter_identifier: Stable key in the saved node inputs.
        localized_help_record: Required label, summary and description from the node catalog.
        resource_control_kind: Editor that handles this serialized value.
        default_parameter_value: Serialized initial value for an unconfigured editor.
        relative_input_port: Sequence that supplies the selectable members.
    """
    return NodeParameterDescriptor(
        declared_parameter_identifier,
        localized_help_record.label,
        default_parameter_value,
        relative_input_port=relative_input_port,
        resource_control_kind=resource_control_kind,
        parameter_summary_text=localized_help_record.summary,
        parameter_description_text=localized_help_record.description,
    )
