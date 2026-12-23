"""Offline checks for source coverage and the single-epoch views."""

import csv
import json
import tempfile
import unittest
from pathlib import Path

from atom_report import prepare, report


def event(name, start, end, kind, *, lane="sync", category="COMPUTE", expected=1):
    site = dict(name=name, location=f"sample.py:{name}", kind=kind, expected=expected, reason="fixture")
    row = dict(
        id=name,
        start_ns=start,
        end_ns=end,
        stage="load",
        module="test",
        pid=1,
        tid=1,
        lane=lane,
        name=name,
        type=category,
        status="ok",
        location=site["location"],
    )
    return site, row


class TestCoverage(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def fixture(self, *pairs, epoch="1", reviewed=True, missing=False):
        folder = self.root / epoch
        folder.mkdir()
        meta = dict(conditions={"sample": 1}, epoch=epoch, flow="test", wall_ns=100, complete=True, verified=True)
        (folder / "epoch.json").write_text(json.dumps(meta))
        (folder / "events.jsonl").write_text("".join(json.dumps(row) + "\n" for _, row in pairs if row))
        if not missing:
            table = dict(reviewed=reviewed, sites=[site for site, _ in pairs if site])
            (folder / "boundaries.json").write_text(json.dumps(table))
        return folder

    def rows(self, path, name):
        with (path / f"{name}.csv").open(encoding="utf-8-sig") as stream:
            return list(csv.DictReader(stream))

    def test_callback_and_observer(self):
        folder = self.fixture(
            event("write", 20, 90, "ATOMIC", category="FILE_WRITE"),
            event("observe", 0, 100, "OBSERVER", lane="ui", category="AUTOMATION"),
            event("save", 0, 100, "EXTERNAL"),
            (event("untaken", 0, 0, "ATOMIC", expected=0)[0], None),
        )
        report(folder)
        self.assertEqual([r["name"] for r in self.rows(folder, "timeline")], ["observe", "save", "write"])
        self.assertEqual([r["name"] for r in self.rows(folder, "hotspots")], ["write", "save"])
        self.assertEqual([r["type"] for r in self.rows(folder, "type_summary")], ["FILE_WRITE", "COMPUTE"])
        self.assertEqual([float(r["self_ms"]) for r in self.rows(folder, "type_details")], [0.00007, 0.00003])
        self.assertTrue(json.loads((folder / "summary.json").read_text())["atom_complete"])

    def test_missing_and_unreviewed_do_not_give_false_baselines(self):
        one = event("a", 0, 100, "ATOMIC")
        base = self.fixture(one, missing=True)
        report(base)
        self.assertFalse(self.rows(base, "hotspots"))
        self.assertIn("unlisted", self.rows(base, "coverage")[0]["issue"])
        other = self.fixture(one, epoch="2", reviewed=False)
        report(other, base)
        self.assertEqual(self.rows(other, "diff")[0]["change"], "unverified")
        self.assertFalse(json.loads((other / "summary.json").read_text())["atom_complete"])

    def test_known_parent_and_absent_child(self):
        folder = self.fixture(
            event("tx", 0, 100, "COMPOSITE"), event("sql", 95, 100, "EXTERNAL"), (event("begin", 0, 0, "EXTERNAL")[0], None)
        )
        report(folder)
        self.assertEqual([r["name"] for r in self.rows(folder, "hotspots")], ["sql"])
        self.assertEqual([r["issue"] for r in self.rows(folder, "coverage")], ["count_mismatch", "", "needs_breakdown"])
        self.assertEqual(self.rows(folder, "coverage")[0]["self_ms"], "")
        self.assertEqual(json.loads((folder / "summary.json").read_text())["gap_sites"], 2)

    def test_scope_external_and_repetitions(self):
        parent = event("scope", 0, 100, "SCOPE")
        a = event("a", 0, 50, "ATOMIC", expected=2)
        b = None, dict(a[1], id="repeat", start_ns=50, end_ns=100)
        folder = self.fixture(parent, a, b)
        report(folder)
        self.assertEqual(self.rows(folder, "hotspots")[0]["calls"], "2")
        self.assertTrue(json.loads((folder / "summary.json").read_text())["atom_complete"])
        bad = self.fixture(event("p", 0, 100, "ATOMIC"), a, epoch="2")
        report(bad, folder)
        self.assertFalse(self.rows(bad, "hotspots"))
        self.assertEqual(self.rows(bad, "diff")[0]["change"], "unverified")
        other = self.fixture(parent, a, b, epoch="3")
        report(other, folder)
        self.assertEqual([r["change"] for r in self.rows(other, "diff")], ["wall", "matched"])

    def test_inventory_never_overwrites_review(self):
        path = self.root / "sites.jsonl"
        row = dict(location="sample.py:1", column=2, scope="f", op="call", name="f:a")
        path.write_text(json.dumps(row))
        prepare(self.root, [path])
        plan = json.loads((self.root / "boundaries.json").read_text())
        self.assertFalse(plan["reviewed"])
        self.assertIsNone(plan["sites"][0]["expected"])
        with self.assertRaises(FileExistsError):
            prepare(self.root, [path])
        with self.assertRaises(ValueError):
            prepare(self.root, [path, path])

    def test_crossing_and_duplicate_ids(self):
        for idx, name in enumerate(("b", "a")):
            folder = self.fixture(event("a", 0, 70, "ATOMIC"), event(name, 30, 100, "EXTERNAL"), epoch=str(idx))
            with self.assertRaises(ValueError):
                report(folder)


if __name__ == "__main__":
    unittest.main()
