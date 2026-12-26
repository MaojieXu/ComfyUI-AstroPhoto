"""Read-only checks for the local environment page."""

import shutil
from importlib import import_module, metadata

from ...database.postgres.platform import resolve_postgres_tools
from ...schemas.environment import LibraryStorageDiagnosticsRecord, RuntimeDependencyStatus
from ...storage.library.layout import LibraryStorageLayout

_REQUIRED_VERSIONS_BY_PACKAGE = {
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


def _check_runtime_dependency(dependency_package_name: str, expected_dependency_version: str | None) -> RuntimeDependencyStatus:
    """Check installed metadata and loadability without exposing local paths.

    Args:
        dependency_package_name: Distribution to verify.
        expected_dependency_version: Required release, or no pin for transitive packages.
    """
    installed_package_version = None
    try:
        installed_package_version = metadata.version(dependency_package_name)
        if expected_dependency_version and installed_package_version != expected_dependency_version:
            return RuntimeDependencyStatus(
                dependency_package_name=dependency_package_name,
                installed_package_version=installed_package_version,
                dependency_health_status="incompatible",
            )
        if dependency_package_name == "embedded-postgres":
            resolve_postgres_tools()
        elif dependency_package_name == "psycopg-binary":
            import_module("psycopg_binary.pq")
        else:
            import_module(dependency_package_name)
    except metadata.PackageNotFoundError:
        return RuntimeDependencyStatus(
            dependency_package_name=dependency_package_name,
            dependency_health_status="missing",
        )
    except Exception:
        # Native loaders and optional modules can raise package-specific errors.
        return RuntimeDependencyStatus(
            dependency_package_name=dependency_package_name,
            installed_package_version=installed_package_version,
            dependency_health_status="broken",
        )
    return RuntimeDependencyStatus(
        dependency_package_name=dependency_package_name,
        installed_package_version=installed_package_version,
        dependency_health_status="ready",
    )


def inspect_storage_dependencies(
    library_storage_layout: LibraryStorageLayout | None, *, postgres_server_metrics: tuple[str, int] | None = None
) -> LibraryStorageDiagnosticsRecord:
    """Report the current library separately from installed package health.

    Args:
        library_storage_layout: Active library location, if a library is bound.
        postgres_server_metrics: Server version and database size in bytes from the same read session.

    Returns:
        Connection status, storage paths and dependency status without loader exceptions.
    """
    is_postgres_connected = postgres_server_metrics is not None
    postgres_server_version, database_size_bytes = postgres_server_metrics or (None, None)
    return LibraryStorageDiagnosticsRecord(
        database_engine_name="PostgreSQL",
        is_postgres_connected=is_postgres_connected,
        is_zarr_connected=False,
        is_database_available=is_postgres_connected,
        postgres_server_version=postgres_server_version,
        database_size_bytes=database_size_bytes,
        managed_media_directory_path=(str(library_storage_layout.library_root_path / "storage") if library_storage_layout else None),
        runtime_dependency_statuses=[
            _check_runtime_dependency(dependency_package_name, expected_dependency_version)
            for dependency_package_name, expected_dependency_version in _REQUIRED_VERSIONS_BY_PACKAGE.items()
        ],
    )
