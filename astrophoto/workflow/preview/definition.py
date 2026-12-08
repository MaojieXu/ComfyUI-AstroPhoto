"""Declare node previews and their widget bindings."""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, Protocol

class PreviewCandidate(Protocol):
    def __call__(self, source: Path, candidate: Path, checkpoint: Callable[[], None], /, **parameters) -> None: ...


@dataclass(frozen=True, slots=True)
class Preview:
    """Bind a display-only image preview and optional selection widgets."""

    mode: Literal["input", "output", "both", "files", "candidate"]
    port: str | None
    rectangle: str | None = None
    point: str | None = None
    output_port: str | None = None
    origin: Literal["source", "inputs", "result"] | None = None
    selection: str | None = None
    result_key: str | None = None
    cache_input: str | None = None
    action: Literal["copy"] | None = None
    candidate: PreviewCandidate | None = None

    @classmethod
    def input(cls, port: str, *, rectangle: str | None = None, point: str | None = None):
        """Preview a FITS source with optional selection writeback."""
        return cls("input", port, rectangle, point)

    @classmethod
    def output(cls, port: str):
        """Display an IMAGE returned by execution."""
        return cls("output", port)

    @classmethod
    def both(cls, input_port: str, output_port: str, *, rectangle: str | None = None, point: str | None = None):
        """Preview an input and an execution output in one widget."""
        return cls("both", input_port, rectangle, point, output_port)


    @classmethod
    def files(
        cls, origin: Literal["source", "inputs", "result"], *, port: str | None = None,
        selection: str | None = None, result_key: str | None = None,
        cache_input: str | None = None, action: Literal["copy"] | None = None,
    ):
        """Display selected files, connected input files, or a registered result."""
        return cls("files", port, origin=origin, selection=selection,
                   result_key=result_key, cache_input=cache_input, action=action)

    @classmethod
    def parameter_change(cls, port: str, candidate: PreviewCandidate):
        """Compare the input with a candidate generated from editor parameters."""
        return cls("candidate", port, candidate=candidate)
