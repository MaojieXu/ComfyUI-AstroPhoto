"""Prepare full-size FITS inputs for trial and formal computation."""

from collections import OrderedDict
from collections.abc import Callable, Iterable, Iterator
from contextlib import AbstractContextManager, contextmanager
from importlib import import_module
from pathlib import Path
from threading import Lock
from typing import Any, NamedTuple, Protocol, cast

from ....nodes.fits.images import first_image
from ....nodes.fits.samples import sample_scale, working_divisor, working_scale
from .stretch import ChannelStretch, Pixels


class Header(Protocol):
    """Subset of the untyped Astropy Header API used in preview processing."""

    def __iter__(self) -> Iterator[str]: ...
    def __contains__(self, key: object) -> bool: ...
    def __getitem__(self, key: str) -> Any: ...
    def get(self, key: str, default: object = None) -> Any: ...
    def copy(self) -> "Header": ...
    def pop(self, key: str, default: object) -> object: ...


class ImageHDU(Protocol):
    shape: tuple[int, ...]
    header: Header
    data: Pixels


fits = import_module("astropy.io.fits")
_open_fits: Callable[..., AbstractContextManager[Iterable[object]]] = fits.open
_write_fits: Callable[..., None] = fits.writeto


class DisplayCache:
    """Bound display-only, owned byte buffers across all canvases of one result store."""

    def __init__(self, budget: int = 160 << 20):
        self.budget = budget
        self.entries: OrderedDict[tuple, Pixels] = OrderedDict()
        self.curves: OrderedDict[tuple, tuple[ChannelStretch, ...]] = OrderedDict()
        self.used = 0
        self.lock = Lock()

    def curve(self, key: tuple, calculate: Callable[[], tuple[ChannelStretch, ...]]) -> tuple[ChannelStretch, ...]:
        with self.lock:
            if key in self.curves:
                self.curves.move_to_end(key)
                return self.curves[key]
        result = calculate()
        with self.lock:
            self.curves[key] = result
            if len(self.curves) > 64:
                self.curves.popitem(last=False)
        return result

    def get(self, key: tuple) -> Pixels | None:
        with self.lock:
            value = self.entries.get(key)
            if value is not None:
                self.entries.move_to_end(key)
            return value

    def put(self, key: tuple, value: Pixels) -> None:
        if value.nbytes > self.budget:
            return
        with self.lock:
            if key in self.entries:
                return
            while self.used + value.nbytes > self.budget:
                self.used -= self.entries.popitem(last=False)[1].nbytes
            value.flags.writeable = False
            self.entries[key] = value
            self.used += value.nbytes

    def discard(self, generation: int) -> None:
        with self.lock:
            for key in list(self.curves):
                if key[0] == generation:
                    del self.curves[key]
            for key in list(self.entries):
                if key[0] == generation:
                    self.used -= self.entries.pop(key).nbytes


class MatrixFrame:
    """A borrowed top-down view of the published CPU tensor."""

    def __init__(self, tensor: Any, cache: DisplayCache | None = None, generation: int = 0):
        self.cache = cache
        self.generation = generation
        self.data = tensor.detach().numpy()[0].transpose(2, 0, 1)
        if self.data.shape[0] == 1:
            self.data = self.data[0]
        self.shape = self.data.shape
        self.header = {"BITPIX": -32}


@contextmanager
def open_image(path: Path | MatrixFrame) -> Iterator[ImageHDU]:
    """Read only paths already resolved by the asset service or held under a publication lease."""
    if isinstance(path, MatrixFrame):
        yield path
        return
    with _open_fits(path, mode="readonly", memmap=True, do_not_scale_image_data=True) as hdus:
        yield cast(ImageHDU, first_image(hdus))


def image_size(path: Path) -> tuple[int, int]:
    """Return width and height of the first supported image HDU without decoding its pixels."""
    with open_image(path) as hdu:
        height, width = hdu.shape[-2:]
    return width, height


def integer_range(header: Header) -> tuple[float, float] | None:
    """Map the stored FITS integer domain to physical samples. Floats have no implied limits."""
    bits = int(header["BITPIX"])
    if bits <= 0:
        return None
    samples = sample_scale(header)
    start = 0 if bits == 8 else -(1 << (bits - 1))
    a = start * samples.scale + samples.zero
    b = (start + (1 << bits) - 1) * samples.scale + samples.zero
    return (min(a, b), max(a, b)) if a != b else None


def default_display_range(header: Header) -> tuple[float, float]:
    return integer_range(header) or (0.0, 1.0)


def working_range(header: Header) -> tuple[float, float] | None:
    return (0.0, 1.0) if working_divisor(header) != 1 else integer_range(header)


def needs_conversion(header: Header) -> bool:
    return bool(header["BITPIX"] != -32 or header.get("BSCALE", 1) != 1 or header.get("BZERO", 0) != 0)


class WorkingFrame(NamedTuple):
    path: Path
    size: tuple[int, int]
    bounds: tuple[float, float] | None


def inspect_input(path: Path) -> tuple[WorkingFrame, int]:
    """Return the actual grid and reserve space only when decoding is necessary."""
    with open_image(path) as hdu:
        height, width = hdu.shape[-2:]
        frame = WorkingFrame(path, (width, height), working_range(hdu.header))
        if not needs_conversion(hdu.header):
            return frame, 0
        channels = hdu.shape[0] if len(hdu.shape) == 3 else 1
    payload = width * height * channels * 4
    block = 2880
    return frame, block + (payload + block - 1) // block * block


def convert_fits(source: Path, destination: Path) -> None:
    """Decode the original samples once, preserving the pixel grid and orientation."""
    with open_image(source) as hdu:
        header = hdu.header.copy()
        samples = working_scale(header)
        if working_divisor(header) != 1:
            header.pop("BUNIT", None)
        try:
            pixels = samples.working_pixels(hdu.data)
        finally:
            del hdu.data
    for key in ("BSCALE", "BZERO", "BLANK", "CHECKSUM", "DATASUM"):
        header.pop(key, None)
    _write_fits(destination, pixels, header=header)
