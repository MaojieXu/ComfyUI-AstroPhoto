import asyncio

import numpy as np
import pytest
from astropy.io import fits
from tests.support.application import INSTANCE, LOCAL, RUNTIME, application
from tests.support.http import client_for, request
from tests.support.nodes.canvas import bind_canvas, build_node_reference_payload, resource_app, write_frame
from tests.support.nodes.examples import examples, transform
from tests.support.nodes.resources import (
    aggregate,
    extract_file,
    extract_files,
    file_source,
    folder_source,
    resource_entries,
)

from astrophoto.api.registry import build_routes
from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.host.nodes.views import receipt
from astrophoto.nodes import register
from astrophoto.services.nodes.execution import run_node_operation
from astrophoto.services.nodes.preview.display import render_preview_pixels


def test_resource_nodes_keep_trial_and_formal_paths_and_http(tmp_path):
    entries = resource_entries(file_source(), folder_source(), aggregate(), extract_file(), extract_files())
    source = tmp_path / "sources"
    source.mkdir()
    standalone = write_frame(tmp_path / "A.fit", 1)
    first = write_frame(source / "A.fit", 2)
    reserve = write_frame(source / "A_2.fit", 3)
    hidden = source / "nested"
    hidden.mkdir()
    write_frame(hidden / "ignore.fit", 4)

    async def exercise():
        """Compare resource execution in trial and formal runs through the HTTP boundary."""
        app = resource_app(tmp_path, entries)
        await app.start()
        try:
            with app.storage.acquire_library_service_binding() as binding:
                run, results, canvas, *_ = bind_canvas(app, binding.active_library_services.library_media_runtime, entries)
                folder = run("TestFolderSource", source=str(source))
                file = run("TestFileSource", source=str(standalone))
                inputs = {
                    "files": {"file0": file.execution_result_references[0], "file1": file.execution_result_references[0]},
                    "folders": {"folder0": folder.execution_result_references},
                }
                trial = run("TestAggregate", True, **inputs)
                assert results.list_member_filenames(trial.execution_result_references[0]) == ["A.fit", "A_3.fit", "A_2.fit"]
                assert not list(app.node_cache.cache_storage_root.rglob("*.fit"))
                assert results.used_cache_bytes == 0
                with pytest.raises(RuntimeError, match="incompatible|output"):
                    with results.acquire_result_path(trial.execution_result_references[0]):
                        pytest.fail("Trial reference used formally")
                selected = run("TestExtractFiles", True, folder_path=trial.execution_result_references, selection='["A_2.fit","A.fit"]')
                assert results.list_member_filenames(selected.execution_result_references[0]) == ["A_2.fit", "A.fit"]
                assert not list(app.node_cache.cache_storage_root.rglob("*.fit"))
                info = receipt(
                    entries["TestExtractFiles"],
                    results,
                    selected,
                    {"folder_path": trial.execution_result_references, "selection": '["A_2.fit","A.fit"]'},
                )
                assert info["ports"] == [{"id": "folder_path", "count": 2, "sequence": True}]
                headers = {
                    **LOCAL,
                    "Sec-Fetch-Site": "same-origin",
                    RUNTIME: app.runtime.runtime_id,
                    INSTANCE: app.storage.library_instance_identifier,
                }
                async with client_for(*build_routes(app, groups=("canvas_cache",)), runtime=app.runtime) as http:
                    selected_reference_payload = build_node_reference_payload(selected.execution_result_references[0])
                    members = await request(http, headers, "POST", "/nodes/members", json=selected_reference_payload)
                    assert members["names"] == ["A_2.fit", "A.fit"]
                    async with http.post(
                        "/astrophoto/v1/nodes/render",
                        headers=headers,
                        json={
                            "source": selected_reference_payload,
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
                    await request(
                        http,
                        {**headers, "Sec-Fetch-Site": "cross-site"},
                        "POST",
                        "/nodes/pick-source",
                        403,
                        json={"kind": "folder"},
                    )
                formal = run("TestAggregate", **inputs)
                extracted = run("TestExtractFile", folder_path=folder.execution_result_references, selection="A.fit")
                with results.acquire_result_path(extracted.execution_result_references[0]) as path:
                    assert path == first
                single = run("TestExtractFiles", folder_path=formal.execution_result_references, selection='["A_3.fit"]')
                assert single.resolve_output_port(entries["TestExtractFiles"].outputs[0]) == single.execution_result_references
                with results.acquire_result_path(single.execution_result_references[0]) as path:
                    assert path.name == "A_3.fit" and path.read_bytes() == first.read_bytes()
                    assert path.parent.is_dir() and path.is_relative_to(app.node_cache.cache_storage_root)
                with pytest.raises(FileNotFoundError):
                    run("TestExtractFiles", folder_path=formal.execution_result_references, selection='["missing.fit"]')
                assert first.exists() and reserve.exists() and standalone.exists()
                assert all((canvas, str(i)) in results.node_states_by_identifier for i in range(1, len(entries) + 1))
        finally:
            await app.close()

        async with application(tmp_path / ".astrophoto") as reopened:
            assert reopened.storage.library_lifecycle_status == "ready"
            assert first.exists() and reserve.exists() and standalone.exists()

    asyncio.run(exercise())


def test_sources_and_copied_directories_keep_preview_and_formal_in_sync(tmp_path):
    entries = resource_entries(file_source(), folder_source(), aggregate(), extract_files())
    directory = tmp_path / "frames"
    directory.mkdir()
    frame = write_frame(directory / "A.fits", 32767)
    write_frame(directory / "B.fits", 12000)
    multiplier = next(entry for entry in register(examples) if entry.node is transform and not entry.batch)

    async def exercise():
        """Compare source and copied-directory behavior across both execution modes."""
        app = resource_app(tmp_path, entries)
        await app.start()
        try:
            with app.storage.acquire_library_service_binding() as binding:
                run, results, canvas, _, extras = bind_canvas(
                    app, binding.active_library_services.library_media_runtime, entries, (multiplier, multiplier)
                )
                source = run("TestFileSource", True, source=str(frame))
                trial = run_node_operation(
                    multiplier, results, canvas, extras[0], {"image": source.execution_result_references[0], "factor": 1}, True
                )
                chained = run_node_operation(
                    multiplier, results, canvas, extras[1], {"image": trial.execution_result_references[0], "factor": 1}, True
                )
                with results.acquire_result_path(chained.execution_result_references[0], is_formal_lease=False) as path:
                    assert fits.getdata(path).shape == (8, 8)
                formal_source = run("TestFileSource", source=str(frame))
                formal_image = run_node_operation(
                    multiplier, results, canvas, extras[0], {"image": formal_source.execution_result_references[0], "factor": 1}, False
                )
                with results.acquire_result_path(formal_image.execution_result_references[0]) as path:
                    assert fits.getdata(path).shape == (8, 8)
                    rendered, _ = render_preview_pixels(
                        path,
                        requested_stretch_mode="none",
                        is_channel_linked=True,
                        display_value_bounds=results.read_result_metadata(formal_image.execution_result_references[0]).display_value_bounds,
                    )
                    original, _ = render_preview_pixels(frame, requested_stretch_mode="none", is_channel_linked=True)
                    assert rendered == original

                folder = run("TestFolderSource", source=str(directory))
                # Preview a selection before its materialized directory exists.
                names = '["A.fits"]'
                selected = run("TestExtractFiles", True, folder_path=folder.execution_result_references, selection=names)
                preview_args = {"folders": {"folder0": folder.execution_result_references, "folder1": selected.execution_result_references}}
                merged = run("TestAggregate", True, **preview_args)
                assert results.list_member_filenames(merged.execution_result_references[0]) == ["A.fits", "B.fits"]
                copied = run("TestExtractFiles", folder_path=folder.execution_result_references, selection=names)
                formal_args = {"folders": {"folder0": folder.execution_result_references, "folder1": copied.execution_result_references}}
                combined = run("TestAggregate", **formal_args)
                assert results.list_member_filenames(combined.execution_result_references[0]) == ["A.fits", "B.fits"]
                assert run("TestExtractFiles", True, folder_path=folder.execution_result_references, selection=names) == copied
                assert run("TestAggregate", True, **formal_args) == combined
                with results.acquire_result_path(copied.execution_result_references[0]) as internal:
                    with pytest.raises(AstroPhotoError) as bad_source:
                        run("TestFileSource", source=str(internal))
                    assert bad_source.value.details == {"reason": "invalid_external_source"}

                fits.writeto(frame, np.zeros((64, 64), dtype=np.int16), overwrite=True)
                with pytest.raises(ValueError, match="Node source changed"):
                    with results.acquire_result_path(formal_source.execution_result_references[0]):
                        pytest.fail("Used the previous source identity")
                assert run("TestFileSource", source=str(frame)).execution_result_references != formal_source.execution_result_references
        finally:
            await app.close()

    asyncio.run(exercise())
