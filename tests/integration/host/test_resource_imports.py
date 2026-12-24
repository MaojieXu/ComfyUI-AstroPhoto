"""Exercise resource-node imports across queue failures, cache cleanup, and reopen."""

import asyncio
import json
from threading import Event

import numpy as np
import pytest
from astropy.io import fits
from sqlalchemy import select
from tests.support.application import application
from tests.support.nodes.canvas import bind_canvas, resource_app, write_frame
from tests.support.nodes.resources import collect_folder, collect_image, extract_files, file_source, folder_source, resource_entries

from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.database.models.assets import ManagedFileRecord, MediaAssetRecord
from astrophoto.schemas.media import RetryImportInput
from astrophoto.services.media.imports.retry import retry_import
from astrophoto.services.media.receipts import import_receipt
from astrophoto.services.media.runner import OperationQueueFull
from astrophoto.services.nodes.resources import asset_node_source, source_members


def test_queued_workflow_retry_requires_fresh_source_for_temporary_file(tmp_path, monkeypatch):
    source = tmp_path / "frames"
    source.mkdir()
    write_frame(source / "A.fits", 1)
    entries = resource_entries(folder_source(), extract_files(), collect_folder())

    async def exercise():
        """Retry after temporary input invalidation and inspect the outcome."""
        app = resource_app(tmp_path, entries)
        await app.start()
        try:
            with app.storage.acquire_library_service_binding() as binding:
                media = binding.active_library_services.media
                run, *_ = bind_canvas(app, media, entries)
                folder = run("TestFolderSource", source=str(source))
                copied = run("TestExtractFiles", folder_path=folder.refs, selection='["A.fits"]')

                def full(*_args):
                    """Simulate a saturated operation queue during import."""
                    raise OperationQueueFull

                with monkeypatch.context() as patch:
                    patch.setattr(media.runner, "submit", full)
                    operation = run(
                        "TestCollectFolder",
                        prompt_id="job",
                        source=copied.refs,
                        catalog='{"catalog":{"name":"Sequence","role":"result"}}',
                    )
                assert import_receipt(media, operation).status == "blocked"
                with pytest.raises(AstroPhotoError) as error:
                    retry_import(
                        media,
                        operation,
                        RetryImportInput(unit_indices=[0], idempotency_key="retry"),
                        caller_scope="workbench",
                    )
                assert error.value.details == {"reason": "retry_source_reselection_required"}
                assert import_receipt(media, operation).status == "blocked"
        finally:
            await app.close()

    asyncio.run(exercise())


def _assert_invalid_imports_leave_library_empty(run, first, selection, media):
    """Reject preview, obsolete catalogs and invalid roles before queueing any work."""
    with pytest.raises(ValueError, match="formal run"):
        run(
            "TestCollectImage",
            True,
            source=first.refs[0],
            catalog='{"catalog":{"name":"Preview","role":"result"}}',
        )
    for obsolete in ('{"name":"Flat"}', '{"catalog":{"name":"Master","asset_type":"master_frame","master_type":"dark"}}'):
        with pytest.raises(ValueError, match="Edit import settings"):
            run("TestCollectImage", prompt_id="obsolete", source=first.refs[0], catalog=obsolete)
    invalid_roles = ("capture", "unknown", None, "invalid")
    for node_id, refs, roles in (
        ("TestCollectImage", first.refs[0], invalid_roles),
        ("TestCollectFolder", selection.refs, (*invalid_roles, "master")),
    ):
        for role in roles:
            catalog = json.dumps({"catalog": {"name": "Invalid", "role": role}})
            with pytest.raises(ValueError, match="Edit import settings"):
                run(node_id, prompt_id="invalid", source=refs, catalog=catalog)
    with media.database.open_read_session() as db:
        assert list(db.scalars(select(MediaAssetRecord))) == []


def test_formal_import_survives_canvas_close_and_uses_durable_operation(tmp_path):
    source = tmp_path / "frames"
    source.mkdir()
    input_file = write_frame(source / "A.fits", 11)
    write_frame(source / "B.fits", 12)
    entries = resource_entries(
        file_source(),
        folder_source(),
        extract_files(),
        collect_image(),
        collect_folder(),
    )

    async def exercise():
        """Close the canvas and verify the import can still be reconciled."""
        app = resource_app(tmp_path, entries)
        release = Event()
        try:
            await app.start()
            with app.storage.acquire_library_service_binding() as binding:
                media = binding.active_library_services.media
                run, results, canvas, positions, _ = bind_canvas(app, media, entries)
                first = run("TestFileSource", source=str(input_file))
                folder = run("TestFolderSource", source=str(source))
                selection = run("TestExtractFiles", folder_path=folder.refs, selection='["B.fits","A.fits"]')
                _assert_invalid_imports_leave_library_empty(run, first, selection, media)
                block = media.runner.submit(-1, lambda _: release.wait(20))
                catalog = '{"catalog":{"name":"Sequence"}}'
                operation = run("TestCollectFolder", prompt_id="job", source=selection.refs, catalog=catalog)
                assert operation == run("TestCollectFolder", prompt_id="job", source=selection.refs, catalog=catalog)
                single = run(
                    "TestCollectImage",
                    prompt_id="job",
                    source=first.refs[0],
                    catalog='{"catalog":{"name":"Master","role":"master","frame_type":"dark"}}',
                )
                assert operation != single
                default_image = run(
                    "TestCollectImage",
                    prompt_id="result",
                    source=first.refs[0],
                    catalog='{"catalog":{"name":"Result"}}',
                )
                intermediate = run(
                    "TestCollectImage",
                    prompt_id="stage",
                    source=first.refs[0],
                    catalog='{"catalog":{"name":"Stage","role":"intermediate"}}',
                )
                with results.acquire(selection.refs[0]) as copied:
                    assert copied.is_file()
                closing = asyncio.create_task(asyncio.to_thread(app.node_cache.discard, "Resource Fixture"))
                for _ in range(100):
                    if (canvas, positions["TestExtractFiles"]) not in results.nodes:
                        break
                    await asyncio.sleep(0.01)
                assert (canvas, positions["TestExtractFiles"]) not in results.nodes and not closing.done() and copied.is_file()
                release.set()
                await asyncio.wait_for(closing, 20)
                assert block.done() and not copied.exists()
                for job in (operation, single, default_image, intermediate):
                    outcome = import_receipt(media, job)
                    assert outcome.status == "completed", outcome
                with media.database.open_write_transaction() as tx:
                    seq = tx.database_write_session.scalar(select(MediaAssetRecord).where(MediaAssetRecord.media_asset_name == "Sequence"))
                    assert seq and seq.media_asset_origin == "workflow" and seq.media_asset_role == "intermediate"
                    assert (
                        tx.database_write_session.scalar(
                            select(MediaAssetRecord.media_asset_role).where(MediaAssetRecord.media_asset_name == "Stage")
                        )
                        == "intermediate"
                    )
                    assert (
                        tx.database_write_session.scalar(
                            select(MediaAssetRecord.media_asset_role).where(MediaAssetRecord.media_asset_name == "Result")
                        )
                        == "result"
                    )
                    frames = list(
                        tx.database_write_session.scalars(
                            select(ManagedFileRecord)
                            .where(ManagedFileRecord.media_asset_id == seq.media_asset_id)
                            .order_by(ManagedFileRecord.managed_file_position)
                        )
                    )
                    assert [frame.managed_file_original_filename for frame in frames] == ["B.fits", "A.fits"]
                    frames[0].is_file_excluded = True
                    identity = seq.media_asset_id
                    remaining = frames[1].managed_file_stored_filename
                    master = tx.database_write_session.scalar(select(MediaAssetRecord).where(MediaAssetRecord.media_asset_name == "Master"))
                    assert master and master.media_asset_role == "master" and master.asset_frame_type == "dark"
                assert [
                    member.name for member in source_members(media, f"asset:{binding.library_instance_identifier}:{identity}", True)
                ] == [remaining]
        finally:
            release.set()
            await app.close()

        async with application(tmp_path / ".astrophoto") as reopened:
            with reopened.storage.acquire_library_service_binding() as binding:
                selected = asset_node_source(binding.active_library_services.media, identity, None)
                assert (selected.node_type, selected.title) == ("AstroPhotoFolderSource", "Sequence")
                members = source_members(binding.active_library_services.media, selected.source, True)
                assert [member.name for member in members] == [remaining]
                np.testing.assert_array_equal(fits.getdata(members[0].ref.read_path()), np.full((8, 8), 11, dtype=np.int16))

    asyncio.run(exercise())
