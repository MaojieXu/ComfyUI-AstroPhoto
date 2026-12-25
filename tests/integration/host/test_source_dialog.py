"""Exercise Windows source dialog outcomes and lock release behavior."""

import sys
from types import ModuleType, SimpleNamespace

import pytest

from astrophoto.host import source_dialog as source_dialog_module


def build_dialog_root_state() -> dict[str, bool]:
    """Create tracking flags for one fake Tk dialog root.

    Returns:
        Mutable state recording withdrawal and destruction.
    """
    return {"is_withdrawn": False, "is_destroyed": False}


def build_fake_dialog_root(dialog_root_state: dict[str, bool]):
    """Build a fake Tk root that records lifecycle calls.

    Args:
        dialog_root_state: Mutable flags updated by fake root methods.

    Returns:
        Fake Tk root object accepted by the dialog implementation.
    """
    return SimpleNamespace(
        withdraw=lambda: dialog_root_state.update(is_withdrawn=True),
        attributes=lambda *_: None,
        destroy=lambda: dialog_root_state.update(is_destroyed=True),
    )


@pytest.mark.parametrize("dialog_source_kind", ["file", "folder"])
def test_source_dialog_skips_tk_outside_windows(monkeypatch, dialog_source_kind):
    dialog_root_state = build_dialog_root_state()

    def report_unexpected_tk_root_creation():
        """Fail if the non-Windows path attempts to open a Tk root."""
        raise AssertionError("Tk must not be opened outside Windows")

    fake_tkinter_module = ModuleType("tkinter")
    fake_tkinter_module.Tk = report_unexpected_tk_root_creation
    fake_tkinter_module.filedialog = SimpleNamespace()
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setitem(sys.modules, "tkinter", fake_tkinter_module)

    assert source_dialog_module.select_host_source_path(dialog_source_kind, "Select source") == {
        "status": "unavailable",
        "path": None,
    }
    assert not dialog_root_state["is_withdrawn"] and not dialog_root_state["is_destroyed"]
    is_dialog_lock_available = source_dialog_module._source_dialog_lock.acquire(blocking=False)
    if is_dialog_lock_available:
        source_dialog_module._source_dialog_lock.release()
    assert is_dialog_lock_available


def test_source_dialog_reports_busy_while_lock_is_held(monkeypatch):
    dialog_root_state = build_dialog_root_state()
    fake_tkinter_module = ModuleType("tkinter")

    def report_unexpected_tk_root_creation():
        """Fail if a busy dialog attempts to open another Tk root."""
        raise AssertionError("Busy dialog must not open Tk")

    fake_tkinter_module.Tk = report_unexpected_tk_root_creation
    fake_tkinter_module.filedialog = SimpleNamespace()
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setitem(sys.modules, "tkinter", fake_tkinter_module)
    is_dialog_lock_held = source_dialog_module._source_dialog_lock.acquire(blocking=False)
    assert is_dialog_lock_held
    try:
        assert source_dialog_module.select_host_source_path("file", "Select source") == {
            "status": "busy",
            "path": None,
        }
        assert not dialog_root_state["is_destroyed"]
    finally:
        source_dialog_module._source_dialog_lock.release()
    is_dialog_lock_available = source_dialog_module._source_dialog_lock.acquire(blocking=False)
    if is_dialog_lock_available:
        source_dialog_module._source_dialog_lock.release()
    assert is_dialog_lock_available


@pytest.mark.parametrize("dialog_source_kind", ["file", "folder"])
def test_source_dialog_cancelled_selection_releases_lock(monkeypatch, dialog_source_kind):
    dialog_root_state = build_dialog_root_state()
    fake_tkinter_module = ModuleType("tkinter")
    fake_tkinter_module.Tk = lambda: build_fake_dialog_root(dialog_root_state)
    fake_tkinter_module.filedialog = SimpleNamespace(
        askopenfilename=lambda **dialog_keyword_options: "",
        askdirectory=lambda **dialog_keyword_options: "",
    )
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setitem(sys.modules, "tkinter", fake_tkinter_module)

    assert source_dialog_module.select_host_source_path(dialog_source_kind, "Select source") == {
        "status": "cancelled",
        "path": None,
    }
    assert dialog_root_state["is_withdrawn"] and dialog_root_state["is_destroyed"]
    is_dialog_lock_available = source_dialog_module._source_dialog_lock.acquire(blocking=False)
    if is_dialog_lock_available:
        source_dialog_module._source_dialog_lock.release()
    assert is_dialog_lock_available


@pytest.mark.parametrize("dialog_source_kind", ["file", "folder"])
def test_source_dialog_selected_path_releases_lock(monkeypatch, dialog_source_kind):
    dialog_root_state = build_dialog_root_state()
    selected_source_path_value = f"C:/images/{dialog_source_kind}.fits"
    fake_tkinter_module = ModuleType("tkinter")
    fake_tkinter_module.Tk = lambda: build_fake_dialog_root(dialog_root_state)
    fake_tkinter_module.filedialog = SimpleNamespace(
        askopenfilename=lambda **dialog_keyword_options: selected_source_path_value,
        askdirectory=lambda **dialog_keyword_options: selected_source_path_value,
    )
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setitem(sys.modules, "tkinter", fake_tkinter_module)

    assert source_dialog_module.select_host_source_path(dialog_source_kind, "Select source") == {
        "status": "selected",
        "path": selected_source_path_value,
    }
    assert dialog_root_state["is_withdrawn"] and dialog_root_state["is_destroyed"]
    is_dialog_lock_available = source_dialog_module._source_dialog_lock.acquire(blocking=False)
    if is_dialog_lock_available:
        source_dialog_module._source_dialog_lock.release()
    assert is_dialog_lock_available


@pytest.mark.parametrize("failure_scenario_name", ["import", "runtime", "tcl"])
def test_source_dialog_tk_failure_releases_lock(monkeypatch, failure_scenario_name):
    fake_tcl_error_type = type("DialogTclError", (Exception,), {})
    if failure_scenario_name == "import":
        monkeypatch.setitem(sys.modules, "tkinter", None)
    else:
        fake_tkinter_module = ModuleType("tkinter")
        fake_tkinter_module.TclError = fake_tcl_error_type
        fake_tkinter_module.filedialog = SimpleNamespace(
            askopenfilename=lambda **dialog_keyword_options: "",
            askdirectory=lambda **dialog_keyword_options: "",
        )
        if failure_scenario_name == "runtime":
            fake_tkinter_module.Tk = lambda: (_ for _ in ()).throw(RuntimeError("display unavailable"))
        else:
            fake_tkinter_module.Tk = lambda: (_ for _ in ()).throw(fake_tcl_error_type("display unavailable"))
        monkeypatch.setitem(sys.modules, "tkinter", fake_tkinter_module)
    monkeypatch.setattr(sys, "platform", "win32")

    assert source_dialog_module.select_host_source_path("file", "Select source") == {
        "status": "unavailable",
        "path": None,
    }
    is_dialog_lock_available = source_dialog_module._source_dialog_lock.acquire(blocking=False)
    if is_dialog_lock_available:
        source_dialog_module._source_dialog_lock.release()
    assert is_dialog_lock_available
