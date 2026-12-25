"""Expand software declarations into uniquely named host registrations."""

from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from .declarations.components import Component
from .declarations.definition import NodeDefinition, resolve_components
from .declarations.locales import Text
from .declarations.ports import Input, Output


@dataclass(frozen=True)
class ExternalProgram:
    """Provide detection, validation and lifecycle hooks for a local program."""

    download_url: str
    detect: Callable[[], Path | None]
    validate: Callable[[Path], tuple[str, str | None]]
    create: Callable[[Path], object]
    shutdown: Callable[[], None] | None = None


@dataclass(frozen=True)
class SoftwareBundle:
    """Group node declarations under one software identity and enablement policy."""

    id: str
    name: Text
    description: Text
    nodes: tuple[NodeDefinition, ...]
    get_env: Callable[[], object] = lambda: None
    enabled_by_default: bool = True
    external: ExternalProgram | None = None


@dataclass(frozen=True)
class Registration:
    """Bind a resolved node variant to the software that provides it."""

    node: NodeDefinition
    bundle: SoftwareBundle
    batch: bool = False

    @property
    def components(self) -> tuple[Component, ...]:
        """Return validated components for the registered node."""
        return resolve_components(self.node)

    @property
    def inputs(self) -> tuple[Input[Any], ...]:
        """Promote only the batch source to a sequence."""
        declared_execution_policy = self.node.execution
        return tuple(
            replace(declared_input_port, kind="sequence")
            if self.batch
            and declared_execution_policy
            and declared_input_port is declared_execution_policy.source
            else declared_input_port
            for declared_input_port in self.node.inputs
        )

    @property
    def outputs(self) -> tuple[Output, ...]:
        """Promote every output to a sequence for batch registrations."""
        return (
            tuple(replace(declared_output_port, kind="sequence") for declared_output_port in self.node.outputs)
            if self.batch
            else self.node.outputs
        )


def register(*declared_software_bundles: SoftwareBundle) -> tuple[Registration, ...]:
    """Expand batch variants and reject duplicate software or node IDs.

    Args:
        declared_software_bundles: Software bundles whose nodes become registrations.
    """
    registration_entries_by_node_id: dict[str, Registration] = {}
    if len(
        {
            declared_software_bundle.id
            for declared_software_bundle in declared_software_bundles
        }
    ) != len(
        declared_software_bundles
    ):
        raise ValueError("Duplicate software ID")
    for declared_software_bundle in declared_software_bundles:
        for declared_node_definition in declared_software_bundle.nodes:
            for is_batch_variant in (
                (False, True) if declared_node_definition.execution else (False,)
            ):
                resolved_node_definition = (
                    replace(
                        declared_node_definition,
                        node_id=declared_node_definition.node_id + "Batch",
                        title=Text(
                            "Batch " + declared_node_definition.title.en,
                            "批量" + declared_node_definition.title.zh,
                        ),
                    )
                    if is_batch_variant
                    else declared_node_definition
                )
                if resolved_node_definition.node_id in registration_entries_by_node_id:
                    raise ValueError(resolved_node_definition.node_id)
                registration_entries_by_node_id[resolved_node_definition.node_id] = Registration(
                    resolved_node_definition,
                    declared_software_bundle,
                    is_batch_variant,
                )
    return tuple(registration_entries_by_node_id.values())
