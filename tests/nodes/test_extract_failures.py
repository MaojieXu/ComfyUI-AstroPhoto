import json
from threading import Event, Lock
from types import SimpleNamespace

import pytest

from astrophoto.core.errors import StorageError
from astrophoto.storage.node_results import NodeResultStore
from astrophoto.workflow.execution import inputs
from astrophoto.workflow.execution.extract_failures import extract_failure_for_host, extract_stage


@pytest.fixture
def storage(tmp_path):
    return SimpleNamespace(closing=Event(), formal_processing=Lock(), node_results=NodeResultStore(tmp_path))


@pytest.mark.parametrize(("selection", "reason"), [
    ("{", "selection_invalid"),
    ("{}", "selection_invalid"),
    ("[]", "selection_empty"),
    ('["../bad"]', "selection_invalid_name"),
    ('["a", "a"]', "selection_duplicate"),
    ('["missing.fit"]', "selected_files_missing"),
])
def test_selection_failure(storage, tmp_path, selection, reason):
    folder = tmp_path / "source"
    folder.mkdir()
    with pytest.raises(StorageError) as caught:
        inputs.extract_files(storage, str(folder), selection, "00000000-0000-4000-8000-000000000001",
                             lambda: None, lambda *_: None)
    assert caught.value.diagnostic.reason_code == reason
    assert reason in str(extract_failure_for_host(caught.value))
    if reason == "selected_files_missing":
        assert caught.value.diagnostic.observed["missing_count"] == 1


def test_input_folder_failures(storage, tmp_path):
    file = tmp_path / "file"
    file.write_text("data")
    for path, reason in [(tmp_path / "missing", "source_folder_missing"), (file, "source_path_not_folder")]:
        with pytest.raises(StorageError) as caught:
            inputs.extract_files(storage, str(path), '["a"]', "scope", lambda: None, lambda *_: None)
        assert caught.value.diagnostic.reason_code == reason


@pytest.mark.parametrize(("stage", "error", "reason"), [
    ("resolve_scope", StorageError("INVALID_REQUEST"), "result_scope_invalid"),
    ("open_storage", StorageError("STORAGE_UNAVAILABLE"), "storage_not_open"),
    ("copy", StorageError("SOURCE_NOT_FOUND"), "copy_entry_missing"),
    ("copy", StorageError("SOURCE_CHANGED"), "source_changed"),
    ("copy", StorageError("INSUFFICIENT_DISK_SPACE"), "insufficient_disk_space"),
    ("copy", StorageError("COPY_VERIFY_FAILED"), "copy_verification_failed"),
    ("prepare_outputs", PermissionError(), "result_path_unwritable"),
    ("publish_outputs", FileNotFoundError(), "publish_outputs"),
    ("finalize_outputs", OSError(), "temporary_cleanup_failed"),
    ("read_outputs", OSError(), "result_path_unavailable"),
    ("copy", RuntimeError(), "backend_exception"),
])
def test_stage_evidence(stage, error, reason):
    with pytest.raises(StorageError) as caught:
        with extract_stage(stage):
            raise error
    assert caught.value.diagnostic.stage == stage
    assert caught.value.diagnostic.reason_code == reason


def test_single_and_multiple_files(storage, tmp_path):
    folder = tmp_path / "source"
    folder.mkdir()
    for name in ("one.fit", "two.fit"):
        (folder / name).write_bytes(name.encode())
    scope = "00000000-0000-4000-8000-000000000001"
    directory, single = inputs.extract_files(storage, str(folder), json.dumps(["one.fit"]), scope,
                                              lambda: None, lambda *_: None)
    assert single.read_bytes() == b"one.fit"
    directory, single = inputs.extract_files(storage, str(folder), json.dumps(["one.fit", "two.fit"]), scope,
                                              lambda: None, lambda *_: None)
    assert single is None
    assert sorted(path.name for path in directory.iterdir()) == ["one.fit", "two.fit"]
