"""Run registered nodes against an isolated NodeResults cache."""

from collections.abc import Mapping, Sequence

import numpy as np
import pytest
from astropy.io import fits

from astrophoto.core.config.system import RuntimeCacheSettings
from astrophoto.nodes import register
from astrophoto.services.nodes.cache import CanvasCacheNodeRecord, CanvasCacheSnapshotRecord, CanvasResultCache
from astrophoto.services.nodes.execution import PublishedNodeExecutionResult, run_node_operation
from astrophoto.services.nodes.results import PublishedNodeReference, PublishedResultMetadata
from astrophoto_software.basic_nodes.bundle import BasicNodesBundle


class NodeRunner:
    def __init__(self, root):
        self.entries = {entry.node.node_id: entry for entry in register(BasicNodesBundle)}
        self.node_ids = {node_id: str(index) for index, node_id in enumerate(self.entries, 2)}
        types = ("FixtureSource", *self.entries)
        self.cache = CanvasResultCache(root, RuntimeCacheSettings(minimum_free_bytes=0))
        self.cache.start_canvas_cache(frozenset(types))
        nodes = [CanvasCacheNodeRecord(id="1", name="Inputs", type="FixtureSource")]
        nodes.extend(CanvasCacheNodeRecord(id=node, name=node_id, type=node_id) for node_id, node in self.node_ids.items())
        self.scope = self.cache.sync_canvas_cache(CanvasCacheSnapshotRecord(canvas="Test", nodes=nodes)).scope_canvas_identifier
        assert self.scope is not None
        self.results = self.cache.node_result_store

    def close(self):
        self.cache.close_canvas_cache()

    def publish(
        self,
        files: Mapping[str, np.ndarray | Sequence[np.ndarray]],
        *,
        orders: Mapping[str, str] | None = None,
        exposures: Mapping[str, float] | None = None,
        ranges: Mapping[str, tuple[float, float]] | None = None,
    ) -> dict[str, PublishedNodeReference | tuple[PublishedNodeReference, ...]]:
        ports: list[tuple[str, np.ndarray, int]] = []
        for name, value in files.items():
            if isinstance(value, np.ndarray):
                ports.append((name, value, 1))
            else:
                frames = tuple(value)
                ports.extend((f"{name}.{index}", frame, len(frames)) for index, frame in enumerate(frames))
        total = sum(image.nbytes for _, image, _ in ports)
        with self.results.begin_result_stage(self.scope, "1", "output", (), total, registered_node_type="FixtureSource") as run:
            for port, image, count in ports:
                path = run.staged_result_store.allocate_output_file_path(port, port + ".fits")
                header = fits.Header(
                    {
                        "ROWORDER": (orders or {}).get(port, "TOP-DOWN"),
                        "EXPTIME": (exposures or {}).get(port, 30.0),
                        "BUNIT": "adu",
                    }
                )
                array = np.asarray(image, dtype=np.float32)
                fits.writeto(path, array, header)
                run.result_metadata_by_port[path.stem] = PublishedResultMetadata(
                    original_pixel_dimensions=(array.shape[-1], array.shape[-2]),
                    display_value_bounds=(ranges or {}).get(port),
                    member_frame_count=count,
                )
        refs: dict[str, PublishedNodeReference | tuple[PublishedNodeReference, ...]] = {}
        for name, value in files.items():
            if isinstance(value, np.ndarray):
                refs[name] = run.create_node_reference(name)
            else:
                refs[name] = tuple(run.create_node_reference(f"{name}.{index}") for index in range(len(value)))
        return refs

    def run(
        self,
        node_id: str,
        supplied: Mapping[str, object],
        *,
        preview: bool = False,
        frame: int | None = None,
    ) -> PublishedNodeExecutionResult:
        values = dict(supplied)
        if frame is not None:
            values["astrophoto_frame"] = frame
        return run_node_operation(
            self.entries[node_id],
            self.results,
            self.scope,
            self.node_ids[node_id],
            values,
            preview,
        )

    def refs(self, node_id: str, publication: PublishedNodeExecutionResult, port: str = "result") -> tuple[PublishedNodeReference, ...]:
        output = next(output for output in self.entries[node_id].outputs if output.id == port)
        value = publication.resolve_output_port(output)
        return value if isinstance(value, tuple) else (value,)

    def read(self, ref: PublishedNodeReference, *, formal: bool):
        with self.results.acquire_result_path(ref, is_formal_lease=formal) as path:
            data, header = fits.getdata(path, header=True, memmap=False)
        return np.asarray(data), header


@pytest.fixture
def runner(tmp_path):
    instance = NodeRunner(tmp_path)
    try:
        yield instance
    finally:
        instance.close()
