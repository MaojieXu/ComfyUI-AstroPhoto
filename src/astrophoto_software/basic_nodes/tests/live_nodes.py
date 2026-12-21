"""Opt-in check against the local development host with Basic Nodes enabled."""

import json
import time
from io import BytesIO
from pathlib import Path
from urllib.request import Request, urlopen

import numpy as np
import pytest
from astropy.io import fits
from PIL import Image


@pytest.mark.parametrize("batch", [False, True], ids=["file", "folder"])
def test_live_nodes(tmp_path, batch):
    root = Path(__file__).resolve().parents[4] / ".artifact/dev-home/.astrophoto"
    canvas = f"Basic Nodes {tmp_path.name}"
    folder = root / "cache" / canvas
    api = "/astrophoto/v1"
    headers = {"Sec-Fetch-Site": "same-origin", "X-AstroPhoto-Local": "1", "Content-Type": "application/json"}

    def request(path, body=None):
        data = json.dumps(body).encode() if body is not None else None
        return urlopen(Request("http://127.0.0.1:8188" + path, data=data, headers=headers), timeout=15)

    def call(path, body=None):
        with request(path, body) as response:
            return json.loads(response.read() or "null")

    status = call(api + "/status")
    ident = json.loads((root / "config/identity.json").read_text(encoding="utf-8"))
    assert status["storage"]["instance_id"] == ident["instance_id"]
    headers.update({"X-AstroPhoto-Runtime-ID": status["runtime_id"], "X-AstroPhoto-Instance-ID": ident["instance_id"]})
    assert canvas not in call(api + "/cache")["canvases"] and not folder.exists()
    suffix = "Batch" if batch else ""
    types = [
        "AstroPhotoFolderSource" if batch else "AstroPhotoFileSource",
        "AstroPhotoMultiplyPixels" + suffix,
        "AstroPhotoAsinhStretch" + suffix,
    ]
    for index in range(2):
        data = np.arange(1024, dtype=np.float32).reshape(32, 32) / 4096 + index / 8
        fits.writeto(tmp_path / f"{index}.fits", data)
    source = tmp_path if batch else tmp_path / "0.fits"
    nodes = [{"id": str(i), "type": name, "name": name} for i, name in enumerate(types, 1)]

    def sync(name, entries):
        return call(api + "/cache/sync", {"canvas": name, "nodes": entries})["canvas_id"]

    def submit(scope, factor, trial):
        hidden = {"astrophoto_preview": trial, "astrophoto_canvas_id": scope}
        frame = {"astrophoto_frame": 1} if batch and trial else {}
        sink = "astrophoto_preview_target"
        prompt = {
            "1": {"class_type": types[0], "inputs": {**hidden, "source": str(source)}},
            "2": {"class_type": types[1], "inputs": {**hidden, **frame, "image": ["1", 0], "factor": factor}},
            "3": {
                "class_type": types[2],
                "inputs": {
                    **hidden,
                    **frame,
                    "image": ["2", 0],
                    "strength": 10.0,
                    "black_point": 0.0,
                    "midtone": 0.5,
                },
            },
            sink: {"class_type": "AstroPhotoPreviewTarget", "inputs": {"image": ["3", 0], "canvas_id": scope}},
        }
        job = call("/prompt", {"prompt": prompt, "partial_execution_targets": [sink]})["prompt_id"]
        for _ in range(200):
            item = call("/history/" + job).get(job)
            if item:
                assert item["status"]["status_str"] == "success", item["status"]
                outputs = item["outputs"]
                result = outputs["3"]["astrophoto_result"][0]
                assert result["generation"] == outputs[sink]["generation"][0]
                assert "png" not in outputs[sink]
                return outputs["2"]["astrophoto_result"][0], result
            time.sleep(0.1)
        raise AssertionError("Prompt did not finish")

    def ref(row):
        return {"canvas_id": scope, "node_id": row["node_id"], "generation": row["generation"], "port": "result.1" if batch else "result"}

    other = canvas + " B"
    assert other not in call(api + "/cache")["canvases"] and not (root / "cache" / other).exists()
    scope = sync(canvas, nodes)
    try:
        assert scope and folder.is_dir()
        parent, result = submit(scope, 2.0, True)
        assert result["parents"]["image"] == ["2", parent["generation"], "result"]
        if batch:
            assert result["ports"] == [{"id": "result", "count": 2, "sequence": True, "frame": 1}]
        for mode in ("normal", "strong", "none"):
            pair = {"source": ref(result), "baseline": ref(parent), "mode": mode, "linked": True}
            with request(api + "/nodes/render", pair) as response:
                assert response.headers["X-AstroPhoto-Independent"] == "0"
                png = Image.open(BytesIO(response.read()))
                assert png.format == "PNG" and png.size == (16, 16)
                assert np.ptp(np.asarray(png)) > 0
        formal, _ = submit(scope, 2.0, False)
        assert formal["kind"] == "output"
        assert submit(scope, 2.0, False)[0]["generation"] == formal["generation"]
        assert submit(scope, 2.0, True)[0]["generation"] == formal["generation"]
        node = folder / f"{types[1]} #2"
        filename = "result.1.fits" if batch else "result.fits"
        original = next(node.glob(f"output/*/{filename}"))
        np.testing.assert_allclose(fits.getdata(original), fits.getdata(tmp_path / f"{int(batch)}.fits") * 2)
        assert submit(scope, 3.0, True)[0]["kind"] == "preview"
        assert original.exists()
        second = sync(other, nodes)
        try:
            assert second != scope
            submit(second, 2.0, False)
            copy = next((root / "cache" / other / node.name).glob(f"output/*/{filename}"))
            np.testing.assert_array_equal(fits.getdata(copy), fits.getdata(original))
        finally:
            call(api + "/cache/close", {"canvas": other})
        changed, _ = submit(scope, 3.0, False)
        assert not original.exists()
        current = next(node.glob(f"output/*/{filename}"))
        current.unlink()
        assert submit(scope, 3.0, False)[0]["generation"] != changed["generation"]
        assert next(node.glob(f"output/*/{filename}")) != current
        assert sync(canvas, nodes[:1]) == scope and not node.exists()
        assert sync(canvas, []) is None and not folder.exists()
        assert sync(canvas, nodes) != scope
    finally:
        call(api + "/cache/close", {"canvas": canvas})
        assert not folder.exists()
