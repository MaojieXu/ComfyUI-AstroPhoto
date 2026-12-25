"""Verify pure SDK declaration validation and catalog expansion."""

from dataclasses import replace

import pytest
from tests.support.nodes.declarations import (
    DECLARATION_EXAMPLE_BUNDLE,
    DECLARATION_FACTOR_PARAMETER,
    DECLARATION_RESULT_OUTPUT,
    DECLARATION_TRANSFORM_DEFINITION,
)

from astrophoto.nodes import Batch, Input, Parameter, Preview, Text, register


def test_registration_expands_batch_and_preserves_declared_ports():
    """Expand the batch source while retaining the declared output port."""
    registered_node_entries = register(DECLARATION_EXAMPLE_BUNDLE)
    assert [registered_node_entry.node.node_id for registered_node_entry in registered_node_entries] == [
        "AstroPhotoDeclarationSource",
        "AstroPhotoDeclarationTransform",
        "AstroPhotoDeclarationTransformBatch",
    ]
    assert registered_node_entries[2].inputs[0].kind == "sequence"
    assert registered_node_entries[2].outputs[0].kind == "sequence"


def test_registration_rejects_duplicate_bundle_identifier():
    """Reject repeated installed Software entries before host registration."""
    with pytest.raises(ValueError, match="Duplicate software ID"):
        register(DECLARATION_EXAMPLE_BUNDLE, DECLARATION_EXAMPLE_BUNDLE)


def test_registration_rejects_duplicate_node_identifier():
    """Reject two declarations that claim one stable node identifier."""
    duplicate_software_bundle = replace(
        DECLARATION_EXAMPLE_BUNDLE,
        nodes=(DECLARATION_TRANSFORM_DEFINITION, DECLARATION_TRANSFORM_DEFINITION),
    )
    with pytest.raises(ValueError, match="AstroPhotoDeclarationTransform"):
        register(duplicate_software_bundle)


def test_declaration_rejects_duplicate_output_identifier():
    """Reject duplicate output identifiers before host schema projection."""
    duplicate_output_port = replace(DECLARATION_RESULT_OUTPUT)
    with pytest.raises(ValueError, match="Invalid output identifiers"):
        replace(DECLARATION_TRANSFORM_DEFINITION, outputs=(DECLARATION_RESULT_OUTPUT, duplicate_output_port))


def test_declaration_rejects_unknown_preview_source():
    """Reject a preview that references a port outside the declaration."""
    with pytest.raises(ValueError, match="unknown preview source"):
        replace(
            DECLARATION_TRANSFORM_DEFINITION,
            components=(Preview(Input.image("missing", label=Text("Missing", "缺失"))),),
        )


def test_declaration_rejects_unknown_batch_source():
    """Reject batch execution driven by an undeclared input port."""
    with pytest.raises(ValueError, match="Invalid batch source"):
        replace(
            DECLARATION_TRANSFORM_DEFINITION,
            execution=Batch(Input.image("missing", label=Text("Missing", "缺失"))),
        )


def test_parameter_rejects_default_outside_declared_bounds():
    """Reject an invalid default before a host widget can display it."""
    with pytest.raises(ValueError, match="bad"):
        Parameter.float("bad", label=Text("Bad", "错误"), default=11, max=10)


def test_choice_parameter_rejects_default_outside_options():
    """Reject a choice default absent from its declared option set."""
    with pytest.raises(ValueError, match="bad"):
        Parameter.choice("bad", label=Text("Bad", "错误"), default="a", options=("b",))


def test_declaration_rejects_reserved_host_widget_identifier():
    """Reject host-reserved hidden field names in public declarations."""
    with pytest.raises(ValueError, match="astrophoto_view"):
        replace(
            DECLARATION_TRANSFORM_DEFINITION,
            parameters=(replace(DECLARATION_FACTOR_PARAMETER, id="astrophoto_view"),),
        )
