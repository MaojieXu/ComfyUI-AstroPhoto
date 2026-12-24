"""File signatures and extension hints shared by probes and conversion."""

from __future__ import annotations

from pathlib import Path

STATIC_RASTER_FORMATS = frozenset({"jpeg", "png", "tiff", "bmp", "webp"})
CAMERA_RAW_EXTENSIONS = {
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
_HEIF_FILE_EXTENSIONS = {".heic", ".heif"}
CAMERA_RAW_FORMATS = {media_filename_suffix[1:] for media_filename_suffix in CAMERA_RAW_EXTENSIONS}
HEIF_MEDIA_FORMATS = {"heif", "heic", "avif"}


def detect_media_format(file_header_bytes: bytes, media_filename_suffix: str) -> str:
    """Detect a media format from file bytes before consulting the extension.

    Args:
        file_header_bytes: Initial bytes read from the candidate file.
        media_filename_suffix: Lowercase filename suffix including the dot.
    """
    if file_header_bytes.startswith(b"SIMPLE  "):
        return "fits"
    if file_header_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if file_header_bytes.startswith(b"\xff\xd8\xff"):
        return "jpeg"
    if file_header_bytes.startswith(b"BM"):
        return "bmp"
    if file_header_bytes[:4] == b"RIFF" and file_header_bytes[8:12] == b"WEBP":
        return "webp"
    if file_header_bytes.startswith(b"LUCAM-RECORDER"):
        return "ser"
    if file_header_bytes[:4] == b"RIFF" and file_header_bytes[8:12] == b"AVI ":
        return "avi"
    if media_filename_suffix in CAMERA_RAW_EXTENSIONS:
        return media_filename_suffix[1:]
    if file_header_bytes[:4] in (b"II*\x00", b"MM\x00*", b"II+\x00", b"MM\x00+"):
        return "tiff"
    if file_header_bytes[4:8] == b"ftyp":
        media_brand_name = file_header_bytes[8:12].decode("ascii", errors="ignore").strip().lower()
        if media_brand_name in {"heic", "heix", "hevc", "hevx", "mif1", "msf1"}:
            return "heif"
        if media_brand_name in {"avif", "avis"}:
            return "avif"
        return "mov" if media_brand_name == "qt" else "mp4"
    if media_filename_suffix in _HEIF_FILE_EXTENSIONS:
        return media_filename_suffix[1:]
    return "unknown"


def collect_extension_warnings(
    media_file_path: Path,
    source_file_format: str,
) -> tuple[str, ...]:
    """Return a warning when a known content format conflicts with its suffix.

    Args:
        media_file_path: File whose suffix provides the caller-visible hint.
        source_file_format: Content-detected source format.
    """
    expected_file_extensions = {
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
    }.get(source_file_format, set())
    if not expected_file_extensions or media_file_path.suffix.lower() in expected_file_extensions:
        return ()
    return ("extension_content_mismatch",)
