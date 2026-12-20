"""Explicit opt-in: run this file with pytest against the local development host."""

import json
import time
from pathlib import Path
from urllib.request import Request, urlopen


def test_live_cache():
    headers = {"Sec-Fetch-Site": "same-origin", "X-AstroPhoto-Local": "1", "Content-Type": "application/json"}
    api = "/astrophoto/v1"
    root = Path(__file__).resolve().parents[3] / ".artifact/dev-home/.astrophoto/cache"

    def call(path, body=None):
        data = json.dumps(body).encode() if body is not None else None
        request = Request("http://127.0.0.1:8188" + path, data=data, headers=headers)
        with urlopen(request, timeout=10) as response:
            return json.loads(response.read() or "null")

    status = call(api + "/status")
    headers.update({"X-AstroPhoto-Runtime-ID": status["runtime_id"], "X-AstroPhoto-Instance-ID": status["storage"]["instance_id"]})
    assert "AstroPhotoCacheRead" in call("/object_info/AstroPhotoCacheRead")
    nodes = [
        {"id": "1", "name": "Producer", "type": "AstroPhotoCacheTest"},
        {"id": "2", "name": "Reader", "type": "AstroPhotoCacheRead"},
    ]
    first, other = "Cache acceptance A", "Cache acceptance B"
    inventory = call(api + "/cache")["canvases"]
    assert all(name not in inventory and not (root / name).exists() for name in (first, other))
    opened = set()

    def sync(name, entries):
        result = call(api + "/cache/sync", {"canvas": name, "nodes": entries})
        opened.add(name)
        return result["canvas_id"]

    def prompt(scope, value, mode="output"):
        graph = {
            "1": {"class_type": nodes[0]["type"], "inputs": {"astrophoto_canvas_id": scope, "value": value, "mode": mode}},
            "2": {"class_type": nodes[1]["type"], "inputs": {"astrophoto_canvas_id": scope, "image": ["1", 1]}},
        }
        job = call("/prompt", {"prompt": graph})["prompt_id"]
        for _ in range(200):
            record = call("/history/" + job).get(job)
            if record:
                break
            time.sleep(0.1)
        assert record, job
        messages = record["status"]["messages"]
        cached = next((data["nodes"] for event, data in messages if event == "execution_cached"), [])
        print(scope, value, mode, "cached", cached, record["outputs"])
        if mode == "fail":
            assert any(event == "execution_error" and "Requested test failure" in data["exception_message"] for event, data in messages)
        else:
            assert record["status"]["status_str"] == "success", messages
        return cached, record["outputs"]

    try:
        a = sync(first, nodes)
        b = sync(other, nodes)
        assert a != b
        folder = root / first / "Producer #1"
        assert not list(folder.iterdir())
        cached, outputs = prompt(a, "M31")
        assert not cached and "32x32 = 3" in outputs["2"]["text"][0]
        original = next(folder.glob("output/*/image.fits"))
        assert original.with_name("value.txt").read_text() == "M31"
        assert set(prompt(a, "M31")[0]) == {"1", "2"}
        assert not prompt(b, "M31")[0]
        assert next((root / other).rglob("image.fits")).read_bytes() == original.read_bytes()
        prompt(a, "M31", "preview")
        assert not (folder / "preview").exists()
        assert "16x16 = 4" in prompt(a, "M101", "preview")[1]["2"]["text"][0]
        assert original.exists()
        prompt(a, "M101", "fail")
        assert original.exists() and not (folder / "temp").exists()
        assert "32x32 = 4" in prompt(a, "M101")[1]["2"]["text"][0]
        assert not original.exists()
        current = next(folder.glob("output/*/image.fits"))
        current.unlink()
        assert "1" not in prompt(a, "M101")[0]
        assert next(folder.glob("output/*/image.fits")) != current
        assert sync(first, nodes[1:]) == a and not folder.exists()
        assert sync(first, []) is None and not (root / first).exists()
        assert sync(first, nodes) != a
    finally:
        for name in opened:
            call(api + "/cache/close", {"canvas": name})
            assert not (root / name).exists()
