"""Run independent resource declarations in an isolated application canvas."""

import numpy as np
from astropy.io import fits

from astrophoto.app import Application
from astrophoto.core.config import RuntimeAppSettings
from astrophoto.core.config.system import RuntimeCacheSettings, RuntimeSystemSettings
from astrophoto.services import LibraryServiceRegistry
from astrophoto.services.nodes.cache import CanvasCacheNodeRecord, CanvasCacheSnapshotRecord
from astrophoto.services.nodes.resources import run_resource_operation


def build_node_reference_payload(published_node_reference):
    """Project an internal published node reference into the public HTTP shape.

    Args:
        published_node_reference: Published node reference carrying internal field names.
    """
    return {
        "canvas_id": published_node_reference.target_canvas_identifier,
        "node_id": published_node_reference.canvas_node_identifier,
        "generation": published_node_reference.result_publication_generation,
        "port": published_node_reference.output_port_identifier,
    }


def write_frame(path, value):
    """Write one constant-valued mono frame."""
    fits.writeto(path, np.full((8, 8), value, dtype=np.int16))
    return path


def resource_app(tmp_path, entries):
    """Create a fresh library without the workstation cache reserve."""
    app = Application[LibraryServiceRegistry](
        RuntimeAppSettings(
            data_home=tmp_path / ".astrophoto",
            runtime_system_settings=RuntimeSystemSettings(cache=RuntimeCacheSettings(minimum_free_bytes=0)),
        ),
        trusted_local=True,
    )
    app.node_types = frozenset(entries)
    return app


def bind_canvas(app, media, entries, extra=()):
    """Bind fixture IDs to stable canvas positions and optional downstream nodes."""
    ordered = tuple(entries.items())
    all_entries = (*(entry for _, entry in ordered), *extra)
    locations = [str(i) for i in range(1, len(all_entries) + 1)]
    cache = app.node_cache
    canvas = cache.sync_canvas_cache(
        CanvasCacheSnapshotRecord(
            canvas="Resource Fixture",
            nodes=[
                CanvasCacheNodeRecord(id=location, name=entry.node.title.en, type=entry.node.node_id)
                for location, entry in zip(locations, all_entries, strict=True)
            ],
        )
    ).scope_canvas_identifier
    assert canvas is not None
    positions = {node_id: locations[index] for index, (node_id, _) in enumerate(ordered)}
    extras = locations[len(ordered) :]

    def run(node_id, trial=False, prompt_id=None, **values):
        """Execute one declared resource action against this canvas."""
        return run_resource_operation(
            entries[node_id], cache.node_result_store, media, canvas, positions[node_id], values, trial, lambda: None, prompt_id
        )

    return run, cache.node_result_store, canvas, positions, extras
