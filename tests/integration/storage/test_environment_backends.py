"""Check backend dependency diagnostics without opening a library."""

from astrophoto.services.environment import diagnostics as diagnostics


def test_unconnected_dependencies(monkeypatch):
    snapshot = diagnostics.inspect_storage(None)
    assert not snapshot.available and not snapshot.postgres_connected and not snapshot.zarr_connected
    assert snapshot.database_bytes is None and snapshot.media_path is None
    assert all(item.status == "ready" for item in snapshot.dependencies), snapshot.dependencies
    monkeypatch.setattr(diagnostics, "resolve_postgres_tools", lambda: (_ for _ in ()).throw(FileNotFoundError("private-path")))
    broken = diagnostics.inspect_storage(None)
    assert broken.dependencies[0].status == "broken"
    assert "private-path" not in broken.model_dump_json()


def test_missing_and_incompatible(monkeypatch):
    def version(name):
        """Simulate a missing module alongside an incompatible driver."""
        if name == "zarr":
            raise diagnostics.metadata.PackageNotFoundError(name)
        return "0.0.0"

    monkeypatch.setattr(diagnostics.metadata, "version", version)
    checks = diagnostics.inspect_storage(None).dependencies
    states = {item.name: item.status for item in checks}
    assert states["zarr"] == "missing" and states["psycopg"] == "incompatible"
