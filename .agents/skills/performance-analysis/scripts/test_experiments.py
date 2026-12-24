"""Exercise the controller without starting a host or browser."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from perf_tree import check_plan, cli, read, save, select


class Fixture:
    name = "demo"
    identity = 1
    runs = 0
    fail = False

    def contract(self):
        return {"identity": self.identity}

    def preflight(self, expanded):
        assert set(expanded) <= {"batch"}

    def run(self, folder, expanded):
        self.runs += 1
        self.recover(folder, expanded)
        if self.fail:
            raise RuntimeError("Interrupted")

    def recover(self, folder, expanded):
        save(folder / "validation.json", dict(visible=True, precision=True, database=True, source_unchanged=True))
        save(folder / "epoch.json", dict(begin=0, end=2000000, wall_ms=2, conditions={"browser": "one"}))
        row = dict(id="batch", type="IO", status="expandable", location="src/a.py", start=0, end=2000000)
        events = [row]
        if expanded:
            events.append(dict(row, id="batch.save", status="external"))
        samples = [dict(pid=1, role="host", ns=t, rss=t, cpu_ms=t, read=t, write=t) for t in (0, 1000000)]
        for name, rows in (("resources", samples), ("events", events)):
            (folder / (name + ".jsonl")).write_text("".join(json.dumps(r) + "\n" for r in rows))


@pytest.fixture
def experiment(tmp_path, monkeypatch):
    scenario = Fixture()

    def invoke(cmd, name="base", *args):
        """Run the fixture and locate its expected on-disk result."""
        monkeypatch.setattr(sys, "argv", ["test", cmd, "--experiment", name, *args])
        cli(tmp_path, scenario)
        return tmp_path / ".artifact/performance" / name

    invoke("init", "base", "--expansions", "0")
    return scenario, invoke


def test_inherit_and_pair(experiment):
    s, invoke = experiment
    base = invoke("run")
    assert not read(base / "state.json")["decision_ready"]
    frozen = (base / "state.json").read_bytes()
    ext = invoke("extend", "deep", "--from", "base", "--expansions", "3")
    assert read(ext / "state.json")["targets"] == ["batch"]
    assert s.runs == 1
    invoke("run", "deep")
    state = read(ext / "state.json")
    assert state["completed_expansions"] == 1 and state["decision_ready"]
    assert state["inherited"] == 1 and state["budget"] == 3
    args = ("--baseline", "deep", "--epoch", "1")
    pair = invoke("compare-run", "pair", *args, "--runs", "1")
    invoke("compare", "pair", *args)
    assert read(pair / "epoch-000/comparison.json")["metrics"]["host.growth"]["delta"] == 0
    assert read(pair / "state.json")["completed_expansions"] == 0
    assert (base / "state.json").read_bytes() == frozen
    assert s.runs == 3
    with pytest.raises(ValueError, match="probe plans"):
        invoke("compare", "pair", "--baseline", "base")
    meta = pair / "epoch-000/epoch.json"
    save(meta, dict(read(meta), conditions={"browser": "two"}))
    with pytest.raises(ValueError, match="conditions"):
        invoke("compare", "pair", *args)
    assert s.runs == 3


def test_offline_recovery(experiment):
    s, invoke = experiment
    s.fail = True
    with pytest.raises(RuntimeError):
        invoke("run")
    with pytest.raises(ValueError, match="resume"):
        invoke("run")
    invoke("resume")
    state = read(invoke("recalculate") / "state.json")
    assert state["valid"] == state["attempts"] == state["recoveries"] == state["recalculations"] == s.runs == 1
    assert "pending" not in state


def test_reject_before_run(experiment):
    s, invoke = experiment
    base = invoke("run")
    with pytest.raises(ValueError, match="valid baseline"):
        invoke("extend", "bad", "--from", "base", "--epoch", "2")
    s.identity = 2
    with pytest.raises(ValueError, match="Input changed"):
        invoke("compare-run", "bad", "--baseline", "base")
    save(base / "epoch-000/validation.json", {"visible": True})
    with pytest.raises(ValueError, match="validation"):
        invoke("extend", "bad", "--from", "base")
    assert s.runs == 1
    with pytest.raises(ValueError, match="parent"):
        check_plan(["missing.child"])
    assert not select([dict(id="wait", status="mixed")], "latency", 0.3)["exhausted"]
