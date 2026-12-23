"""Standalone unittest coverage for python_trace's isolated fixtures."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest
from typing import Any


_SCRIPT_DIR = Path(__file__).resolve().parent
if str(_SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPT_DIR))

from python_trace import trace_project


FIXTURE_SOURCE = '''\
from contextlib import contextmanager


def leaf(value):
    return value + 1


def same_line(value):
    return leaf(leaf(value))


def callback(value):
    return value + "!"


def call_external(external, value):
    return external(callback, value)


def make_write():
    log = []

    @contextmanager
    def session_scope():
        log.append("begin")
        try:
            yield "session"
        except BaseException:
            log.append("rollback")
            raise

    @contextmanager
    def write():
        with session_scope() as session:
            yield session

    def use_write(fail):
        with write() as session:
            if fail:
                raise ValueError("SENSITIVE_EXCEPTION_TEXT")
            return session

    return use_write, log


class Pause:
    def __init__(self, value):
        self.value = value

    def __await__(self):
        yield self.value


async def coroutine(value):
    await Pause(value)
    return value
'''


def external_call_runner(callback: Any, value: str) -> str:
    return callback(value)


def load_module(path: Path, module_name: str) -> Any:
    spec = importlib.util.spec_from_file_location(module_name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Cannot load fixture {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class PythonTraceTests(unittest.TestCase):
    def setUp(self) -> None:
        self._temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self._temporary.cleanup)
        self.base = Path(self._temporary.name)
        self.root = self.base / "project"
        self.root.mkdir()
        self.fixture_path = self.root / "fixture.py"
        self.fixture_path.write_text(FIXTURE_SOURCE, encoding="utf-8")
        self.fixture = load_module(self.fixture_path, f"trace_fixture_{id(self)}")

    def test_same_line_nested_calls_remain_distinct_and_json_safe(self) -> None:
        with trace_project(self.root) as records:
            self.assertEqual(self.fixture.same_line(1), 3)

        self.assertEqual(records[0]["event"], "trace_start")
        self.assertEqual(records[-1]["event"], "trace_stop")
        self.assertEqual([r["seq"] for r in records], list(range(len(records))))
        self.assertTrue(all(isinstance(r["at_ns"], int) for r in records))
        self.assertEqual(json.loads(json.dumps(records)), records)

        target_line = self.fixture.same_line.__code__.co_firstlineno + 1
        calls = [
            record
            for record in records
            if record["event"] == "call"
            and record["function"] == "same_line"
            and record["line"] == target_line
        ]
        self.assertGreaterEqual(len(calls), 2)
        self.assertGreaterEqual(len({record["offset"] for record in calls}), 2)
        self.assertTrue(all(record["location"] == f"fixture.py:{target_line}" for record in calls))
        self.assertTrue(
            any(
                record["event"] == "line"
                and record["function"] == "same_line"
                and record["line"] == target_line
                for record in records
            )
        )
        self.assertEqual(
            sum(record["event"] == "enter" and record["function"] == "leaf" for record in records),
            2,
        )
        self.assertEqual(
            sum(record["event"] == "return" and record["function"] == "leaf" for record in records),
            2,
        )

    def test_third_party_boundary_and_project_callback_stay_filtered(self) -> None:
        outside_dir = self.base / "project_extra"
        outside_dir.mkdir()
        outside_path = outside_dir / "outside.py"
        outside_path.write_text("def outside_value():\n    return 7\n", encoding="utf-8")
        outside = load_module(outside_path, f"trace_outside_{id(self)}")
        secret = "ARGUMENT_SECRET_91827"

        with trace_project(self.root) as records:
            self.assertEqual(self.fixture.call_external(external_call_runner, secret), secret + "!")
            self.assertEqual(outside.outside_value(), 7)

        dumped = json.dumps(records)
        self.assertNotIn(secret, dumped)
        self.assertNotIn("test_python_trace.py", dumped)
        self.assertNotIn("outside.py", dumped)
        callback_events = [
            record["event"]
            for record in records
            if record.get("function") == "callback" and record["event"] in {"enter", "return"}
        ]
        self.assertEqual(callback_events, ["enter", "return"])
        self.assertTrue(
            any(
                record["event"] == "call"
                and record["function"] == "call_external"
                and record["relative_path"] == "fixture.py"
                for record in records
            )
        )

    def test_coroutine_yield_and_resume_share_frame_without_capturing_values(self) -> None:
        secret = "COROUTINE_SECRET_4451"
        coroutine = self.fixture.coroutine(secret)

        with trace_project(self.root) as records:
            self.assertEqual(coroutine.send(None), secret)
            with self.assertRaises(StopIteration) as stopped:
                coroutine.send(None)

        self.assertEqual(stopped.exception.value, secret)
        yields = [
            record
            for record in records
            if record["event"] == "yield" and record["function"] == "coroutine"
        ]
        resumes = [
            record
            for record in records
            if record["event"] == "resume" and record["function"] == "coroutine"
        ]
        self.assertTrue(yields)
        self.assertTrue(resumes)
        self.assertEqual(yields[0]["frame_id"], resumes[0]["frame_id"])
        self.assertEqual(yields[0]["frame_kind"], "coroutine")
        self.assertTrue(
            any(record["event"] == "return" and record["function"] == "coroutine" for record in records)
        )
        self.assertNotIn(secret, json.dumps(records))

    def test_contextmanager_exception_cleanup_and_monitoring_restoration(self) -> None:
        use_write, log = self.fixture.make_write()
        before = {tool_id: sys.monitoring.get_tool(tool_id) for tool_id in range(6)}
        records = []

        with self.assertRaises(ValueError):
            with trace_project(self.root) as active_records:
                records = active_records
                use_write(True)

        after = {tool_id: sys.monitoring.get_tool(tool_id) for tool_id in range(6)}
        self.assertEqual(after, before)
        self.assertEqual(log, ["begin", "rollback"])
        self.assertEqual(records[-1]["event"], "trace_stop")
        self.assertTrue(
            any(
                record["event"] == "unwind"
                and record.get("exception_type") == "ValueError"
                and record["function"].endswith(("write", "session_scope"))
                for record in records
            )
        )
        self.assertTrue(
            any(
                record["event"] == "throw"
                and record.get("exception_type") == "ValueError"
                and record["function"].endswith(("write", "session_scope"))
                for record in records
            )
        )
        self.assertNotIn("SENSITIVE_EXCEPTION_TEXT", json.dumps(records))

        count_after_exit = len(records)
        self.assertEqual(use_write(False), "session")
        self.assertEqual(len(records), count_after_exit)


if __name__ == "__main__":
    unittest.main()
