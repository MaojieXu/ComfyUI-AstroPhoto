"""Check backend dependency diagnostics without opening a library."""

from unittest.mock import Mock

from astrophoto.services.environment import diagnostics
from astrophoto.storage.library.layout import LibraryStorageLayout


def test_unconnected_storage_reports_ready_dependencies():
    """Installed packages alone cannot establish an active storage connection."""
    unconnected_storage_diagnostics = diagnostics.inspect_storage_dependencies(None)
    assert (
        not unconnected_storage_diagnostics.is_database_available
        and not unconnected_storage_diagnostics.is_postgres_connected
        and not unconnected_storage_diagnostics.is_zarr_connected
    )
    assert unconnected_storage_diagnostics.database_size_bytes is None
    assert unconnected_storage_diagnostics.managed_media_directory_path is None
    assert {
        dependency_status_record.dependency_package_name: dependency_status_record.dependency_health_status
        for dependency_status_record in unconnected_storage_diagnostics.runtime_dependency_statuses
    } == {
        "embedded-postgres": "ready",
        "psycopg": "ready",
        "psycopg-binary": "ready",
        "zarr": "ready",
        "numcodecs": "ready",
    }


def test_missing_postgres_tools_mark_dependency_as_broken(monkeypatch):
    """Report broken PostgreSQL tools by package name without leaking their path."""
    monkeypatch.setattr(
        diagnostics,
        "resolve_postgres_tools",
        Mock(side_effect=FileNotFoundError("private-path")),
    )
    broken_storage_diagnostics = diagnostics.inspect_storage_dependencies(None)
    reported_postgres_dependency = next(
        dependency_status_record
        for dependency_status_record in broken_storage_diagnostics.runtime_dependency_statuses
        if dependency_status_record.dependency_package_name == "embedded-postgres"
    )
    assert reported_postgres_dependency.dependency_health_status == "broken"
    assert "private-path" not in broken_storage_diagnostics.model_dump_json()


def test_zarr_loader_failure_marks_dependency_as_broken(tmp_path, monkeypatch):
    """Keep package loader errors separate from an active PostgreSQL connection."""
    original_import_module = diagnostics.import_module

    def import_storage_dependency(dependency_module_name: str):
        """Fail when dependency diagnostics loads the Zarr package.

        Args:
            dependency_module_name: Module name requested by dependency diagnostics.
        """
        if dependency_module_name == "zarr":
            raise OSError("private-zarr-loader-path")
        return original_import_module(dependency_module_name)

    monkeypatch.setattr(diagnostics, "import_module", import_storage_dependency)
    broken_storage_diagnostics = diagnostics.inspect_storage_dependencies(
        LibraryStorageLayout(tmp_path), postgres_server_metrics=("18.6", 4096)
    )
    assert broken_storage_diagnostics.is_database_available
    assert broken_storage_diagnostics.is_postgres_connected
    assert broken_storage_diagnostics.postgres_server_version == "18.6"
    assert broken_storage_diagnostics.database_size_bytes == 4096
    assert not broken_storage_diagnostics.is_zarr_connected
    reported_zarr_dependency = next(
        reported_storage_dependency
        for reported_storage_dependency in broken_storage_diagnostics.runtime_dependency_statuses
        if reported_storage_dependency.dependency_package_name == "zarr"
    )
    assert reported_zarr_dependency.dependency_health_status == "broken"
    assert "private-zarr-loader-path" not in broken_storage_diagnostics.model_dump_json()


def test_missing_and_incompatible_dependencies(monkeypatch):
    """Distinguish an absent distribution from an installed but unsupported release."""

    def read_package_version(installed_package_name: str) -> str:
        """Simulate a missing Zarr package alongside an incompatible driver version.

        Args:
            installed_package_name: Distribution name queried by dependency diagnostics.
        """
        if installed_package_name == "zarr":
            raise diagnostics.metadata.PackageNotFoundError(installed_package_name)
        return "0.0.0"

    monkeypatch.setattr(diagnostics.metadata, "version", read_package_version)
    dependency_status_by_name = {
        reported_storage_dependency.dependency_package_name: reported_storage_dependency.dependency_health_status
        for reported_storage_dependency in diagnostics.inspect_storage_dependencies(None).runtime_dependency_statuses
    }
    assert dependency_status_by_name["zarr"] == "missing"
    assert dependency_status_by_name["psycopg"] == "incompatible"
