"""Display-only node previews and selection bindings."""

from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True)
class Preview:
    mode: Literal["input", "output"]
    port: str
    rectangle: str | None = None
    point: str | None = None

    @classmethod
    def input(cls, port: str, *, rectangle: str | None = None, point: str | None = None):
        """Display a FITS source and optionally write a selection to a string widget."""
        return cls("input", port, rectangle, point)

    @classmethod
    def output(cls, port: str):
        """Display the IMAGE returned on the named output after execution."""
        return cls("output", port)


def registered_widgets(node_types):
    """Expose display declarations from the actual host node list."""
    widgets = {}
    for node_type in node_types:
        declaration = getattr(node_type, "astrophoto_definition", None)
        preview = getattr(declaration, "preview", None)
        if isinstance(preview, Preview):
            widgets[declaration.node_id] = preview
    return widgets
