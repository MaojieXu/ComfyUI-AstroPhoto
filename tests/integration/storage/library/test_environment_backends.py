"""Check backend dependency diagnostics without opening a library."""

from astrophoto.services.environment import diagnostics as diagnostics


def test_unconnected_storage_reports_ready_dependencies():
    unconnected_storage_diagnostics = diagnostics.inspect_storage_dependencies(None)
    assert (
        not unconnected_storage_diagnostics.available
        and not unconnected_storage_diagnostics.postgres_connected
        and not unconnected_storage_diagnostics.zarr_connected
    )
    assert unconnected_storage_diagnostics.database_bytes is None
    assert unconnected_storage_diagnostics.media_path is None
    assert all(
        reported_storage_dependency.status == "ready" for reported_storage_dependency in unconnected_storage_diagnostics.dependencies
    ), unconnected_storage_diagnostics.dependencies


def test_broken_postgres_tools_reports_degraded_dependency(monkeypatch):
    monkeypatch.setattr(
        diagnostics,
        "resolve_postgres_tools",
        lambda: (_ for _ in ()).throw(FileNotFoundError("private-path")),
    )
    broken_storage_diagnostics = diagnostics.inspect_storage_dependencies(None)
    assert broken_storage_diagnostics.dependencies[0].status == "broken"
    assert "private-path" not in broken_storage_diagnostics.model_dump_json()


def test_broken_zarr_loader_reports_degraded_dependency(monkeypatch):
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
    broken_storage_diagnostics = diagnostics.inspect_storage_dependencies(None)
    reported_zarr_dependency = next(
        reported_storage_dependency
        for reported_storage_dependency in broken_storage_diagnostics.dependencies
        if reported_storage_dependency.name == "zarr"
    )
    assert reported_zarr_dependency.status == "broken"
    assert "private-zarr-loader-path" not in broken_storage_diagnostics.model_dump_json()


def test_missing_and_incompatible_dependencies(monkeypatch):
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
        reported_storage_dependency.name: reported_storage_dependency.status
        for reported_storage_dependency in diagnostics.inspect_storage_dependencies(None).dependencies
    }
    assert dependency_status_by_name["zarr"] == "missing"
    assert dependency_status_by_name["psycopg"] == "incompatible"
