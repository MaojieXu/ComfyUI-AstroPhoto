"""Verified identities for CFA position planes carried between folder nodes."""

import hashlib
import json
from pathlib import Path
from uuid import UUID

from ._dependencies import errors

MANIFEST = ".astrophoto-frames.json"
BRANCHES = ("CFA0", "CFA1", "CFA2", "CFA3")
FITS_SUFFIXES = {".fit", ".fits", ".fts"}


def digest(path):
    value = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            value.update(block)
    return value.hexdigest()


def _invalid(detail):
    raise errors.StorageError("SIRIL_FRAME_INVALID", detail)


def read_manifest(directory, *, required=False):
    directory = Path(directory)
    manifest = directory / MANIFEST
    if not manifest.exists():
        if required:
            _invalid("CFA frame identity information is missing")
        return None
    try:
        data = json.loads(manifest.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or data.get("version") != 1 or not isinstance(data.get("frames"), list):
            raise ValueError("invalid manifest schema")
        result = {}
        identities = set()
        for entry in data["frames"]:
            if not isinstance(entry, dict) or set(entry) != {"file", "frame_id", "branch", "sha256"}:
                raise ValueError("invalid frame entry")
            name, frame_id, branch, expected = (entry[k] for k in ("file", "frame_id", "branch", "sha256"))
            if (not isinstance(name, str) or name in ("", ".", "..") or Path(name).name != name
                or "/" in name or "\\" in name or Path(name).suffix.lower() not in FITS_SUFFIXES):
                raise ValueError("invalid frame filename")
            if not isinstance(frame_id, str) or str(UUID(frame_id)) != frame_id or branch not in BRANCHES:
                raise ValueError("invalid frame identity")
            identity = (frame_id, branch)
            if name.casefold() in result or identity in identities:
                raise ValueError("duplicate frame or identity")
            path = directory / name
            if path.is_symlink() or not path.is_file() or not isinstance(expected, str) or digest(path) != expected:
                raise ValueError("missing or modified frame")
            result[name.casefold()] = entry
            identities.add(identity)
        actual = {p.name.casefold() for p in directory.iterdir() if p.is_file() and p.suffix.lower() in FITS_SUFFIXES}
        if actual != set(result):
            raise ValueError("frame list differs from directory")
        return result
    except (OSError, ValueError, TypeError, KeyError) as exc:
        _invalid(f"Invalid CFA frame identity information: {exc}")


def write_manifest(directory, entries):
    directory = Path(directory)
    frames = []
    for name, frame_id, branch in entries:
        frames.append({"file": name, "frame_id": frame_id, "branch": branch,
                       "sha256": digest(directory / name)})
    (directory / MANIFEST).write_text(json.dumps({"version": 1, "frames": frames}, ensure_ascii=False,
                                                indent=2) + "\n", encoding="utf-8")
    read_manifest(directory, required=True)


def group_planes(directories):
    if len(directories) != 4:
        _invalid("Four CFA plane folders are required")
    groups = {}
    for branch, folder in zip(BRANCHES, directories, strict=True):
        records = read_manifest(folder, required=True)
        for entry in records.values():
            if entry["branch"] != branch:
                _invalid(f"Expected {branch} frames")
            groups.setdefault(entry["frame_id"], {})[branch] = Path(folder) / entry["file"]
    return groups
