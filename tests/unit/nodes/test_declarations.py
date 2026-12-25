"""Verify pure SDK declaration validation and catalog expansion."""

from dataclasses import replace

import pytest
from tests.support.nodes.declarations import (
    DECLARATION_EXAMPLE_BUNDLE,
    DECLARATION_FACTOR_PARAMETER,
    DECLARATION_RESULT_OUTPUT,
    DECLARATION_TRANSFORM_DEFINITION,
)

from astrophoto.nodes import (
    BatchExecutionPolicy,
    LocalizedTextValue,
    NodeInputPort,
    NodeParameterDescriptor,
    NodePreviewComponent,
    register_software_bundles,
)


def test_registration_expands_batch_and_preserves_declared_ports():
    """Expand the batch source while retaining the declared output port."""
    registered_node_entries = register_software_bundles(DECLARATION_EXAMPLE_BUNDLE)
    assert [
        registered_node_entry.declared_node_definition.node_type_identifier
        for registered_node_entry in registered_node_entries
    ] == [
        "AstroPhotoDeclarationSource",
        "AstroPhotoDeclarationTransform",
        "AstroPhotoDeclarationTransformBatch",
    ]
    assert registered_node_entries[2].registered_input_ports[0].port_media_kind == "sequence"
    assert registered_node_entries[2].registered_output_ports[0].port_media_kind == "sequence"


def test_registration_rejects_duplicate_bundle_identifier():
    """Reject repeated installed Software entries before host registration."""
    with pytest.raises(ValueError, match="Duplicate software ID"):
        register_software_bundles(DECLARATION_EXAMPLE_BUNDLE, DECLARATION_EXAMPLE_BUNDLE)


def test_registration_rejects_duplicate_node_identifier():
    """Reject two declarations that claim one stable node identifier."""
    duplicate_software_bundle = replace(
        DECLARATION_EXAMPLE_BUNDLE,
        declared_node_definitions=(
            DECLARATION_TRANSFORM_DEFINITION,
            DECLARATION_TRANSFORM_DEFINITION,
        ),
    )
    with pytest.raises(ValueError, match="AstroPhotoDeclarationTransform"):
        register_software_bundles(duplicate_software_bundle)


def test_declaration_rejects_duplicate_output_identifier():
    """Reject duplicate output identifiers before host schema projection."""
    duplicate_output_port = replace(DECLARATION_RESULT_OUTPUT)
    with pytest.raises(ValueError, match="Invalid output identifiers"):
        replace(
            DECLARATION_TRANSFORM_DEFINITION,
            declared_output_ports=(DECLARATION_RESULT_OUTPUT, duplicate_output_port),
        )


def test_declaration_rejects_unknown_preview_source():
    """Reject a preview that references a port outside the declaration."""
    with pytest.raises(ValueError, match="unknown preview source"):
        replace(
            DECLARATION_TRANSFORM_DEFINITION,
            declared_component_descriptors=(
                NodePreviewComponent(
                    NodeInputPort.create_image_input(
                        "missing",
                        port_display_label=LocalizedTextValue("Missing", "缺失"),
                    )
                ),
            ),
        )


def test_declaration_rejects_unknown_batch_source():
    """Reject batch execution driven by an undeclared input port."""
    with pytest.raises(ValueError, match="Invalid batch source"):
        replace(
            DECLARATION_TRANSFORM_DEFINITION,
            batch_execution_policy=BatchExecutionPolicy(
                NodeInputPort.create_image_input(
                    "missing",
                    port_display_label=LocalizedTextValue("Missing", "缺失"),
                )
            ),
        )


def test_parameter_rejects_default_outside_declared_bounds():
    """Reject an invalid default before a host widget can display it."""
    with pytest.raises(ValueError, match="bad"):
        NodeParameterDescriptor.create_float_parameter(
            "bad",
            parameter_display_label=LocalizedTextValue("Bad", "错误"),
            default_parameter_value=11,
            maximum_allowed_value=10,
        )


def test_choice_parameter_rejects_default_outside_options():
    """Reject a choice default absent from its declared option set."""
    with pytest.raises(ValueError, match="bad"):
        NodeParameterDescriptor.create_choice_parameter(
            "bad",
            parameter_display_label=LocalizedTextValue("Bad", "错误"),
            default_parameter_value="a",
            choice_option_values=("b",),
        )


def test_declaration_rejects_reserved_host_widget_identifier():
    """Reject host-reserved hidden field names in public declarations."""
    with pytest.raises(ValueError, match="astrophoto_view"):
        replace(
            DECLARATION_TRANSFORM_DEFINITION,
            declared_parameter_descriptors=(
                replace(DECLARATION_FACTOR_PARAMETER, declared_parameter_identifier="astrophoto_view"),
            ),
        )
