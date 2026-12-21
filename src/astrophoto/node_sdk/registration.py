from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from .components import Component
from .definition import NodeDefinition, resolve_components
from .locales import Text
from .parameters import Parameter
from .ports import Input, Output


@dataclass(frozen=True)
class ExternalProgram:
    download_url: str
    detect: Callable[[], Path | None]
    validate: Callable[[Path], tuple[str, str | None]]
    create: Callable[[Path], object]
    shutdown: Callable[[], None] | None = None


@dataclass(frozen=True)
class SoftwareBundle:
    id: str
    name: Text
    description: Text
    nodes: tuple[NodeDefinition, ...]
    get_env: Callable[[], object] = lambda: None
    enabled_by_default: bool = True
    external: ExternalProgram | None = None


@dataclass(frozen=True)
class Registration:
    node: NodeDefinition
    bundle: SoftwareBundle
    batch: bool = False

    @property
    def components(self) -> tuple[Component, ...]:
        return resolve_components(self.node)

    @property
    def inputs(self) -> tuple[Input[Any], ...]:
        policy = self.node.execution
        return tuple(replace(f, kind="sequence") if self.batch and policy and f is policy.source else f for f in self.node.inputs)

    @property
    def outputs(self) -> tuple[Output, ...]:
        return tuple(replace(p, kind="sequence") for p in self.node.outputs) if self.batch else self.node.outputs

    def locale(self) -> dict[str, object]:
        fields: tuple[Input[Any] | Parameter[Any], ...] = (*self.node.inputs, *self.node.parameters)
        return {
            "display_name": self.node.title.zh,
            "description": self.node.description.zh,
            "inputs": {
                f.id: {"name": f.label.zh, **({"tooltip": f.description.zh} if isinstance(f, Parameter) and f.description else {})}
                for f in fields
            },
            "outputs": {str(i): {"name": p.label.zh} for i, p in enumerate(self.outputs)},
        }


def register(*bundles: SoftwareBundle) -> tuple[Registration, ...]:
    entries: dict[str, Registration] = {}
    if len({bundle.id for bundle in bundles}) != len(bundles):
        raise ValueError("Duplicate software ID")
    for bundle in bundles:
        for node in bundle.nodes:
            for batch in (False, True) if node.execution else (False,):
                variant = (
                    replace(node, node_id=node.node_id + "Batch", title=Text("Batch " + node.title.en, "批量" + node.title.zh))
                    if batch
                    else node
                )
                if variant.node_id in entries:
                    raise ValueError(variant.node_id)
                entries[variant.node_id] = Registration(variant, bundle, batch)
    return tuple(entries.values())
