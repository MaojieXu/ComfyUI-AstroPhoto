"""Read-only checks for the local environment page."""

import shutil
from importlib import import_module, metadata

from ...database.postgres.platform import resolve_postgres_tools
from ...schemas.environment import DependencyCheck, StorageDiagnostics
from ...storage.library.layout import LibraryStorageLayout

_PACKAGES = {
    "embedded-postgres": "18.6.3",
    "psycopg": "3.3.11",
    "psycopg-binary": "3.3.11",
    "zarr": "3.4.2",
    "numcodecs": None,
}


def disk_capacity(layout: LibraryStorageLayout | None) -> dict[str, int]:
    """Read total and free bytes when the media volume is available."""
    if layout is None:
        return {}
    try:
        usage = shutil.disk_usage(layout.library_root_path)
    except OSError:
        return {}
    return {"total": usage.total, "free": usage.free}


def _check(name: str, expected: str | None) -> DependencyCheck:
    """Report installation failures without exposing local paths or loading a cluster."""
    version = None
    try:
        version = metadata.version(name)
        if expected and version != expected:
            return DependencyCheck(name=name, version=version, status="incompatible")
        if name == "embedded-postgres":
            resolve_postgres_tools()
        elif name == "psycopg-binary":
            import_module("psycopg_binary.pq")
        else:
            import_module(name)
    except metadata.PackageNotFoundError:
        return DependencyCheck(name=name, status="missing")
    except Exception:
        # Native loaders and optional modules can raise package-specific errors.
        return DependencyCheck(name=name, version=version, status="broken")
    return DependencyCheck(name=name, version=version, status="ready")


def inspect_storage(layout: LibraryStorageLayout | None, *, server=None) -> StorageDiagnostics:
    """Keep active library health independent of the staged backend dependencies."""
    return StorageDiagnostics(
        database="PostgreSQL",
        postgres_connected=server is not None,
        zarr_connected=False,
        available=server is not None,
        version=server[0] if server else None,
        database_bytes=server[1] if server else None,
        media_path=str(layout.library_root_path / "storage") if layout else None,
        dependencies=[_check(name, expected) for name, expected in _PACKAGES.items()],
    )
