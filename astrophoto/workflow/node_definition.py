"""Declare an AstroPhoto workflow node with native ComfyUI V3 ports and execution."""

from collections.abc import Callable
from dataclasses import dataclass, field
from functools import cache

from ..core.errors import StorageError
from .preview.definition import Preview

__all__ = ["Input", "LocalizedText", "NodeDefinition", "Output", "Port", "Preview"]


@dataclass(frozen=True)
class LocalizedText:
    en: str
    zh: str


_DEFAULT_TITLE = LocalizedText("", "")


@dataclass(frozen=True)
class Port:
    id: str
    factory: Callable
    display_name: LocalizedText | None = None
    tooltip: LocalizedText | None = None
    type_name: str | None = None

    def build(self):
        text = {}
        if self.display_name is not None:
            text["display_name"] = self.display_name.en
        if self.tooltip is not None:
            text["tooltip"] = self.tooltip.en
        return self.factory(self.id, **text)

    @property
    def locale(self):
        text = {}
        if self.display_name is not None:
            text["name"] = self.display_name.zh
        if self.tooltip is not None:
            text["tooltip"] = self.tooltip.zh
        return text


def _port_factory(type_name, direction, options):
    def build(id, **text):
        from comfy_api.latest import io

        port_type = getattr(io, type_name, None)
        if port_type is None:
            if not type_name.isupper():
                raise ValueError(f"Unknown ComfyUI port type: {type_name}")
            port_type = io.Custom(type_name)
        return getattr(port_type, direction)(id=id, **options, **text)

    return build


def Input(id, type_name, *, display_name=None, tooltip=None, **options):
    """Declare a native input or widget by its V3 class name or custom socket type."""
    return Port(id, _port_factory(type_name, "Input", options), display_name, tooltip, type_name)


def Output(id, type_name, *, display_name=None, tooltip=None, **options):
    """Declare a native output by its V3 class name or custom socket type."""
    return Port(id, _port_factory(type_name, "Output", options), display_name, tooltip, type_name)


@dataclass(frozen=True, eq=False)
class NodeDefinition:
    """Adapt a Python backend that receives declared input values.

    Return one value for a single output, a tuple in output order for multiple
    outputs, or None for no outputs. A V3 NodeOutput can supply native UI data.
    Set with_node_context to receive the V3 node class before the input values.
    """

    node_id: str
    display_name: LocalizedText = field(default=_DEFAULT_TITLE, kw_only=True)
    description: LocalizedText = field(default=LocalizedText("", ""), kw_only=True)
    category: str = field(default="AstroPhoto", kw_only=True)
    backend: Callable
    inputs: tuple[Port, ...] = ()
    outputs: tuple[Port, ...] = ()
    parameters: tuple[Port, ...] = ()
    extra_inputs: tuple[Port, ...] = ()
    preview: Preview | None = None
    hidden: Callable | None = None
    is_output_node: bool = False
    search_aliases: tuple[str, ...] = ()
    with_node_context: bool = False
    not_idempotent: bool = False

    def __post_init__(self):
        if self.display_name is _DEFAULT_TITLE:
            object.__setattr__(self, "display_name", LocalizedText(self.node_id, self.node_id))
        if not isinstance(self.preview, Preview):
            return
        fields = self.inputs + self.parameters + self.extra_inputs
        if self.preview.mode == "files":
            ports = self.outputs if self.preview.origin == "source" else fields
            if (self.preview.origin == "source" or self.preview.port is not None) and not any(
                port.id == self.preview.port for port in ports
            ):
                raise ValueError(f"{self.node_id} has no file preview port {self.preview.port}")
            input_ids = {port.id for port in fields}
            for binding in (self.preview.cache_input, self.preview.selection):
                if binding is not None and binding not in input_ids:
                    raise ValueError(f"{self.node_id} has no file preview input {binding}")
            return
        if self.preview.mode == "candidate":
            if (self.preview.candidate is None or len(self.inputs) != 1 or self.inputs[0].id != self.preview.port
                    or self.inputs[0].type_name != "IMAGE_PATH"):
                raise ValueError(f"{self.node_id} candidate requires one IMAGE_PATH input and a renderer")
            return
        ports = self.outputs if self.preview.mode == "output" else fields
        expected = "IMAGE" if self.preview.mode == "output" else "IMAGE_PATH"
        if not any(port.id == self.preview.port and port.type_name == expected for port in ports):
            raise ValueError(f"{self.node_id} preview requires a declared {expected} port: {self.preview.port}")
        if self.preview.mode == "both" and not any(
            port.id == self.preview.output_port and port.type_name == "IMAGE" for port in self.outputs
        ):
            raise ValueError(f"{self.node_id} preview requires a declared IMAGE output: {self.preview.output_port}")
        if self.preview.mode in {"output", "both"}:
            object.__setattr__(self, "is_output_node", True)
        for target in (self.preview.rectangle, self.preview.point):
            if target is not None and not any(port.id == target and port.type_name in {"String", "STRING"} for port in fields):
                raise ValueError(f"{self.node_id} selection requires a declared string widget: {target}")

    def node_output(self, result):
        """Normalize the backend result to native ComfyUI output."""
        from comfy_api.latest import io

        if isinstance(result, io.NodeOutput):
            output = result
        else:
            output_count = len(self.outputs)
            if output_count == 1:
                output = io.NodeOutput(result)
            elif output_count == 0 and result is None:
                output = io.NodeOutput()
            elif isinstance(result, tuple) and len(result) == output_count:
                output = io.NodeOutput(*result)
            else:
                raise TypeError(f"{self.node_id} must return {output_count} outputs")
        if output.block_execution is not None:
            return output
        existing = output.ui if isinstance(output.ui, dict) else output.ui.as_dict() if output.ui else {}
        additions = {}
        if "astrophoto_paths" not in existing and any(
            port.type_name in {"IMAGE_PATH", "FOLDER_PATH"} for port in self.outputs
        ):
            additions["astrophoto_paths"] = [
                value if port.type_name in {"IMAGE_PATH", "FOLDER_PATH"} and isinstance(value, str) else None
                for port, value in zip(self.outputs, output.args, strict=True)
            ]
        if isinstance(self.preview, Preview) and self.preview.mode in {"output", "both"}:
            from comfy_api.latest import ui

            port_id = self.preview.output_port if self.preview.mode == "both" else self.preview.port
            index = next(index for index, port in enumerate(self.outputs) if port.id == port_id)
            additions["astrophoto_preview_images"] = ui.PreviewImage(output.args[index]).as_dict()["images"]
        if not additions:
            return output
        return io.NodeOutput(*output.args, expand=output.expand, ui={**existing, **additions})

    @property
    def locale(self):
        """Build the native ComfyUI nodeDefs.json entry without importing the host."""
        locale = {"display_name": self.display_name.zh, "description": self.description.zh}
        inputs = {port.id: text for port in self.inputs + self.parameters + self.extra_inputs if (text := port.locale)}
        outputs = {str(index): text for index, port in enumerate(self.outputs) if (text := port.locale)}
        if inputs:
            locale["inputs"] = inputs
        if outputs:
            locale["outputs"] = outputs
        return locale

    @cache
    def load(self, base=None):
        """Materialize one V3 class per declaration and base for the host registry."""
        from comfy_api.latest import io

        declaration = self

        class DeclaredNode(base or io.ComfyNode):
            astrophoto_preview = declaration.preview
            astrophoto_definition = declaration

            @classmethod
            def define_schema(cls):
                return io.Schema(
                    node_id=declaration.node_id,
                    display_name=declaration.display_name.en,
                    description=declaration.description.en,
                    category=declaration.category,
                    inputs=[port.build() for port in declaration.inputs + declaration.parameters + declaration.extra_inputs],
                    outputs=[port.build() for port in declaration.outputs],
                    hidden=list(declaration.hidden()) if declaration.hidden is not None else [],
                    search_aliases=list(declaration.search_aliases),
                    is_output_node=declaration.is_output_node,
                    not_idempotent=declaration.not_idempotent,
                )

            @classmethod
            def execute(cls, *args, **inputs):
                from time import monotonic
                from ..system import runlog

                node_id = declaration.node_id
                started = monotonic()
                runlog.record("node.execute", "started", source="host.node", node_id=node_id)
                if declaration.with_node_context:
                    args = (cls, *args)
                try:
                    result = declaration.node_output(declaration.backend(*args, **inputs))
                except BaseException as exc:
                    runlog.record("node.execute", "finished",
                                  outcome="cancelled" if type(exc).__name__ == "InterruptProcessingException" else "failed",
                                  error_code=getattr(exc, "code", None) or type(exc).__name__,
                                  duration_ms=(monotonic() - started) * 1000,
                                  source="host.node", node_id=node_id)
                    if isinstance(exc, StorageError):
                        message = str(exc)
                        prefix = f"AstroPhoto/{exc.code}: "
                        if not message.startswith(prefix):
                            text = prefix + message
                            if len(text) > 200:
                                text = text[:199] + "…"
                            raise StorageError(exc.code, text, details=exc.details) from exc
                    raise
                runlog.record("node.execute", "finished", outcome="succeeded",
                              duration_ms=(monotonic() - started) * 1000,
                              source="host.node", node_id=node_id)
                return result

        return DeclaredNode
