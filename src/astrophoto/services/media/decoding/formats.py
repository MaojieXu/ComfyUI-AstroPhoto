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
HEIF_MEDIA_FORMATS = ("heic", "heif", "avif")
# The longest initial probe reads through the PNG IHDR color type at byte 25.
PNG_IHDR_PROBE_BYTES = 26
PNG_SIGNATURE_BYTES = b"\x89PNG\r\n\x1a\n"
SER_MAGIC_SIGNATURE = b"LUCAM-RECORDER"
_EXTENSIONS_BY_FORMAT = {
    "fits": (".fit", ".fits", ".fts"),
    "bmp": (".bmp",),
    "webp": (".webp",),
    "jpeg": (".jpg", ".jpeg"),
    "png": (".png",),
    "tiff": (".tif", ".tiff"),
    "ser": (".ser",),
    "avi": (".avi",),
    "mp4": (".mp4",),
    "mov": (".mov",),
}


def get_media_suffixes(is_video_selection: bool) -> set[str]:
    """Return candidate extensions without opening any source file.

    Args:
        is_video_selection: Whether to include video containers instead of still images.
    """
    video_format_names = {"ser", "avi", "mov", "mp4"}
    accepted_source_suffixes = {
        source_filename_extension
        for media_format_name, media_format_extensions in _EXTENSIONS_BY_FORMAT.items()
        if (media_format_name in video_format_names) == is_video_selection
        for source_filename_extension in media_format_extensions
    }
    return accepted_source_suffixes if is_video_selection else accepted_source_suffixes | CAMERA_RAW_EXTENSIONS


def detect_media_format(file_header_bytes: bytes, media_filename_suffix: str) -> str:
    """Identify signatures, giving RAW suffixes priority over TIFF and ISO containers.

    Args:
        file_header_bytes: Initial bytes read from the candidate file.
        media_filename_suffix: Lowercase filename suffix including the dot.
    """
    if file_header_bytes.startswith(b"SIMPLE  "):
        return "fits"
    if file_header_bytes.startswith(PNG_SIGNATURE_BYTES):
        return "png"
    if file_header_bytes.startswith(b"\xff\xd8\xff"):
        return "jpeg"
    if file_header_bytes.startswith(b"BM"):
        return "bmp"
    if file_header_bytes[:4] == b"RIFF" and file_header_bytes[8:12] == b"WEBP":
        return "webp"
    if file_header_bytes.startswith(SER_MAGIC_SIGNATURE):
        return "ser"
    if file_header_bytes[:4] == b"RIFF" and file_header_bytes[8:12] == b"AVI ":
        return "avi"
    if media_filename_suffix in CAMERA_RAW_EXTENSIONS:
        return media_filename_suffix[1:]
    if file_header_bytes[:4] in (b"II*\x00", b"MM\x00*", b"II+\x00", b"MM\x00+"):
        return "tiff"
    if file_header_bytes[4:8] == b"ftyp":
        container_major_brand = file_header_bytes[8:12].decode("ascii", errors="ignore").strip().lower()
        if container_major_brand in {"heic", "heix", "hevc", "hevx", "mif1", "msf1"}:
            return "heif"
        if container_major_brand in {"avif", "avis"}:
            return "avif"
        return "mov" if container_major_brand == "qt" else "mp4"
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
    expected_file_extensions = _EXTENSIONS_BY_FORMAT.get(source_file_format)
    if not expected_file_extensions or media_file_path.suffix.lower() in expected_file_extensions:
        return ()
    return ("extension_content_mismatch",)
