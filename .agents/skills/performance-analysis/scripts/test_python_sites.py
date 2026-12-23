from __future__ import annotations

import unittest

from python_sites import collect_records


class PythonSitesTest(unittest.TestCase):
    def assert_records_shape(
        self, records: list[dict[str, object]], display_path: str
    ) -> None:
        self.assertTrue(records)
        required = {"location", "column", "scope", "op", "name"}
        names: set[str] = set()
        for record in records:
            self.assertTrue(required.issubset(record))
            location = record["location"]
            self.assertIsInstance(location, str)
            file_name, line_text = location.rsplit(":", 1)
            self.assertEqual(file_name, display_path)
            self.assertGreaterEqual(int(line_text), 1)
            self.assertIsInstance(record["column"], int)
            self.assertGreaterEqual(record["column"], 1)
            self.assertTrue(record["scope"])
            self.assertTrue(record["op"])
            self.assertNotIn(record["name"], names)
            names.add(record["name"])
            self.assertNotIn("duration", record)

    def test_session_with_enter_exit_and_nested_calls(self) -> None:
        display_path = "src/storage/session.py"
        source = '''\
from contextlib import contextmanager


def read_session(client, raw):
    with client.session(raw) as session:
        return session.fetch(normalize(raw))
'''
        records = collect_records(display_path, source)
        self.assert_records_shape(records, display_path)

        enters = [record for record in records if record["op"] == "with_enter"]
        exits = [record for record in records if record["op"] == "with_exit"]
        self.assertEqual(len(enters), 1)
        self.assertEqual(len(exits), 1)
        self.assertEqual(enters[0]["location"], f"{display_path}:5")
        self.assertEqual(exits[0]["location"], f"{display_path}:6")
        self.assertEqual(enters[0]["scope"], "read_session")
        self.assertEqual(exits[0]["scope"], "read_session")
        self.assertEqual(
            enters[0]["dispatch"], "context_protocol_unresolved"
        )
        self.assertEqual(exits[0]["dispatch"], "context_protocol_unresolved")

        calls = [record for record in records if record["op"] == "call"]
        targets = [record["target"] for record in calls]
        self.assertCountEqual(
            targets, ["client.session", "session.fetch", "normalize"]
        )
        fetch = next(record for record in calls if record["target"] == "session.fetch")
        nested = next(record for record in calls if record["target"] == "normalize")
        self.assertEqual(fetch["location"], nested["location"])
        self.assertLess(fetch["column"], nested["column"])
        self.assertEqual(fetch["scope"], "read_session")

        assignments = [
            record["target"] for record in records if record["op"] == "assign"
        ]
        self.assertIn("session", assignments)
        self.assertTrue(any(record["op"] == "return" for record in records))

    def test_same_line_actions_and_control_flow_operations(self) -> None:
        display_path = "src/jobs/collect.py"
        source = '''\
async def collect(store, items, key):
    first = await store.read(key); second = await transform(first)
    value = combine(first, second[0]) + 1
    if value >= 2 and key not in items:
        for item in items:
            value += item
    while value > 10:
        value -= 1
    return value
'''
        records = collect_records(display_path, source)
        self.assert_records_shape(records, display_path)

        same_line_assignments = [
            record["target"]
            for record in records
            if record["op"] == "assign"
            and record["location"] == f"{display_path}:2"
        ]
        self.assertEqual(same_line_assignments, ["first", "second"])
        self.assertEqual(
            len([record for record in records if record["op"] == "await"]), 2
        )

        call_targets = {
            record["target"] for record in records if record["op"] == "call"
        }
        self.assertTrue({"store.read", "transform", "combine"}.issubset(call_targets))
        operators = {
            record["operator"]
            for record in records
            if record["op"] == "compare"
        }
        self.assertTrue({">=", "not in", ">"}.issubset(operators))
        augmented = {
            (record["target"], record["operator"])
            for record in records
            if record["op"] == "aug_assign"
        }
        self.assertEqual(augmented, {("value", "+="), ("value", "-=")})

        ops = {record["op"] for record in records}
        self.assertTrue(
            {
                "branch_if",
                "bool_op",
                "binary_op",
                "subscript_load",
                "loop_for",
                "loop_while",
                "return",
            }.issubset(ops)
        )


if __name__ == "__main__":
    unittest.main()
