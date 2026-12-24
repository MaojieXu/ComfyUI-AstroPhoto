"""Read-only checks for the local environment page."""

import shutil
from importlib import import_module, metadata

from ...database.postgres.platform import resolve_postgres_tools
from ...schemas.environment import DependencyCheck, StorageDiagnostics
from ...storage.library.layout import LibraryStorageLayout

_dependency_versions_by_name = {
    "embedded-postgres": "18.6.3",
    "psycopg": "3.3.11",
    "psycopg-binary": "3.3.11",
    "zarr": "3.4.2",
    "numcodecs": None,
}


def read_storage_capacity(library_storage_layout: LibraryStorageLayout | None) -> dict[str, int]:
    """Read total and free bytes when the media volume is available.

    Args:
        library_storage_layout: Active library layout, absent if the library is offline.
    """
    if library_storage_layout is None:
        return {}
    try:
        volume_disk_usage = shutil.disk_usage(library_storage_layout.library_root_path)
    except OSError:
        return {}
    return {"total": volume_disk_usage.total, "free": volume_disk_usage.free}


def _check_runtime_dependency(dependency_package_name: str, expected_dependency_version: str | None) -> DependencyCheck:
    """Check installed metadata and loadability without exposing local paths.

    Args:
        dependency_package_name: Distribution to verify.
        expected_dependency_version: Required release, or no pin for transitive packages.
    """
    installed_package_version = None
    try:
        installed_package_version = metadata.version(dependency_package_name)
        if expected_dependency_version and installed_package_version != expected_dependency_version:
            return DependencyCheck(name=dependency_package_name, version=installed_package_version, status="incompatible")
        if dependency_package_name == "embedded-postgres":
            resolve_postgres_tools()
        elif dependency_package_name == "psycopg-binary":
            import_module("psycopg_binary.pq")
        else:
            import_module(dependency_package_name)
    except metadata.PackageNotFoundError:
        return DependencyCheck(name=dependency_package_name, status="missing")
    except Exception:
        # Native loaders and optional modules can raise package-specific errors.
        return DependencyCheck(name=dependency_package_name, version=installed_package_version, status="broken")
    return DependencyCheck(name=dependency_package_name, version=installed_package_version, status="ready")


def inspect_storage_dependencies(
    library_storage_layout: LibraryStorageLayout | None, *, postgres_server_metrics=None
) -> StorageDiagnostics:
    """Keep active library health independent of the staged backend dependencies."""
    return StorageDiagnostics(
        database="PostgreSQL",
        postgres_connected=postgres_server_metrics is not None,
        zarr_connected=False,
        available=postgres_server_metrics is not None,
        version=postgres_server_metrics[0] if postgres_server_metrics else None,
        database_bytes=postgres_server_metrics[1] if postgres_server_metrics else None,
        media_path=str(library_storage_layout.library_root_path / "storage") if library_storage_layout else None,
        dependencies=[
            _check_runtime_dependency(dependency_package_name, expected_dependency_version)
            for dependency_package_name, expected_dependency_version in _dependency_versions_by_name.items()
        ],
    )
