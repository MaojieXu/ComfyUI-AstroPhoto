"""Opt-in native prompt regression on a temporary canvas. Never edit the active workflow."""

import json
import time
from pathlib import Path
from urllib.request import Request, urlopen

import numpy as np
from astropy.io import fits


def test_native_core_node_ports_and_trial(tmp_path):
    """Verify native resource ports and a trial run against the isolated host."""
    root = Path(__file__).resolve().parents[5] / ".artifact/dev-home/.astrophoto"
    base = "http://127.0.0.1:8188"
    prefix = "/astrophoto/v1"
    headers = {"Sec-Fetch-Site": "same-origin", "X-AstroPhoto-Local": "1", "Content-Type": "application/json"}

    def request(path, body=None):
        """Prepare a request for the selected host endpoint."""
        payload = json.dumps(body).encode() if body is not None else None
        return urlopen(Request(base + path, data=payload, headers=headers), timeout=15)

    def call(path, body=None):
        """Call the isolated host for this resource-node probe."""
        with request(path, body) as response:
            return json.loads(response.read() or "null")

    status = call(prefix + "/status")
    expected = json.loads((root / "database/identity.json").read_text(encoding="utf-8"))["instance_id"]
    assert expected == status["storage"]["instance_id"]
    headers.update({"X-AstroPhoto-Runtime-ID": status["runtime_id"], "X-AstroPhoto-Instance-ID": expected})
    types = [
        "AstroPhotoFileSource",
        "AstroPhotoFolderSource",
        "AstroPhotoAggregate",
        "AstroPhotoExtractFile",
        "AstroPhotoExtractFiles",
        "AstroPhotoCollectResult",
        "AstroPhotoCollectFolder",
    ]
    info = {name: call("/object_info/" + name)[name] for name in types}
    assert [info[name]["output"] for name in types] == [
        ["IMAGE_PATH"],
        ["FOLDER_PATH"],
        ["FOLDER_PATH"],
        ["IMAGE_PATH"],
        ["FOLDER_PATH"],
        [],
        [],
    ]
    source = tmp_path / "sequence"
    source.mkdir()
    fits.writeto(source / "A.fit", np.full((8, 8), 2, dtype=np.int16))
    fits.writeto(tmp_path / "A.fit", np.full((8, 8), 1, dtype=np.int16))
    canvas = "Core Native Contract"
    cachedir = root / "cache" / canvas
    assert canvas not in call(prefix + "/cache")["canvases"] and not cachedir.exists()
    scope = call(
        prefix + "/cache/sync",
        {
            "canvas": canvas,
            "nodes": [{"id": str(i), "type": node, "name": node} for i, node in enumerate(types, 1)],
        },
    )["canvas_id"]
    sink = "astrophoto_preview_target"

    def prompt(trial):
        """Submit a resource workflow to the isolated host."""
        hidden = {"astrophoto_canvas_id": scope, "astrophoto_preview": trial}
        graph = {
            "1": {"class_type": types[0], "inputs": {**hidden, "source": str(tmp_path / "A.fit")}},
            "2": {"class_type": types[1], "inputs": {**hidden, "source": str(source)}},
            "3": {"class_type": types[2], "inputs": {**hidden, "files.file0": ["1", 0], "folders.folder0": ["2", 0]}},
            "5": {"class_type": types[4], "inputs": {**hidden, "folder_path": ["3", 0], "selection": '["A_2.fit"]'}},
        }
        if trial:
            graph[sink] = {"class_type": "AstroPhotoPreviewTarget", "inputs": {"image": ["5", 0], "canvas_id": scope}}
        job = call("/prompt", {"prompt": graph, "partial_execution_targets": [sink if trial else "5"]})["prompt_id"]
        for _ in range(180):
            item = call("/history/" + job).get(job)
            if item:
                assert item["status"]["status_str"] == "success", item["status"]
                return item["outputs"]
            time.sleep(0.1)
        raise AssertionError("The native Core prompt did not finish")

    try:
        outputs = prompt(True)
        result = outputs["5"]["astrophoto_result"][0]
        assert result["generation"] == outputs[sink]["generation"][0] and result["kind"] == "preview"
        assert not list(cachedir.rglob("*.fit"))
        ref = {"canvas_id": scope, "node_id": "5", "generation": result["generation"], "port": "folder_path.0"}
        assert call(prefix + "/nodes/members", ref)["names"] == ["A_2.fit"]
        with request(prefix + "/nodes/render", {"source": ref, "mode": "none", "linked": True}) as response:
            assert response.headers.get_content_type() == "application/octet-stream"
            assert response.headers["X-AstroPhoto-Width"] == response.headers["X-AstroPhoto-Height"] == "8"
            assert response.headers["X-AstroPhoto-Channels"] == "1" and len(response.read()) == 64
        outputs = prompt(False)
        assert outputs["5"]["astrophoto_result"][0]["kind"] == "output"
        result_dirs = list((cachedir / "AstroPhotoExtractFiles #5" / "output").glob("*/A_2.fit"))
        assert len(result_dirs) == 1 and fits.getdata(result_dirs[0])[0, 0] == 2
    finally:
        call(prefix + "/cache/close", {"canvas": canvas})
        assert not cachedir.exists()
