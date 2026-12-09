"""Declare node previews and their widget bindings."""

from dataclasses import dataclass
from typing import Literal

INSPECTOR_ANALYSIS = frozenset({"source", "size", "channels", "bitpix", "stretch", "factor"})
INSPECTOR_PARAMETERS = frozenset({"stretch_mode", "linked", "factor"})


@dataclass(frozen=True, slots=True)
class Inspector:
    """Declare which sections the node's detail window shows."""

    analysis: tuple[str, ...] = ()
    parameters: tuple[str, ...] = ()

    def __post_init__(self):
        unknown = (set(self.analysis) - INSPECTOR_ANALYSIS) | (set(self.parameters) - INSPECTOR_PARAMETERS)
        if unknown:
            raise ValueError(f"Unknown inspector section: {sorted(unknown)}")


@dataclass(frozen=True, slots=True)
class Preview:
    """Bind a display-only image preview and optional selection widgets."""

    mode: Literal["input", "output", "both", "files"]
    port: str | None
    rectangle: str | None = None
    point: str | None = None
    output_port: str | None = None
    origin: Literal["source", "inputs", "result"] | None = None
    result_key: str | None = None
    cache_input: str | None = None
    inspector: Inspector | None = None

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
        result_key: str | None = None, cache_input: str | None = None, inspector: Inspector | None = None,
    ):
        """Display connected input files or a registered result."""
        return cls("files", port, origin=origin, result_key=result_key,
                   cache_input=cache_input, inspector=inspector)
