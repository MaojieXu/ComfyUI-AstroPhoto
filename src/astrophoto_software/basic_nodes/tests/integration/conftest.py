"""Run registered nodes against an isolated NodeResults cache."""

from collections.abc import Mapping, Sequence

import numpy as np
import pytest
from astropy.io import fits

from astrophoto.core.config.cache import CacheSettings
from astrophoto.node_sdk import register
from astrophoto.services.nodes.cache import CacheNode, CanvasCache, CanvasSnapshot
from astrophoto.services.nodes.execution import Publication, execute_node
from astrophoto.services.nodes.results import NodeResult, ResultInfo
from astrophoto_software.basic_nodes.bundle import BasicNodesBundle


class NodeRunner:
    def __init__(self, root):
        self.entries = {entry.node.node_id: entry for entry in register(BasicNodesBundle)}
        self.node_ids = {node_id: str(index) for index, node_id in enumerate(self.entries, 2)}
        types = ("FixtureSource", *self.entries)
        self.cache = CanvasCache(root, CacheSettings(minimum_free_bytes=0, preview_compute_factor=2))
        self.cache.start(frozenset(types))
        nodes = [CacheNode(id="1", name="Inputs", type="FixtureSource")]
        nodes.extend(CacheNode(id=node, name=node_id, type=node_id) for node_id, node in self.node_ids.items())
        self.scope = self.cache.sync(CanvasSnapshot(canvas="Test", nodes=nodes)).canvas_id
        assert self.scope is not None
        self.results = self.cache.results

    def close(self):
        self.cache.close()

    def publish(
        self,
        files: Mapping[str, np.ndarray | Sequence[np.ndarray]],
        *,
        orders: Mapping[str, str] | None = None,
        exposures: Mapping[str, float] | None = None,
        ranges: Mapping[str, tuple[float, float]] | None = None,
    ) -> dict[str, NodeResult | tuple[NodeResult, ...]]:
        ports: list[tuple[str, np.ndarray, int]] = []
        for name, value in files.items():
            if isinstance(value, np.ndarray):
                ports.append((name, value, 1))
            else:
                frames = tuple(value)
                ports.extend((f"{name}.{index}", frame, len(frames)) for index, frame in enumerate(frames))
        total = sum(image.nbytes for _, image, _ in ports)
        with self.results.begin(self.scope, "1", "output", (), total, node_type="FixtureSource") as run:
            for port, image, count in ports:
                path = run.work.output(port, port + ".fits")
                header = fits.Header(
                    {
                        "ROWORDER": (orders or {}).get(port, "TOP-DOWN"),
                        "EXPTIME": (exposures or {}).get(port, 30.0),
                        "BUNIT": "adu",
                        "BAYERPAT": "RGGB",
                    }
                )
                array = np.asarray(image, dtype=np.float32)
                fits.writeto(path, array, header)
                run.metadata[path.stem] = ResultInfo(
                    original_size=(array.shape[-1], array.shape[-2]),
                    display_range=(ranges or {}).get(port),
                    frame_count=count,
                )
        refs: dict[str, NodeResult | tuple[NodeResult, ...]] = {}
        for name, value in files.items():
            if isinstance(value, np.ndarray):
                refs[name] = run.ref(name)
            else:
                refs[name] = tuple(run.ref(f"{name}.{index}") for index in range(len(value)))
        return refs

    def run(
        self,
        node_id: str,
        supplied: Mapping[str, object],
        *,
        preview: bool = False,
        frame: int | None = None,
    ) -> Publication:
        values = dict(supplied)
        if frame is not None:
            values["astrophoto_frame"] = frame
        return execute_node(
            self.entries[node_id],
            self.results,
            self.scope,
            self.node_ids[node_id],
            values,
            preview,
        )

    def refs(self, node_id: str, publication: Publication, port: str = "result") -> tuple[NodeResult, ...]:
        output = next(output for output in self.entries[node_id].outputs if output.id == port)
        value = publication.output(output)
        return value if isinstance(value, tuple) else (value,)

    def read(self, ref: NodeResult, *, formal: bool):
        with self.results.acquire(ref, formal=formal) as path:
            data, header = fits.getdata(path, header=True, memmap=False)
        return np.asarray(data), header


@pytest.fixture
def runner(tmp_path):
    instance = NodeRunner(tmp_path)
    try:
        yield instance
    finally:
        instance.close()
