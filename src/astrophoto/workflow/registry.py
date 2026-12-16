"""Register node-only software contributions and project their shared metadata."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from functools import cached_property
from typing import TYPE_CHECKING, TypedDict

from .components import Component, component_config, resolve_components
from .definition import Input, MultiInput, NodeDefinition, Output, Parameter

if TYPE_CHECKING:
    from comfy_api.latest import io

EnvironmentProvider = Callable[[], object]


class NodeDescription(TypedDict):
    """Static node data serializable without a ComfyUI process."""

    node_id: str
    display_name: str
    category: str
    description: str
    bundle: str
    batch: bool
    components: list[dict[str, object]]
    feedback: list[dict[str, str]]
    inputs: list[dict[str, object]]
    extra_inputs: list[dict[str, object]]
    outputs: list[dict[str, object]]
    parameters: list[dict[str, object]]


@dataclass(frozen=True, eq=False, slots=True)
class NodeGroup:
    """Use a group-specific environment for a subset of a bundle."""

    nodes: tuple[NodeDefinition, ...]
    get_env: EnvironmentProvider


@dataclass(frozen=True, eq=False)
class Registration:
    """A concrete type backed by the original fields, including for batch variants."""

    node_id: str
    node: NodeDefinition
    bundle_id: str
    get_env: EnvironmentProvider | None
    components: tuple[Component, ...]
    batch: bool = False

    @property
    def backend(self) -> Callable:
        """Expose the source callable for the release manifest and ordinary execution."""
        return self.node.backend

    def port_type(self, port: Input | Output) -> str:
        """Only expand the selected image input and its image results."""
        policy = self.node.execution
        if self.batch and policy is not None and port.type == "IMAGE_PATH" and (port is policy.source or isinstance(port, Output)):
            return "FOLDER_PATH"
        return port.type

    @cached_property
    def node_type(self) -> type[io.ComfyNode]:
        """Build the V3 class lazily and retain its identity for this registration."""
        from .comfy import build_node_type

        return build_node_type(self)

    def title(self, locale: str) -> str:
        """Share variant names between the native schema and translated descriptions."""
        words = self.node.translations.get(locale, {})
        title = words.get("title", self.node.display_name or self.node.node_id)
        if self.batch:
            return words.get("batch_title", f"批量{title}" if locale == "zh-CN" else f"Batch {title}")
        return title

    def describe(self, locale: str = "en") -> NodeDescription:
        """Return a fresh JSON-compatible projection for UI and Agent consumers."""
        node = self.node
        words = node.translations.get(locale, {})
        parameters = [self._field(param, "parameters", locale) for param in node.parameters]
        if self.batch:
            parameters.append({"id": "on_error", "type": "Combo", "options": list(node.execution.error_modes),
                               "default": node.execution.on_error,
                               "display_name": "帧处理失败时" if locale == "zh-CN" else "On frame error"})
        return {
            "node_id": self.node_id, "display_name": self.title(locale), "category": node.category,
            "description": words.get("description", node.description),
            "bundle": self.bundle_id, "batch": self.batch,
            "components": component_config(self.components),
            "feedback": [{"id": item.id, "type": item.type} for item in node.feedback],
            "inputs": [self._field(port, "inputs", locale) for port in node.inputs],
            "extra_inputs": [self._field(port, "inputs", locale) for port in node.extra_inputs],
            "outputs": [self._field(port, "outputs", locale) for port in node.outputs],
            "parameters": parameters,
        }

    def _field(self, item: Input | Output | Parameter, group: str, locale: str) -> dict[str, object]:
        words = self.node.translations.get(locale, {})
        key = f"{group}.{item.id}"
        label = words.get(key, words.get(item.id, item.display_name or item.id))
        help_text = words.get(f"{key}.description", words.get(f"{item.id}.description", item.description))
        data: dict[str, object] = {"id": item.id, "display_name": label}
        if help_text:
            data["description"] = help_text
        if isinstance(item, Parameter):
            data.update(type=item.type, default=item.default)
            for name in ("min", "max", "step"):
                if (limit := getattr(item, name)) is not None:
                    data[name] = limit
            if item.options:
                data["options"] = list(item.options)
            if item.relative_to is not None:
                data["relative_to"] = {"direction": "input", "port": item.relative_to.id}
            if item.tuning:
                data["tuning"] = list(words.get(f"{item.id}.tuning", item.tuning))
        else:
            data.update(type=self.port_type(item), preview=item.preview)
            if isinstance(item, Input):
                data["required"] = item.required
                if isinstance(item, MultiInput):
                    data["prefix"] = item.prefix
            else:
                data["generated"] = item.generated
        return data

    @property
    def locale(self) -> dict[str, object]:
        """Project the native Chinese nodeDefs entry using actual output indices."""
        description = self.describe("zh-CN")
        entry = {name: description[name] for name in ("display_name", "description")}
        inputs = {}
        outputs = {}
        for group in (description["inputs"], description["parameters"], description["extra_inputs"], description["outputs"]):
            for index, item in enumerate(group):
                text = {"name": item["display_name"]}
                if "description" in item:
                    text["tooltip"] = item["description"]
                if group is description["outputs"]:
                    outputs[str(index)] = text
                else:
                    inputs[item["id"]] = text
        if inputs:
            entry["inputs"] = inputs
        if outputs:
            entry["outputs"] = outputs
        return entry


@dataclass(frozen=True, eq=False)
class SoftwareBundle:
    """An ordered node collection independent of storage, HTTP and process startup."""

    id: str
    nodes: tuple[NodeDefinition | NodeGroup, ...]
    get_env: EnvironmentProvider | None = None
    enabled_by_default: bool = True
    category_labels: tuple[tuple[str, str], ...] = ()
    registrations: tuple[Registration, ...] = field(init=False, repr=False)

    def __post_init__(self) -> None:
        if not self.id:
            raise ValueError("Node registration requires a bundle ID")
        entries: list[Registration] = []
        for member in self.nodes:
            if isinstance(member, NodeGroup):
                nodes, provider = member.nodes, member.get_env
            else:
                nodes, provider = (member,), self.get_env
            if provider is not None and not callable(provider):
                raise ValueError(f"Bundle {self.id!r}: expected a callable environment provider, got {provider!r}")
            for node in nodes:
                components = resolve_components(node)
                entries.append(Registration(node.node_id, node, self.id, provider, components))
                if node.execution is not None:
                    batch_id = node.execution.node_id or f"{node.node_id}Batch"
                    entries.append(Registration(batch_id, node, self.id, provider, components, batch=True))
        _check_ids(entries)
        object.__setattr__(self, "registrations", tuple(entries))

    def node_types(self) -> tuple[type[io.ComfyNode], ...]:
        """Return V3 types without resolving an environment or running a backend."""
        return tuple(entry.node_type for entry in self.registrations)


def register_nodes(*bundles: SoftwareBundle) -> tuple[Registration, ...]:
    """Combine explicit sources in order, rejecting collisions across bundles."""
    entries = tuple(entry for bundle in bundles for entry in bundle.registrations)
    _check_ids(entries)
    return entries


def _check_ids(entries: Iterable[Registration]) -> None:
    owners: dict[str, str] = {}
    for entry in entries:
        if entry.node_id in owners:
            raise ValueError(f"Duplicate node ID {entry.node_id!r} in bundles {owners[entry.node_id]!r} and {entry.bundle_id!r}")
        owners[entry.node_id] = entry.bundle_id
