"""Declare the file inputs and outputs a node can use in a preview chain."""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

Scalar = str | int | float | bool


class PreviewProcessor(Protocol):
    def __call__(
        self, node, storage, inputs: dict[str, Path], outputs: dict[str, Path],
        parameters: dict[str, Scalar], checkpoint: Callable[[], None],
    ) -> None: ...


@dataclass(frozen=True, slots=True)
class FilePreview:
    """Describe a file display, a source output, or processing on reduced files."""

    inputs: tuple[str, ...]
    outputs: tuple[str, ...] = ()
    required: tuple[tuple[str, ...], ...] = ()
    parameters: tuple[str, ...] = ()
    processor: PreviewProcessor | None = None
    revision: Callable | None = None

    @property
    def source(self) -> bool:
        return bool(self.outputs and self.processor is None)


def registered_file_previews(nodes):
    """Read preview declarations from the actual installed node classes."""
    result = {}
    for node in nodes:
        declaration = getattr(node, "astrophoto_definition", None)
        preview = getattr(node, "astrophoto_file_preview", getattr(declaration, "preview", None))
        if not isinstance(preview, FilePreview):
            continue
        schema = node.define_schema()
        result[schema.node_id] = (preview, tuple(port.id for port in schema.outputs), node)
    return result
