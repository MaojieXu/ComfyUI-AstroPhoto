import os
import subprocess
import sys
import time

import psutil
import pytest

from astrophoto_software.siril import process_tree
from astrophoto_software.siril.process_tree import run_process_tree


def test_process_tree_normal_and_start_failure(tmp_path):
    with (tmp_path / "log").open("w+b") as log:
        assert run_process_tree([sys.executable, "-c", "print('ok')"], cwd=tmp_path, env=os.environ.copy(),
                                log=log, checkpoint=lambda: None, timeout=10) == 0
        assert run_process_tree([sys.executable, "-c", "import sys;sys.exit(7)"], cwd=tmp_path,
                                env=os.environ.copy(), log=log, checkpoint=lambda: None, timeout=10) == 7
        # A target that cannot start is reported by the gated launcher rather than run outside its Job.
        if os.name == "nt":
            assert run_process_tree([str(tmp_path / "missing.exe")], cwd=tmp_path, env=os.environ.copy(),
                                    log=log, checkpoint=lambda: None, timeout=10) != 0
        else:
            with pytest.raises(OSError):
                run_process_tree([str(tmp_path / "missing.exe")], cwd=tmp_path, env=os.environ.copy(),
                                 log=log, checkpoint=lambda: None, timeout=10)


def test_process_tree_waits_for_normal_descendant(tmp_path):
    marker = tmp_path / "finished"
    script = tmp_path / "parent.py"
    script.write_text("import subprocess,sys\n"
                      "subprocess.Popen([sys.executable,'-c',"
                      "'import pathlib,sys,time;time.sleep(.5);pathlib.Path(sys.argv[1]).touch()',sys.argv[1]])\n",
                      encoding="utf-8")
    with (tmp_path / "log").open("w+b") as log:
        assert run_process_tree([sys.executable, str(script), str(marker)], cwd=tmp_path, env=os.environ.copy(),
                                log=log, checkpoint=lambda: None, timeout=10) == 0
    assert marker.exists()


@pytest.mark.skipif(os.name != "nt", reason="Windows Job assignment")
def test_process_tree_assignment_failure_never_starts_target(tmp_path, monkeypatch):
    marker = tmp_path / "started"

    def fail_assignment(_self, _process):
        raise OSError("job assignment failed")

    monkeypatch.setattr(process_tree._WindowsJob, "assign", fail_assignment)
    with (tmp_path / "log").open("w+b") as log:
        with pytest.raises(OSError, match="job assignment failed"):
            run_process_tree([sys.executable, "-c", "from pathlib import Path; import sys; Path(sys.argv[1]).touch()", str(marker)],
                             cwd=tmp_path, env=os.environ.copy(), log=log, checkpoint=lambda: None, timeout=10)
    assert not marker.exists()


@pytest.mark.skipif(os.name != "nt", reason="Windows Job lifetime")
def test_kill_on_close_reaps_child_tree_when_owner_exits(tmp_path):
    marker = tmp_path / "child.pid"
    leaf = "import time; time.sleep(60)"
    target = (
        "import subprocess, sys, time\n"
        "from pathlib import Path\n"
        f"p = subprocess.Popen([sys.executable, '-c', {leaf!r}])\n"
        "Path('child.pid').write_text(str(p.pid))\n"
        "time.sleep(60)\n"
    )
    script = tmp_path / "owner.py"
    src = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", ".."))
    script.write_text(
        "import os, sys\nfrom pathlib import Path\n"
        f"sys.path.insert(0, {src!r})\n"
        "from astrophoto_software.siril.process_tree import run_process_tree\n"
        "with Path('job.log').open('wb') as log:\n"
        f"    run_process_tree([sys.executable, '-c', {target!r}], cwd=Path.cwd(), env=os.environ.copy(),\n"
        "                     log=log, checkpoint=lambda: None, kill_on_close=True)\n",
        encoding="utf-8",
    )
    owner = subprocess.Popen([sys.executable, str(script)], cwd=tmp_path)
    children = []
    try:
        deadline = time.monotonic() + 15
        while not (marker.exists() and marker.read_text().strip()):
            assert owner.poll() is None and time.monotonic() < deadline
            time.sleep(.05)
        children = psutil.Process(owner.pid).children(recursive=True)
        assert int(marker.read_text()) in {child.pid for child in children}
        owner.kill()
        owner.wait(timeout=5)
        _, alive = psutil.wait_procs(children, timeout=5)
        assert not alive
    finally:
        if owner.poll() is None:
            children = psutil.Process(owner.pid).children(recursive=True)
            owner.kill()
            owner.wait(timeout=5)
        for child in children:
            try:
                child.kill()
            except psutil.NoSuchProcess:
                pass


@pytest.mark.parametrize("action", ["cancel", "timeout"])
def test_process_tree_termination_does_not_affect_unrelated_process(tmp_path, action):
    marker = tmp_path / "child.pid"
    script = tmp_path / "parent.py"
    script.write_text("import subprocess,sys,time\nfrom pathlib import Path\n"
                      "p=subprocess.Popen([sys.executable,'-c','import time;time.sleep(60)'])\n"
                      "Path(sys.argv[1]).write_text(str(p.pid))\ntime.sleep(60)\n", encoding="utf-8")
    sibling = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    started = time.monotonic()

    def checkpoint():
        if action == "cancel" and marker.exists() and marker.read_text().strip():
            raise RuntimeError("cancelled")
        if time.monotonic() - started > 15:
            raise AssertionError("test did not start")

    try:
        with (tmp_path / "log").open("w+b") as log:
            with pytest.raises(RuntimeError if action == "cancel" else TimeoutError):
                run_process_tree([sys.executable, str(script), str(marker)], cwd=tmp_path, env=os.environ.copy(),
                                 log=log, checkpoint=checkpoint, timeout=2 if action == "timeout" else 10)
        assert marker.exists()
        child_pid = int(marker.read_text())
        deadline = time.monotonic() + 5
        while psutil.pid_exists(child_pid) and time.monotonic() < deadline:
            time.sleep(0.05)
        assert not psutil.pid_exists(child_pid)
        assert sibling.poll() is None
    finally:
        sibling.kill()
        sibling.wait()
