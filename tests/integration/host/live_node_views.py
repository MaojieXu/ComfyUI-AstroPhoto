"""Opt-in SDK receipt and PNG round trip using an isolated, temporary dev canvas."""

import json
import time
from io import BytesIO
from pathlib import Path
from urllib.request import Request, urlopen

from PIL import Image


def test_live_node_views():
    root = Path(__file__).resolve().parents[3] / ".artifact/dev-home/.astrophoto"
    canvas = "SDK View Contract"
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
    types = ["AstroPhotoSdkSource", "AstroPhotoSdkMultiplyBatch", "AstroPhotoSdkCrop", "AstroPhotoSdkPoints"]
    nodes = [{"id": str(i), "type": name, "name": name} for i, name in enumerate(types, 1)]
    scope = call(api + "/cache/sync", {"canvas": canvas, "nodes": nodes})["canvas_id"]
    assert scope and folder.is_dir()

    def submit(node, inputs):
        hidden = {"astrophoto_preview": True, "astrophoto_canvas_id": scope}
        sink = "astrophoto_preview_target"
        prompt = {
            "1": {"class_type": types[0], "inputs": {**hidden, "level": 2}},
            node: {"class_type": types[int(node) - 1], "inputs": {**hidden, **inputs}},
            sink: {"class_type": "AstroPhotoPreviewTarget", "inputs": {"image": [node, 0], "canvas_id": scope}},
        }
        job = call("/prompt", {"prompt": prompt, "partial_execution_targets": [sink]})["prompt_id"]
        for _ in range(200):
            item = call("/history/" + job).get(job)
            if item:
                assert item["status"]["status_str"] == "success", item["status"]
                outputs = item["outputs"]
                result = outputs[node]["astrophoto_result"][0]
                assert result["generation"] == outputs[sink]["generation"][0]
                assert "png" not in outputs[sink]
                return outputs["1"]["astrophoto_result"][0], result
            time.sleep(0.1)
        raise AssertionError("Preview prompt did not finish")

    def ref(row, port):
        return {"canvas_id": scope, "node_id": row["node_id"], "generation": row["generation"], "port": port}

    try:
        source, batch = submit("2", {"image": ["1", 1], "factor": 2.0, "astrophoto_frame": 1})
        assert batch["ports"] == [{"id": "result", "count": 2, "sequence": True, "frame": 1}]
        for mode in ("normal", "strong", "none"):
            pair = {"source": ref(batch, "result.1"), "baseline": ref(source, "frames.1"), "mode": mode, "linked": True}
            with request(api + "/nodes/render", pair) as response:
                assert response.headers["X-AstroPhoto-Independent"] == "0"
                assert Image.open(BytesIO(response.read())).size == (16, 16)
        source, crop = submit("3", {"image": ["1", 0], "area": "[2,4,12,10]"})
        with request(api + "/nodes/render", {"source": ref(crop, "result"), "mode": "normal", "linked": True}) as response:
            assert response.headers["X-AstroPhoto-Placement"] == "2,4,12,10"
            assert Image.open(BytesIO(response.read())).size == (6, 5)
        source, points = submit("4", {"image": ["1", 0], "sample_points": "[[0,0]]"})
        assert points["parents"]["image"] == ["1", source["generation"], "image"]
    finally:
        call(api + "/cache/close", {"canvas": canvas})
        assert not folder.exists()
