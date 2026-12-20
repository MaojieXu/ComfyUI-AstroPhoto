from time import time_ns
from uuid import uuid4

from astrophoto.app import AstroPhotoRuntime
from astrophoto.database.library_models import LibraryRecord
from astrophoto.database.models import StorageOperation
from astrophoto.storage.history import DAY_NS, compact_tasks


def _operation(operation_id, phase, *, age_days, **receipt):
    now = time_ns()
    return StorageOperation(
        id=operation_id, kind="import", key=operation_id, phase=phase, created_ns=now - age_days * DAY_NS,
        request={"workspace_id": "w", "target_path": "C:/private/source", "files": ["a.fit"]},
        plan={"workspace_id": "w", "files": {"a.fit": {"path": "C:/private/a.fit"}}, "groups": [{"x": 1}]},
        receipt={"processed": 1, "total": 1, "finished_ns": now - age_days * DAY_NS, **receipt},
        error=None,
    )


def test_compaction_keeps_summary_and_protects_unfinished_or_retryable_tasks(tmp_path):
    runtime = AstroPhotoRuntime.initialize(tmp_path / "data", {})
    ids = {name: str(uuid4()) for name in ("old", "young", "paused", "committed", "retry")}
    try:
        with runtime.db.session(transaction="write") as session:
            session.add_all([
                _operation(ids["old"], "completed", age_days=31),
                _operation(ids["young"], "completed", age_days=2),
                _operation(ids["paused"], "paused", age_days=100),
                _operation(ids["committed"], "committed", age_days=100, cleanup_remaining=["a.fit"]),
                _operation(ids["retry"], "failed", age_days=100, retryable=2),
            ])
        counts = compact_tasks(runtime)
        assert counts["compacted"] == 1
        with runtime.db.session() as session:
            old = session.get(StorageOperation, ids["old"])
            assert old.plan == {"workspace_id": "w"}
            assert "files" not in old.receipt and "errors" not in old.receipt
            assert old.request == {"workspace_id": "w"}
            for name in ("young", "paused", "committed", "retry"):
                row = session.get(StorageOperation, ids[name])
                assert "files" in row.plan, name
    finally:
        runtime.close()


def test_direct_import_entry_details_are_removed_but_job_summary_remains(tmp_path):
    runtime = AstroPhotoRuntime.initialize(tmp_path / "data", {})
    job_id, entry_id = str(uuid4()), str(uuid4())
    now = time_ns()
    try:
        with runtime.db.session(transaction="write") as session:
            session.add(LibraryRecord(id=job_id, kind="direct_import", data={
                "phase": "completed", "total": 1, "copied": 1, "key": "k", "created_ns": now - 31 * DAY_NS,
                "finished_ns": now - 31 * DAY_NS, "lanes": {"w": "lane"},
            }))
            session.add(LibraryRecord(id=entry_id, kind="direct_import_entry", data={
                "job_id": job_id, "status": "copied", "name": "frame.fit",
            }))
        compact_tasks(runtime)
        with runtime.db.session() as session:
            job = session.get(LibraryRecord, job_id)
            assert job.data["phase"] == "completed" and job.data["copied"] == 1
            assert "lanes" not in job.data
            assert session.get(LibraryRecord, entry_id) is None
    finally:
        runtime.close()


def test_30_and_90_day_boundaries_use_finished_time(tmp_path):
    from time import time_ns
    from uuid import uuid4
    from astrophoto.database.models import StorageOperation
    from astrophoto.storage.history import DAY_NS, compact_tasks

    runtime = AstroPhotoRuntime.initialize(tmp_path / "data", {})
    now = time_ns()
    ids = {name: str(uuid4()) for name in ("edge30", "young30", "edge90", "young90")}
    try:
        with runtime.db.session(transaction="write") as session:
            for name, age, phase in (("edge30", 30, "completed"), ("young30", 30, "completed"),
                                     ("edge90", 90, "failed"), ("young90", 90, "failed")):
                finished = now - age * DAY_NS + (1 if name.startswith("young") else -1)
                session.add(StorageOperation(
                    id=ids[name], kind="import", key=ids[name], phase=phase, created_ns=now - 100 * DAY_NS,
                    request={"workspace_id": "w"}, plan={"workspace_id": "w", "files": {}},
                    receipt={"processed": 0, "total": 1, "finished_ns": finished}, error=None))
        compact_tasks(runtime, now=now)
        with runtime.db.session() as session:
            assert "files" not in session.get(StorageOperation, ids["edge30"]).plan
            assert "files" in session.get(StorageOperation, ids["young30"]).plan
            assert "files" not in session.get(StorageOperation, ids["edge90"]).plan
            assert "files" in session.get(StorageOperation, ids["young90"]).plan
    finally:
        runtime.close()


def test_missing_completion_time_is_never_used_to_compact(tmp_path):
    runtime = AstroPhotoRuntime.initialize(tmp_path / "data", {})
    operation_id, job_id = str(uuid4()), str(uuid4())
    try:
        with runtime.db.session(transaction="write") as session:
            session.add(StorageOperation(
                id=operation_id, kind="import", key=operation_id, phase="completed",
                created_ns=time_ns() - 100 * DAY_NS,
                request={"workspace_id": "w", "files": ["a.fit"]},
                plan={"workspace_id": "w", "files": {"a.fit": {}}},
                receipt={"processed": 1, "total": 1}, error=None))
            session.add(LibraryRecord(id=job_id, kind="direct_import", data={
                "phase": "completed", "total": 1, "copied": 1, "created_ns": time_ns() - 100 * DAY_NS,
                "lanes": {"w": "lane"},
            }))
        counts = compact_tasks(runtime)
        assert counts["protected"] >= 2
        with runtime.db.session() as session:
            assert "files" in session.get(StorageOperation, operation_id).plan
            assert "lanes" in session.get(LibraryRecord, job_id).data
    finally:
        runtime.close()


def test_uncertain_and_failed_entries_are_never_compacted(tmp_path):
    runtime = AstroPhotoRuntime.initialize(tmp_path / "data", {})
    now = time_ns()
    uncertain = str(uuid4())
    direct = str(uuid4())
    entry = str(uuid4())
    try:
        with runtime.db.session(transaction="write") as session:
            session.add(StorageOperation(
                id=uncertain, kind="import", key=uncertain, phase="completed",
                created_ns=now - 100 * DAY_NS,
                request={"workspace_id": "w"}, plan={"workspace_id": "w", "files": {"a.fit": {}}},
                receipt={"processed": 1, "total": 1, "finished_ns": now - 100 * DAY_NS,
                         "cleanup_pending": True}, error="EXPORT_COMMIT_UNCERTAIN"))
            session.add(LibraryRecord(id=direct, kind="direct_import", data={
                "phase": "completed", "total": 1, "copied": 1, "created_ns": now - 100 * DAY_NS,
                "finished_ns": now - 100 * DAY_NS, "lanes": {"w": "lane"},
            }))
            session.add(LibraryRecord(id=entry, kind="direct_import_entry", data={
                "job_id": direct, "status": "failed", "index": 0, "error": "SOURCE_CHANGED",
            }))
        counts = compact_tasks(runtime)
        assert counts["protected"] >= 2
        with runtime.db.session() as session:
            assert "files" in session.get(StorageOperation, uncertain).plan
            assert "lanes" in session.get(LibraryRecord, direct).data
            assert session.get(LibraryRecord, entry) is not None
    finally:
        runtime.close()


def test_dry_run_does_not_mutate_operation_details(tmp_path):
    runtime = AstroPhotoRuntime.initialize(tmp_path / "data", {})
    operation_id = str(uuid4())
    now = time_ns()
    try:
        with runtime.db.session(transaction="write") as session:
            session.add(StorageOperation(
                id=operation_id, kind="import", key=operation_id, phase="completed",
                created_ns=now - 100 * DAY_NS, request={"workspace_id": "w", "files": ["a.fit"]},
                plan={"workspace_id": "w", "files": {"a.fit": {}}},
                receipt={"processed": 1, "total": 1, "finished_ns": now - 100 * DAY_NS}, error=None))
        before = compact_tasks(runtime, now=now, dry_run=True)
        assert before["compacted"] == 1
        with runtime.db.session() as session:
            row = session.get(StorageOperation, operation_id)
            assert "files" in row.plan and "files" in row.request
        after = compact_tasks(runtime, now=now)
        assert after["compacted"] == 1
        with runtime.db.session() as session:
            assert "files" not in session.get(StorageOperation, operation_id).plan
    finally:
        runtime.close()
