"""Verify managed asset sources and sequence selections through resource nodes."""

import asyncio

import numpy as np
import pytest
from astropy.io import fits
from sqlalchemy import select
from tests.support.application import application
from tests.support.nodes.canvas import bind_canvas, resource_app, write_frame
from tests.support.nodes.resources import file_source, folder_source, resource_entries

from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.database.models.assets import ManagedFileRecord
from astrophoto.host.nodes.views import receipt
from astrophoto.schemas.media import HostPathsSource, MediaImportInput
from astrophoto.services.media.decoding.ser import Layout, write_ser
from astrophoto.services.media.imports.commit import commit
from astrophoto.services.media.imports.preview import preview
from astrophoto.services.media.receipts import import_receipt
from astrophoto.services.nodes.resources import asset_node_source, source_members


def test_video_asset_resolves_as_a_single_file_node_source(tmp_path):
    source = tmp_path / "capture.ser"
    with source.open("wb") as stream:
        write_ser(stream, Layout(2, 1, 1, 8, 1), iter([memoryview(b"12")]), lambda: None)
    entries = resource_entries(file_source(), folder_source())

    async def exercise():
        """Verify that a video is delivered as a single resource."""
        app = resource_app(tmp_path, entries)
        await app.start()
        try:
            with app.storage.acquire_library_service_binding() as binding:
                media = binding.active_library_services.media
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
                run, results, *_ = bind_canvas(app, media, entries)
                published = run("TestFileSource", source=value)
                receipt_output = receipt(entries["TestFileSource"], results, published, {"source": value})
                assert receipt_output["ports"][0]["previewable"] is False
                with results.acquire(published.refs[0]) as stored:
                    assert stored == media.files.resolve_asset_directory("video", asset.name) / "capture.ser"
                    assert stored.read_bytes() == source.read_bytes()
                stored.write_bytes(source.read_bytes() + b"x")
                with pytest.raises(ValueError, match="Node source changed"):
                    with results.acquire(published.refs[0]):
                        pytest.fail("Used a modified managed file")
                async with application(tmp_path / "second-library" / ".astrophoto") as second:
                    with second.storage.acquire_library_service_binding() as other:
                        other_media = other.active_library_services.media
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
                with pytest.raises(AstroPhotoError) as error:
                    run("TestFolderSource", source=value)
                assert error.value.details == {"reason": "reselect_source"}
        finally:
            await app.close()

    asyncio.run(exercise())


def test_file_source_resolves_the_selected_sequence_member(tmp_path):
    files = [write_frame(tmp_path / name, value) for name, value in (("A.fit", 11), ("B.fit", 29))]
    entries = resource_entries(file_source(), folder_source())

    async def exercise():
        """Resolve a selected member and compare it with its original file."""
        app = resource_app(tmp_path, entries)
        await app.start()
        try:
            with app.storage.acquire_library_service_binding() as binding:
                media = binding.active_library_services.media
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
                with media.database.open_read_session() as session:
                    members = session.scalars(
                        select(ManagedFileRecord)
                        .where(ManagedFileRecord.media_asset_id == asset_id)
                        .order_by(ManagedFileRecord.managed_file_position)
                    ).all()
                    first, second = (row.managed_file_id for row in members)
                run, results, *_ = bind_canvas(app, media, entries)
                folder = asset_node_source(media, asset_id, None)
                assert (folder.node_type, folder.title) == ("AstroPhotoFolderSource", "Frames")
                folder_result = run("TestFolderSource", source=folder.source)
                assert results.member_names(folder_result.refs[0]) == ["A.fits", "B.fits"]
                for file_id, title, expected in ((second, "B.fit", 29), (first, "A.fit", 11)):
                    selected = asset_node_source(media, asset_id, file_id)
                    assert (selected.node_type, selected.title) == ("AstroPhotoFileSource", title)
                    for trial in (True, False):
                        picked = run("TestFileSource", trial, source=selected.source)
                        assert len(picked.refs) == 1
                        with results.acquire(picked.refs[0], formal=not trial) as path:
                            assert np.all(fits.getdata(path) == expected)
                with media.database.open_write_transaction() as tx:
                    tx.database_write_session.get_one(ManagedFileRecord, first).is_file_excluded = True
                with pytest.raises(AstroPhotoError) as rejected:
                    asset_node_source(media, asset_id, first)
                assert rejected.value.code == "RESOURCE_NOT_FOUND"
                with pytest.raises(AstroPhotoError):
                    run("TestFileSource", source=f"{folder.source}:0")
                with pytest.raises(AstroPhotoError):
                    run("TestFolderSource", source=f"{folder.source}:{second}")
        finally:
            await app.close()

    asyncio.run(exercise())
