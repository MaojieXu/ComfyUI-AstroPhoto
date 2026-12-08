"""Declare an AstroPhoto workflow node with native ComfyUI V3 ports and execution."""

from collections.abc import Callable
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Literal, Protocol

from ..core.errors import StorageError
from .preview.definition import FilePreview


@dataclass(frozen=True)
class LocalizedText:
    en: str
    zh: str


class PreviewCandidate(Protocol):
    def __call__(self, source: Path, candidate: Path, checkpoint: Callable[[], None], /, **parameters) -> None: ...


@dataclass(frozen=True)
class PreviewConfig:
    """Opt in with a callable that reads the source and writes only the candidate FITS.

    Candidate previews use the parameter_change trigger.
    The callable receives (source, candidate, checkpoint, **declared_parameters).
    Set source_input to the IMAGE_PATH input supplying the comparison image.
    """

    trigger: Literal["parameter_change", "execution"]
    source_input: str = "image_path"
    candidate: PreviewCandidate | None = None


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
    display_name: LocalizedText
    description: LocalizedText
    category: str
    backend: Callable
    inputs: tuple[Port, ...] = ()
    outputs: tuple[Port, ...] = ()
    parameters: tuple[Port, ...] = ()
    extra_inputs: tuple[Port, ...] = ()
    preview: PreviewConfig | FilePreview | None = None
    hidden: Callable | None = None
    is_output_node: bool = False
    search_aliases: tuple[str, ...] = ()
    with_node_context: bool = False
    not_idempotent: bool = False

    def node_output(self, result):
        """Normalize the backend result to native ComfyUI output."""
        from comfy_api.latest import io

        if isinstance(result, io.NodeOutput):
            return result
        output_count = len(self.outputs)
        if output_count == 1:
            return io.NodeOutput(result)
        if output_count == 0 and result is None:
            return io.NodeOutput()
        if isinstance(result, tuple) and len(result) == output_count:
            return io.NodeOutput(*result)
        raise TypeError(f"{self.node_id} must return {output_count} outputs")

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
