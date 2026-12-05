"""Extension identity and common helpers for small JSON files."""

import json
import os
import tempfile
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from .errors import ConfigurationError, StorageError
from .paths import data_home
from ..storage.paths import rename_noreplace, retry_windows_file_operation

DEFAULT_PREVIEW_LONGEST_EDGE = 1024
PREVIEW_INPUT_FACTORS = (1, 2, 4)
DEFAULT_CANVAS_PREVIEW = {"width": 480, "max_height": 320}
CANVAS_PREVIEW_MIN = 64
CANVAS_PREVIEW_MAX = 4096
CONFIG_JSON_SIZE_LIMIT = 65536


@dataclass(frozen=True)
class AppConfig:
    extension_id: str
    version: str
    data_home: Path


def load_config(environ: Mapping[str, str] | None = None) -> AppConfig:
    metadata_path = Path(__file__).resolve().parents[2] / "pyproject.toml"
    try:
        project = tomllib.loads(metadata_path.read_text(encoding="utf-8"))["project"]
        name, version = project["name"], project["version"]
        if not isinstance(name, str) or not isinstance(version, str) or not name or not version:
            raise ValueError("missing identity")
    except (OSError, ValueError, KeyError) as exc:
        raise ConfigurationError("Cannot read Extension identity from pyproject.toml") from exc
    return AppConfig(name, version, data_home(environ))


def read_json(path: Path) -> dict:
    if path.stat().st_size > CONFIG_JSON_SIZE_LIMIT:
        raise ValueError("Configuration exceeds size limit")
    result = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(result, dict):
        raise ValueError("Expected a JSON object")
    return result


def sync_directory(path: Path) -> None:
    if os.name != "nt":
        fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


def write_json_atomically(path: Path, data: dict, *, replace=True) -> None:
    fd, temporary = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(data, stream, ensure_ascii=False, allow_nan=False)
            stream.flush()
            os.fsync(stream.fileno())
        if replace:
            retry_windows_file_operation(lambda: os.replace(temporary, path))
        else:
            retry_windows_file_operation(lambda: rename_noreplace(Path(temporary), path))
        sync_directory(path.parent)
    finally:
        Path(temporary).unlink(missing_ok=True)


def validate_preview_input_factor(value) -> int:
    if type(value) is not int or value not in PREVIEW_INPUT_FACTORS:
        raise StorageError("INVALID_PREVIEW_RESOLUTION")
    return value


def validate_canvas_preview(value) -> dict:
    if not isinstance(value, dict) or value.keys() != DEFAULT_CANVAS_PREVIEW.keys() or any(
        type(size) is not int or not CANVAS_PREVIEW_MIN <= size <= CANVAS_PREVIEW_MAX for size in value.values()
    ):
        raise StorageError("INVALID_PREVIEW_RESOLUTION")
    return value


def canvas_preview(settings: dict) -> dict:
    return validate_canvas_preview(settings.get("preview", {}).get("canvas", DEFAULT_CANVAS_PREVIEW)).copy()
