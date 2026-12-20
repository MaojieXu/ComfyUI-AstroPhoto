"""File signatures and extension hints shared by probes and conversion."""

from __future__ import annotations

from pathlib import Path

STATIC_FORMATS = frozenset({"jpeg", "png", "tiff", "bmp", "webp"})
RAW_EXTENSIONS = {
    ".3fr",
    ".ari",
    ".arw",
    ".bay",
    ".cap",
    ".cr2",
    ".cr3",
    ".crw",
    ".dcr",
    ".dcs",
    ".dng",
    ".drf",
    ".eip",
    ".erf",
    ".fff",
    ".gpr",
    ".iiq",
    ".k25",
    ".kdc",
    ".mdc",
    ".mef",
    ".mos",
    ".mrw",
    ".nef",
    ".nrw",
    ".obm",
    ".orf",
    ".pef",
    ".ptx",
    ".pxn",
    ".r3d",
    ".raf",
    ".raw",
    ".rw2",
    ".rwl",
    ".rwz",
    ".sr2",
    ".srf",
    ".srw",
    ".x3f",
}
_HEIF_EXTENSIONS = {".heic", ".heif"}
RAW_FORMATS = {suffix[1:] for suffix in RAW_EXTENSIONS}
HEIF_FORMATS = {"heif", "heic", "avif"}


def sniff_format(header: bytes, extension: str) -> str:
    if header.startswith(b"SIMPLE  "):
        return "fits"
    if header.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if header.startswith(b"\xff\xd8\xff"):
        return "jpeg"
    if header.startswith(b"BM"):
        return "bmp"
    if header[:4] == b"RIFF" and header[8:12] == b"WEBP":
        return "webp"
    if header.startswith(b"LUCAM-RECORDER"):
        return "ser"
    if header[:4] == b"RIFF" and header[8:12] == b"AVI ":
        return "avi"
    if extension in RAW_EXTENSIONS:
        return extension[1:]
    if header[:4] in (b"II*\x00", b"MM\x00*", b"II+\x00", b"MM\x00+"):
        return "tiff"
    if header[4:8] == b"ftyp":
        brand = header[8:12].decode("ascii", errors="ignore").strip().lower()
        if brand in {"heic", "heix", "hevc", "hevx", "mif1", "msf1"}:
            return "heif"
        if brand in {"avif", "avis"}:
            return "avif"
        return "mov" if brand == "qt" else "mp4"
    if extension in _HEIF_EXTENSIONS:
        return extension[1:]
    return "unknown"


def extension_warnings(path: Path, source_format: str) -> tuple[str, ...]:
    expected = {
        "fits": {".fit", ".fits", ".fts"},
        "bmp": {".bmp"},
        "webp": {".webp"},
        "jpeg": {".jpg", ".jpeg"},
        "png": {".png"},
        "tiff": {".tif", ".tiff"},
        "ser": {".ser"},
        "avi": {".avi"},
        "mp4": {".mp4"},
        "mov": {".mov"},
    }.get(source_format, set())
    return () if not expected or path.suffix.lower() in expected else ("extension_content_mismatch",)
