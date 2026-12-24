"""Windows user-bound secrets kept outside the library."""

import ctypes
import json
import os
import secrets
from dataclasses import dataclass, field
from pathlib import Path
from uuid import NAMESPACE_URL, UUID, uuid5

from ...core.filesystem.operations import write_atomic_bytes
from ...core.filesystem.paths import resolve_checked_path


class _Blob(ctypes.Structure):
    """Represent a native Windows DATA_BLOB."""

    _fields_ = [("size", ctypes.c_ulong), ("data", ctypes.c_void_p)]


def _dpapi(payload: bytes, *, encrypt: bool) -> bytes:
    """Protect or recover bytes for the current Windows user without displaying UI."""
    api = ctypes.WinDLL("crypt32", use_last_error=True)
    operation = api.CryptProtectData if encrypt else api.CryptUnprotectData
    buffer = ctypes.create_string_buffer(payload)
    source = _Blob(len(payload), ctypes.addressof(buffer))
    result = _Blob()
    if not operation(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(result)):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return ctypes.string_at(result.data, result.size)
    finally:
        ctypes.memset(result.data, 0, result.size)
        ctypes.windll.kernel32.LocalFree(ctypes.c_void_p(result.data))


@dataclass(frozen=True, slots=True)
class Credentials:
    """Keep both passwords out of object representations."""

    admin: str = field(repr=False)
    application: str = field(repr=False)


def directory_id(path: Path) -> tuple[int, int]:
    """Identify the same directory across a same-volume publication rename."""
    info = resolve_checked_path(path).stat()
    return info.st_dev, info.st_ino


@dataclass(frozen=True, slots=True)
class CredentialStore:
    """Store DPAPI records independently from the database directory."""

    directory: Path = field(default_factory=lambda: Path(os.environ["LOCALAPPDATA"]) / "AstroPhoto" / "credentials")

    def _file(self, instance_id: str) -> Path:
        """Resolve a canonical per-instance file without following links."""
        return resolve_checked_path(self.directory / f"{UUID(instance_id)}.dpapi")

    def create(self, instance_id: str, data: Path) -> Credentials:
        """Bind two independent secrets to one cluster and never overwrite another."""
        destination = self._file(instance_id)
        destination.parent.mkdir(parents=True, exist_ok=True)
        credentials = Credentials(secrets.token_urlsafe(32), secrets.token_urlsafe(32))
        record = [instance_id, directory_id(data.parent), directory_id(data), credentials.admin, credentials.application]
        write_atomic_bytes(destination, _dpapi(json.dumps(record).encode(), encrypt=True), should_replace_destination=False)
        return credentials

    def load(self, instance_id: str, data: Path) -> Credentials:
        """Reject missing, foreign or damaged secrets before executing cluster tools."""
        path = self._file(instance_id)
        if path.stat().st_size > 8192 or path.stat().st_nlink != 1:
            raise ValueError("Invalid credential file")
        owner, folder, identity, admin, application = json.loads(_dpapi(path.read_bytes(), encrypt=False))
        if owner != instance_id or folder != list(directory_id(data.parent)) or identity != list(directory_id(data)):
            raise ValueError("Credential binding mismatch")
        return Credentials(admin, application)

    def discard_unpublished(self, root: Path, instance_id: str) -> None:
        """Retire a verified discarded stage after its server and files are gone."""
        self.pending(root).unlink()
        self._file(instance_id).unlink()

    def pending(self, root: Path) -> Path:
        """Locate one private initialization record for the locked target."""
        key = uuid5(NAMESPACE_URL, os.path.normcase(str(root)))
        return resolve_checked_path(self.directory / f"{key}.pending")

    def remember(self, root: Path, instance_id: str) -> None:
        """Persist recovery information before a staging server can start."""
        payload = json.dumps([str(root), instance_id]).encode()
        write_atomic_bytes(self.pending(root), _dpapi(payload, encrypt=True), should_replace_destination=False)

    def interrupted(self, root: Path) -> str | None:
        """Only accept records made for this exact target by the same user."""
        try:
            payload = self.pending(root).read_bytes()
        except FileNotFoundError:
            return None
        target, instance_id = json.loads(_dpapi(payload, encrypt=False))
        if root != Path(target) or str(UUID(instance_id)) != instance_id:
            raise ValueError("Invalid pending library")
        return instance_id
