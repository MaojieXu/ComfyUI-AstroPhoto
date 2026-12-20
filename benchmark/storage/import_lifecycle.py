"""Measure small real FITS imports and transaction growth with isolated pytest fixtures."""

from time import perf_counter
from threading import Event
from collections import Counter
from sqlalchemy import event
from astrophoto_new.schemas.media import AppendTarget, HostPathsSource, LibraryImagesSource, MediaImportInput, PlanSelectionSource
from astrophoto_new.services.media.imports.commit import commit
from astrophoto_new.services.media.imports.preview import preview
from astrophoto_new.services.media.receipts import import_receipt
from astrophoto_new.services.media.runner import OperationControl
from astrophoto_new.services.media import decoding
from astrophoto_new.services.media.exports.export import export_destination, export_asset
from astrophoto_new.schemas.media import ExportDestinationInput, ExportInput
from astrophoto_new.services.media.receipts import export_receipt
from astrophoto_new.services.media.deletion import deletion_impact
import numpy as np
from astropy.io import fits
import os

pytest_plugins = ["tests_new.integration.conftest", "tests_new.integration.services.conftest"]


def test_import_lifecycle(make_media, database, tmp_path, monkeypatch):
    svc, runner = make_media()
    counts = Counter()
    for eng, k in [(database._reader, "read"), (database._writer, "write")]:
        event.listen(eng, "begin", lambda conn, key=k: counts.update([key]))
    orig = decoding.probe

    def probe(*a, **kw):
        counts.update(["probe"])
        return orig(*a, **kw)

    monkeypatch.setattr(decoding, "probe", probe)
    n = int(os.environ.get("ASTROPHOTO_BENCH_FRAMES", 64))
    assert 1 <= n <= 4999
    paths = []
    for i in range(n * 2 + 1):
        path = tmp_path / f"f{i:05}.fits"
        fits.writeto(path, np.full((32, 32), i, dtype=np.uint16))
        paths.append(str(path))

    def measure(label, fn):
        counts.clear()
        start = perf_counter()
        result = fn()
        print("METRIC", label, round(perf_counter() - start, 4), dict(counts), flush=True)
        return result

    def run(op):
        runner.jobs[op](OperationControl(Event(), Event()))

    def create(files, append=None, kind="sequence"):
        data = MediaImportInput(media_type=kind, source=HostPathsSource(kind="host_paths", paths=files), append_to=append)
        p = measure("preview", lambda: preview(svc, data))
        assert p.allowed, p.blockers
        if append is None and kind == "sequence":
            updated = MediaImportInput(
                media_type=kind,
                source=PlanSelectionSource(kind="plan", preview_id=p.preview_id, indices=list(range(len(files)))),
                notes="edited",
            )
            p = measure("edit", lambda: preview(svc, updated))
            assert p.allowed and not counts["probe"]
        op = commit(svc, p.preview_id, p.preview_id).operation_id
        measure("worker" + str(len(files)), lambda: run(op))
        r = import_receipt(svc, op, limit=200)
        assert r.status == "completed", r
        return r

    a = create(paths[:n]).created[0].asset_id
    for batch in [paths[n : n + 1], paths[n + 1 :]]:
        target = AppendTarget(asset_id=a, expected_version=svc.assets.get(a).row_version)
        assert create(batch, target).added_count == len(batch)
    item = svc.assets.get(a)
    assert item.file_count == n * 2 + 1
    folder = tmp_path / "out"
    folder.mkdir()
    dest = export_destination(svc, ExportDestinationInput(directory=str(folder)))
    op = export_asset(
        svc, a, ExportInput(expected_version=item.row_version, destination=dest.destination, idempotency_key="out")
    ).operation_id
    measure("export", lambda: run(op))
    out = export_receipt(svc, op)
    assert out.copied_count == n * 2 + 1
    for i, p in enumerate(sorted((folder / out.output_name).iterdir())):
        assert np.all(fits.getdata(p) == i)
    assert measure("delete-preview", lambda: deletion_impact(svc, a)).allowed
    items = create(paths[:16], kind="image").created
    src = LibraryImagesSource(kind="images", items=[{"asset_id": r.asset_id, "expected_version": r.row_version} for r in items])
    plan = measure("copy-preview", lambda: preview(svc, MediaImportInput(media_type="sequence", source=src, name="copy")))
    assert plan.allowed and not counts["probe"]
    op = commit(svc, plan.preview_id, "copy").operation_id
    measure("copy", lambda: run(op))
    assert import_receipt(svc, op).created[0].file_count == len(items)
