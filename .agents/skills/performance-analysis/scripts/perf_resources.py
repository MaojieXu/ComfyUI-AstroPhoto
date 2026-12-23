"""Sample known processes outside the measured implementation."""

import json
import threading
import time

import psutil


class Sampler:
    def __init__(self, host_pid, driver_pid, interval=0.01):
        self.host = psutil.Process(host_pid)
        self.driver = psutil.Process(driver_pid)
        self.interval = interval
        self.stop = threading.Event()
        self.rows = []
        self.thread = threading.Thread(target=self._sample, daemon=True)

    def _sample(self):
        peers = {}
        refresh = 0
        while not self.stop.is_set():
            if time.monotonic() >= refresh:
                try:
                    for p in self.driver.children(recursive=True):
                        if p.pid not in peers:
                            args = p.cmdline()
                            peers[p.pid] = (p, next((a[7:] for a in args if a.startswith("--type=")), "browser"))
                except psutil.Error:
                    pass
                refresh = time.monotonic() + 0.25
            for p, role in [(self.host, "host"), *peers.values()]:
                try:
                    with p.oneshot():
                        cpu = p.cpu_times()
                        io = p.io_counters()
                        self.rows.append(
                            dict(
                                ns=time.time_ns(),
                                pid=p.pid,
                                role=role,
                                rss=p.memory_info().rss,
                                cpu_ms=(cpu.user + cpu.system) * 1000,
                                read=io.read_bytes,
                                write=io.write_bytes,
                            )
                        )
                except psutil.Error:
                    peers.pop(p.pid, None)
            self.stop.wait(self.interval)

    def finish(self, path):
        self.stop.set()
        self.thread.join()
        path.write_text("".join(json.dumps(x) + "\n" for x in self.rows), encoding="utf8")


def intervals(rows, begin, end):
    result = []
    for pid in sorted({r["pid"] for r in rows}):
        series = [r for r in rows if r["pid"] == pid]
        before = [r for r in series if r["ns"] <= begin]
        inside = [r for r in series if begin < r["ns"] <= end]
        if not before or not inside:
            continue
        first, last = before[-1], inside[-1]
        peak = max(r["rss"] for r in [first, *inside])
        result.append(
            dict(
                pid=pid,
                role=first["role"],
                samples=len(inside),
                start=first["rss"],
                peak=peak,
                growth=peak - first["rss"],
                end=last["rss"],
                net=last["rss"] - first["rss"],
                max_gap_ms=max((b["ns"] - a["ns"]) / 1e6 for a, b in zip([first, *inside], inside, strict=False)),
                tail_gap_ms=(end - last["ns"]) / 1e6,
                **{k: last[k] - first[k] for k in ("cpu_ms", "read", "write")},
            )
        )
    return result
