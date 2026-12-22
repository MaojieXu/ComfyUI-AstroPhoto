import asyncio
import json
from dataclasses import asdict
from threading import Event

import numpy as np
import pytest
from astropy.io import fits
from sqlalchemy import select
from tests.support.equipment import INSTANCE, LOCAL, RUNTIME
from tests.support.http import client_for

from astrophoto.api.registry import build_routes
from astrophoto.app import Application
from astrophoto.core.config import AppSettings
from astrophoto.core.config.cache import CacheSettings
from astrophoto.core.errors import AstroPhotoError
from astrophoto.database.models.assets import Asset, ManagedFile
from astrophoto.host.nodes.views import receipt, view_schema
from tests.support.node_sdk.examples import examples, transform
from astrophoto.node_sdk import register
from astrophoto.nodes.bundle import core_nodes
from astrophoto.schemas.media import HostPathsSource, MediaImportInput, RetryImportInput
from astrophoto.services import Services
from astrophoto.services.nodes.cache import CacheNode, CanvasSnapshot
from astrophoto.services.media.decoding.ser import Layout, write_ser
from astrophoto.services.media.imports.commit import commit
from astrophoto.services.media.imports.preview import preview
from astrophoto.services.media.imports.retry import retry_import
from astrophoto.services.media.receipts import import_receipt
from astrophoto.services.media.runner import OperationQueueFull
from astrophoto.services.nodes.execution import execute_node
from astrophoto.services.nodes.preview.display import render_pixels
from astrophoto.services.nodes.resources import asset_node_source, execute_resources, source_members

entries = register(core_nodes)


def _fits(path, value):
    fits.writeto(path, np.full((8, 8), value, dtype=np.int16))
    return path


def _app(tmp_path):
    app = Application[Services](
        AppSettings(data_home=tmp_path / ".astrophoto", cache=CacheSettings(minimum_free_bytes=0)), trusted_local=True
    )
    app.node_types = frozenset(entry.node.node_id for entry in entries)
    return app


def _runner(app, media, extra=()):
    cache = app.node_cache
    canvas = cache.sync(
        CanvasSnapshot(
            canvas="Core Fixture",
            nodes=[
                CacheNode(id=str(i), name=entry.node.title.en, type=entry.node.node_id) for i, entry in enumerate((*entries, *extra), 1)
            ],
        )
    ).canvas_id
    assert canvas is not None

    def run(index, trial=False, prompt_id=None, **values):
        return execute_resources(entries[index - 1], cache.results, media, canvas, str(index), values, trial, lambda: None, prompt_id)

    return run, cache.results, canvas


def test_original_registration_fields():
    expected = (
        ("AstroPhotoFileSource", (), ("source",), ("file_path",), False),
        ("AstroPhotoFolderSource", (), ("source",), ("folder_path",), False),
        ("AstroPhotoAggregate", ("files", "folders"), (), ("folder_path",), True),
        ("AstroPhotoExtractFile", ("folder_path",), ("selection",), ("file_path",), False),
        ("AstroPhotoExtractFiles", ("folder_path",), ("selection",), ("folder_path",), True),
        ("AstroPhotoCollectResult", ("source",), ("catalog",), (), True),
        ("AstroPhotoCollectFolder", ("source",), ("catalog",), (), True),
    )
    assert (
        tuple(
            (
                entry.node.node_id,
                tuple(f.id for f in entry.inputs),
                tuple(p.id for p in entry.node.parameters),
                tuple(p.id for p in entry.outputs),
                entry.node.terminal,
            )
            for entry in entries
        )
        == expected
    )
    assert view_schema(entries[2])["dynamicInputs"] == ["files", "folders"]
    assert view_schema(entries[4])["controls"] == [{"id": "selection", "kind": "members", "relativeTo": "folder_path"}]
    assert view_schema(entries[4])["viewers"][0]["compareInputs"] is False
    assert [entry.locale()["display_name"] for entry in entries] == [
        "导入文件",
        "导入文件夹",
        "汇集文件",
        "提取单图",
        "筛选文件",
        "结果入库",
        "目录入库",
    ]


def test_core_read_only_trial_and_formal_folders(tmp_path):
    source = tmp_path / "sources"
    source.mkdir()
    standalone = _fits(tmp_path / "A.fit", 1)
    first = _fits(source / "A.fit", 2)
    reserve = _fits(source / "A_2.fit", 3)
    hidden = source / "nested"
    hidden.mkdir()
    _fits(hidden / "ignore.fit", 4)

    async def exercise():
        app = _app(tmp_path)
        await app.start()
        try:
            with app.storage.acquire() as binding:
                run, results, canvas = _runner(app, binding.services.media)
                folder = run(2, source=str(source))
                file = run(1, source=str(standalone))
                inputs = {"files": {"file0": file.refs[0], "file1": file.refs[0]}, "folders": {"folder0": folder.refs}}
                trial = run(3, True, **inputs)
                assert results.member_names(trial.refs[0]) == ["A.fit", "A_3.fit", "A_2.fit"]
                assert not list(app.node_cache.root.rglob("*.fit"))
                assert results.used == 0
                with pytest.raises(RuntimeError, match="incompatible|output"):
                    with results.acquire(trial.refs[0]):
                        pytest.fail("Trial reference used formally")
                selected = run(5, True, folder_path=trial.refs, selection='["A_2.fit","A.fit"]')
                assert results.member_names(selected.refs[0]) == ["A_2.fit", "A.fit"]
                assert not list(app.node_cache.root.rglob("*.fit"))
                info = receipt(entries[4], results, selected, {"folder_path": trial.refs, "selection": '["A_2.fit","A.fit"]'})
                assert info["ports"] == [{"id": "folder_path", "count": 2, "sequence": True}]
                headers = {**LOCAL, "Sec-Fetch-Site": "same-origin", RUNTIME: app.runtime.runtime_id, INSTANCE: app.storage.instance_id}
                async with client_for(*build_routes(app, groups=("canvas_cache",)), runtime=app.runtime) as http:
                    async with http.post("/astrophoto/v1/nodes/members", json=asdict(selected.refs[0]), headers=headers) as response:
                        assert response.status == 200 and (await response.json())["names"] == ["A_2.fit", "A.fit"]
                    async with http.post(
                        "/astrophoto/v1/nodes/render",
                        headers=headers,
                        json={
                            "source": asdict(selected.refs[0]),
                            "mode": "none",
                            "linked": True,
                        },
                    ) as response:
                        assert response.status == 200
                        assert response.headers["Content-Type"] == "application/octet-stream"
                        assert response.headers["X-AstroPhoto-Width"] == "8"
                        assert response.headers["X-AstroPhoto-Height"] == "8"
                        assert response.headers["X-AstroPhoto-Channels"] == "1"
                        assert response.headers["X-AstroPhoto-Pixel-Format"] == "uint16le"
                        assert len(await response.read()) == 8 * 8 * 2
                    async with http.post(
                        "/astrophoto/v1/nodes/pick-source",
                        headers={**headers, "Sec-Fetch-Site": "cross-site"},
                        json={"kind": "folder"},
                    ) as response:
                        assert response.status == 403
                formal = run(3, **inputs)
                extracted = run(4, folder_path=folder.refs, selection="A.fit")
                with results.acquire(extracted.refs[0]) as path:
                    assert path == first
                single = run(5, folder_path=formal.refs, selection='["A_3.fit"]')
                assert single.output(entries[4].outputs[0]) == single.refs
                with results.acquire(single.refs[0]) as path:
                    assert path.name == "A_3.fit" and path.read_bytes() == first.read_bytes()
                    assert path.parent.is_dir() and path.is_relative_to(app.node_cache.root)
                with pytest.raises(FileNotFoundError):
                    run(5, folder_path=formal.refs, selection='["missing.fit"]')
                assert first.exists() and reserve.exists() and standalone.exists()
                assert all((canvas, str(i)) in results.nodes for i in range(1, 8))
        finally:
            await app.close()

    asyncio.run(exercise())


def test_video_asset_resolves_as_a_single_file_node_source(tmp_path):
    source = tmp_path / "capture.ser"
    with source.open("wb") as stream:
        write_ser(stream, Layout(2, 1, 1, 8, 1), iter([memoryview(b"12")]), lambda: None)

    async def exercise():
        app = _app(tmp_path)
        await app.start()
        try:
            with app.storage.acquire() as binding:
                media = binding.services.media
                plan = preview(
                    media,
                    MediaImportInput(media_type="video", source=HostPathsSource(kind="host_paths", paths=[str(source)])),
                )
                jobs = []
                operation = commit(media, plan.preview_id, "video-source", on_scheduled=jobs.append)
                await asyncio.wrap_future(jobs[0])
                outcome = import_receipt(media, operation.operation_id)
                assert outcome.status == "completed"
                asset = media.assets.get(outcome.created[0].asset_id)
                selected = asset_node_source(media, asset.id, None)
                assert (selected.node_type, selected.title) == ("AstroPhotoFileSource", asset.name)
                value = selected.source
                run, results, _ = _runner(app, media)
                published = run(1, source=value)
                receipt_output = receipt(entries[0], results, published, {"source": value})
                assert receipt_output["ports"][0]["previewable"] is False
                with results.acquire(published.refs[0]) as stored:
                    assert stored == media.files.asset_directory("video", asset.name) / "capture.ser"
                    assert stored.read_bytes() == source.read_bytes()
                stored.write_bytes(source.read_bytes() + b"x")
                with pytest.raises(ValueError, match="Node source changed"):
                    with results.acquire(published.refs[0]):
                        pytest.fail("Used a modified managed file")
                second = _app(tmp_path / "second-library")
                await second.start()
                try:
                    with second.storage.acquire() as other:
                        other_media = other.services.media
                        other_plan = preview(
                            other_media,
                            MediaImportInput(media_type="video", source=HostPathsSource(kind="host_paths", paths=[str(source)])),
                        )
                        other_jobs = []
                        other_op = commit(other_media, other_plan.preview_id, "same-id", on_scheduled=other_jobs.append)
                        await asyncio.wrap_future(other_jobs[0])
                        assert import_receipt(other_media, other_op.operation_id).created[0].asset_id == asset.id
                        with pytest.raises(AstroPhotoError) as changed:
                            source_members(other_media, value, False)
                        assert changed.value.details == {"reason": "reselect_source"}
                finally:
                    await second.close()
                with pytest.raises(AstroPhotoError) as error:
                    run(2, source=value)
                assert error.value.details == {"reason": "reselect_source"}
        finally:
            await app.close()

    asyncio.run(exercise())


def test_file_source_resolves_the_selected_sequence_member(tmp_path):
    files = [_fits(tmp_path / name, value) for name, value in (("A.fit", 11), ("B.fit", 29))]

    async def exercise():
        app = _app(tmp_path)
        await app.start()
        try:
            with app.storage.acquire() as binding:
                media = binding.services.media
                plan = preview(
                    media,
                    MediaImportInput(
                        media_type="sequence", name="Frames", source=HostPathsSource(kind="host_paths", paths=list(map(str, files)))
                    ),
                )
                jobs = []
                operation = commit(media, plan.preview_id, "sequence-member", on_scheduled=jobs.append)
                await asyncio.wrap_future(jobs[0])
                outcome = import_receipt(media, operation.operation_id)
                assert outcome.status == "completed"
                asset_id = outcome.created[0].asset_id
                with media.database.read() as session:
                    members = session.scalars(
                        select(ManagedFile).where(ManagedFile.asset_id == asset_id).order_by(ManagedFile.position)
                    ).all()
                    first, second = (row.id for row in members)
                run, results, _ = _runner(app, media)
                folder = asset_node_source(media, asset_id, None)
                assert (folder.node_type, folder.title) == ("AstroPhotoFolderSource", "Frames")
                folder_result = run(2, source=folder.source)
                assert results.member_names(folder_result.refs[0]) == ["A.fits", "B.fits"]
                for file_id, title, expected in ((second, "B.fit", 29), (first, "A.fit", 11)):
                    selected = asset_node_source(media, asset_id, file_id)
                    assert (selected.node_type, selected.title) == ("AstroPhotoFileSource", title)
                    for trial in (True, False):
                        picked = run(1, trial, source=selected.source)
                        assert len(picked.refs) == 1
                        with results.acquire(picked.refs[0], formal=not trial) as path:
                            assert np.all(fits.getdata(path) == expected)
                with media.database.write() as tx:
                    tx.session.get_one(ManagedFile, first).excluded = True
                with pytest.raises(AstroPhotoError) as rejected:
                    asset_node_source(media, asset_id, first)
                assert rejected.value.code == "RESOURCE_NOT_FOUND"
                with pytest.raises(AstroPhotoError):
                    run(1, source=f"{folder.source}:0")
                with pytest.raises(AstroPhotoError):
                    run(2, source=f"{folder.source}:{second}")
        finally:
            await app.close()

    asyncio.run(exercise())


def test_sources_and_copied_directories_keep_preview_and_formal_in_sync(tmp_path):
    directory = tmp_path / "frames"
    directory.mkdir()
    frame = _fits(directory / "A.fits", 32767)
    _fits(directory / "B.fits", 12000)
    multiplier = next(entry for entry in register(examples) if entry.node is transform and not entry.batch)

    async def exercise():
        app = _app(tmp_path)
        await app.start()
        try:
            with app.storage.acquire() as binding:
                run, results, canvas = _runner(app, binding.services.media, (multiplier, multiplier))
                source = run(1, True, source=str(frame))
                trial = execute_node(multiplier, results, canvas, "8", {"image": source.refs[0], "factor": 1}, True)
                chained = execute_node(multiplier, results, canvas, "9", {"image": trial.refs[0], "factor": 1}, True)
                with results.acquire(chained.refs[0], formal=False) as path:
                    assert fits.getdata(path).shape == (8, 8)
                formal_source = run(1, source=str(frame))
                formal_image = execute_node(multiplier, results, canvas, "8", {"image": formal_source.refs[0], "factor": 1}, False)
                with results.acquire(formal_image.refs[0]) as path:
                    assert fits.getdata(path).shape == (8, 8)
                    rendered, _ = render_pixels(
                        path, mode="none", linked=True, display_range=results.info(formal_image.refs[0]).display_range
                    )
                    original, _ = render_pixels(frame, mode="none", linked=True)
                    assert rendered == original

                folder = run(2, source=str(directory))
                # Preview a selection before its materialized directory exists.
                names = '["A.fits"]'
                selected = run(5, True, folder_path=folder.refs, selection=names)
                preview_args = {"folders": {"folder0": folder.refs, "folder1": selected.refs}}
                merged = run(3, True, **preview_args)
                assert results.member_names(merged.refs[0]) == ["A.fits", "B.fits"]
                copied = run(5, folder_path=folder.refs, selection=names)
                formal_args = {"folders": {"folder0": folder.refs, "folder1": copied.refs}}
                combined = run(3, **formal_args)
                assert results.member_names(combined.refs[0]) == ["A.fits", "B.fits"]
                assert run(5, True, folder_path=folder.refs, selection=names) == copied
                assert run(3, True, **formal_args) == combined
                with results.acquire(copied.refs[0]) as internal:
                    with pytest.raises(AstroPhotoError) as bad_source:
                        run(1, source=str(internal))
                    assert bad_source.value.details == {"reason": "invalid_external_source"}

                fits.writeto(frame, np.zeros((64, 64), dtype=np.int16), overwrite=True)
                with pytest.raises(ValueError, match="Node source changed"):
                    with results.acquire(formal_source.refs[0]):
                        pytest.fail("Used the previous source identity")
                assert run(1, source=str(frame)).refs != formal_source.refs
        finally:
            await app.close()

    asyncio.run(exercise())


def test_queued_workflow_retry_requires_fresh_source_for_temporary_file(tmp_path, monkeypatch):
    source = tmp_path / "frames"
    source.mkdir()
    _fits(source / "A.fits", 1)

    async def exercise():
        app = _app(tmp_path)
        await app.start()
        try:
            with app.storage.acquire() as binding:
                media = binding.services.media
                run, _, _ = _runner(app, media)
                folder = run(2, source=str(source))
                copied = run(5, folder_path=folder.refs, selection='["A.fits"]')

                def full(*_args):
                    raise OperationQueueFull

                with monkeypatch.context() as patch:
                    patch.setattr(media.runner, "submit", full)
                    operation = run(7, prompt_id="job", source=copied.refs, catalog='{"catalog":{"name":"Sequence","role":"result"}}')
                assert import_receipt(media, operation).status == "blocked"
                with pytest.raises(AstroPhotoError) as error:
                    retry_import(media, operation, RetryImportInput(unit_indices=[0], idempotency_key="retry"), caller_scope="workbench")
                assert error.value.details == {"reason": "retry_source_reselection_required"}
                assert import_receipt(media, operation).status == "blocked"
        finally:
            await app.close()

    asyncio.run(exercise())


def test_formal_import_survives_canvas_close_and_uses_durable_operation(tmp_path):
    source = tmp_path / "frames"
    source.mkdir()
    input_file = _fits(source / "A.fits", 11)
    _fits(source / "B.fits", 12)

    async def exercise():
        app = _app(tmp_path)
        await app.start()
        release = Event()
        try:
            with app.storage.acquire() as binding:
                media = binding.services.media
                run, results, canvas = _runner(app, media)
                first = run(1, source=str(input_file))
                folder = run(2, source=str(source))
                selection = run(5, folder_path=folder.refs, selection='["B.fits","A.fits"]')
                with pytest.raises(ValueError, match="formal run"):
                    run(6, True, source=first.refs[0], catalog='{"catalog":{"name":"Preview","role":"result"}}')
                for obsolete in ('{"name":"Flat"}', '{"catalog":{"name":"Master","asset_type":"master_frame","master_type":"dark"}}'):
                    with pytest.raises(ValueError, match="Edit import settings"):
                        run(6, prompt_id="obsolete", source=first.refs[0], catalog=obsolete)
                invalid_roles = ("capture", "unknown", None, "invalid")
                for index, refs, roles in ((6, first.refs[0], invalid_roles), (7, selection.refs, (*invalid_roles, "master"))):
                    for role in roles:
                        catalog = json.dumps({"catalog": {"name": "Invalid", "role": role}})
                        with pytest.raises(ValueError, match="Edit import settings"):
                            run(index, prompt_id="invalid", source=refs, catalog=catalog)
                with media.database.read() as db:
                    assert list(db.scalars(select(Asset))) == []
                block = media.runner.submit(-1, lambda _: release.wait(20))
                catalog = '{"catalog":{"name":"Sequence"}}'
                operation = run(7, prompt_id="job", source=selection.refs, catalog=catalog)
                assert operation == run(7, prompt_id="job", source=selection.refs, catalog=catalog)
                single = run(
                    6,
                    prompt_id="job",
                    source=first.refs[0],
                    catalog='{"catalog":{"name":"Master","role":"master","frame_type":"dark"}}',
                )
                assert operation != single
                default_image = run(6, prompt_id="result", source=first.refs[0], catalog='{"catalog":{"name":"Result"}}')
                intermediate = run(6, prompt_id="stage", source=first.refs[0], catalog='{"catalog":{"name":"Stage","role":"intermediate"}}')
                with results.acquire(selection.refs[0]) as copied:
                    assert copied.is_file()
                closing = asyncio.create_task(asyncio.to_thread(app.node_cache.discard, "Core Fixture"))
                for _ in range(100):
                    if (canvas, "5") not in results.nodes:
                        break
                    await asyncio.sleep(0.01)
                assert (canvas, "5") not in results.nodes and not closing.done() and copied.is_file()
                release.set()
                await asyncio.wait_for(closing, 20)
                assert block.done() and not copied.exists()
                for job in (operation, single, default_image, intermediate):
                    outcome = import_receipt(media, job)
                    assert outcome.status == "completed", outcome
                with media.database.write() as tx:
                    seq = tx.session.scalar(select(Asset).where(Asset.name == "Sequence"))
                    assert seq and seq.origin == "workflow" and seq.role == "intermediate"
                    assert tx.session.scalar(select(Asset.role).where(Asset.name == "Stage")) == "intermediate"
                    assert tx.session.scalar(select(Asset.role).where(Asset.name == "Result")) == "result"
                    frames = list(
                        tx.session.scalars(select(ManagedFile).where(ManagedFile.asset_id == seq.id).order_by(ManagedFile.position))
                    )
                    assert [frame.original_filename for frame in frames] == ["B.fits", "A.fits"]
                    frames[0].excluded = True
                    identity = seq.id
                    remaining = frames[1].stored_filename
                    master = tx.session.scalar(select(Asset).where(Asset.name == "Master"))
                    assert master and master.role == "master" and master.frame_type == "dark"
                assert [member.name for member in source_members(media, f"asset:{binding.instance_id}:{identity}", True)] == [remaining]
        finally:
            release.set()
            await app.close()

    asyncio.run(exercise())
