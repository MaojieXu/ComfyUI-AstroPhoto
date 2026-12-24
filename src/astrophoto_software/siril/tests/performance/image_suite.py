"""Launch an isolated instance per measurement group."""

import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import psutil

here = Path(__file__).resolve().parent
root = here.parents[4]
host = root.parents[1]


def run(work, scenario=None, detail=False):
    """Launch one isolated measurement in an unused performance directory."""
    if work.exists() or work.parent != root / ".artifact/performance":
        raise ValueError("Expected new run directory")
    env = os.environ.copy()
    env.pop("PYTHONPATH", None)
    ports_expected = {18193, 18769} if scenario else {18189, 18766}
    mode = ["--atoms" if detail else "--control"] if scenario else []
    p = subprocess.Popen([host / ".venv/Scripts/python.exe", here / "image_host.py", work, *mode], env=env, cwd=root)
    proc = psutil.Process(p.pid)
    children = set()
    try:
        for _ in range(160):
            if p.poll() is not None:
                raise RuntimeError("Host startup failed")
            try:
                with urllib.request.urlopen(
                    f"http://127.0.0.1:{min(ports_expected)}/object_info/AstroPhotoImageSource", timeout=0.5
                ) as response:
                    if "AstroPhotoImageSource" in json.load(response):
                        break
            except OSError:
                pass
            time.sleep(0.25)
        else:
            raise TimeoutError("Host not ready")
        pid = json.loads((work / "events.jsonl").open().readline())[2]
        assert pid in [q.pid for q in [proc, *proc.children(recursive=True)]]
        for _ in range(80):
            ports = {c.laddr.port for c in psutil.Process(pid).net_connections() if c.status == "LISTEN"}
            if ports >= ports_expected:
                break
            time.sleep(0.25)
        else:
            raise RuntimeError(f"Missing listeners {ports}")
        with (work / "resources.jsonl").open("w") as log:
            log.write(json.dumps([time.time_ns(), "ready", pid]) + "\n")
            flow = [here / "image_atoms.mjs", work, scenario] if scenario else [here / "image_flow.mjs", work]
            browser = subprocess.Popen(["node", *flow], env=env, cwd=root)
            ui = psutil.Process(browser.pid)
            while browser.poll() is None:
                for group, owner in (("host", proc), ("browser", ui)):
                    try:
                        processes = [owner, *owner.children(recursive=True)]
                    except psutil.NoSuchProcess:
                        continue
                    for q in processes:
                        try:
                            with q.oneshot():
                                if group == "host":
                                    children.add(q)
                                cpu = q.cpu_times()
                                mem = q.memory_info()
                                io = q.io_counters()
                                log.write(
                                    json.dumps(
                                        [
                                            time.time_ns(),
                                            group,
                                            q.pid,
                                            q.name(),
                                            cpu.user + cpu.system,
                                            mem.private,
                                            mem.rss,
                                            io.read_count,
                                            io.write_count,
                                            io.read_bytes,
                                            io.write_bytes,
                                        ]
                                    )
                                    + "\n"
                                )
                        except (psutil.NoSuchProcess, psutil.AccessDenied):
                            continue
                time.sleep(0.15)
            assert browser.returncode == 0
    finally:
        if p.poll() is None and (work / "events.jsonl").exists():
            (work / "stop").touch(exist_ok=False)
        p.wait(timeout=25)
        assert not [q for q in children if q.is_running()]
        if work.exists():
            (work / "closed.json").write_text(json.dumps([time.time_ns(), p.returncode]))


if __name__ == "__main__":
    args = sys.argv[1:]
    scenario = args.pop(0) if args and args[0] in ("--ui", "--agent") else None
    detail = bool(scenario and args and args[0] == "--atoms")
    if detail:
        args.pop(0)
    for name in args:
        if not name.isalnum():
            raise ValueError("Expected simple run name")
        run(root / ".artifact/performance" / ("image-" + name), scenario, detail)
