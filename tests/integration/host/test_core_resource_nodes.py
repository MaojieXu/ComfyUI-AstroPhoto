import asyncio
from dataclasses import asdict

import numpy as np
import pytest
from astropy.io import fits
from tests.support.application import INSTANCE, LOCAL, RUNTIME, application
from tests.support.http import client_for, request
from tests.support.nodes.canvas import bind_canvas, resource_app, write_frame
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
from astrophoto.services.nodes.execution import execute_node
from astrophoto.services.nodes.preview.display import render_pixels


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
                run, results, canvas, *_ = bind_canvas(app, binding.active_library_services.media, entries)
                folder = run("TestFolderSource", source=str(source))
                file = run("TestFileSource", source=str(standalone))
                inputs = {"files": {"file0": file.refs[0], "file1": file.refs[0]}, "folders": {"folder0": folder.refs}}
                trial = run("TestAggregate", True, **inputs)
                assert results.member_names(trial.refs[0]) == ["A.fit", "A_3.fit", "A_2.fit"]
                assert not list(app.node_cache.root.rglob("*.fit"))
                assert results.used == 0
                with pytest.raises(RuntimeError, match="incompatible|output"):
                    with results.acquire(trial.refs[0]):
                        pytest.fail("Trial reference used formally")
                selected = run("TestExtractFiles", True, folder_path=trial.refs, selection='["A_2.fit","A.fit"]')
                assert results.member_names(selected.refs[0]) == ["A_2.fit", "A.fit"]
                assert not list(app.node_cache.root.rglob("*.fit"))
                info = receipt(
                    entries["TestExtractFiles"],
                    results,
                    selected,
                    {"folder_path": trial.refs, "selection": '["A_2.fit","A.fit"]'},
                )
                assert info["ports"] == [{"id": "folder_path", "count": 2, "sequence": True}]
                headers = {
                    **LOCAL,
                    "Sec-Fetch-Site": "same-origin",
                    RUNTIME: app.runtime.runtime_id,
                    INSTANCE: app.storage.library_instance_identifier,
                }
                async with client_for(*build_routes(app, groups=("canvas_cache",)), runtime=app.runtime) as http:
                    members = await request(http, headers, "POST", "/nodes/members", json=asdict(selected.refs[0]))
                    assert members["names"] == ["A_2.fit", "A.fit"]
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
                    await request(
                        http,
                        {**headers, "Sec-Fetch-Site": "cross-site"},
                        "POST",
                        "/nodes/pick-source",
                        403,
                        json={"kind": "folder"},
                    )
                formal = run("TestAggregate", **inputs)
                extracted = run("TestExtractFile", folder_path=folder.refs, selection="A.fit")
                with results.acquire(extracted.refs[0]) as path:
                    assert path == first
                single = run("TestExtractFiles", folder_path=formal.refs, selection='["A_3.fit"]')
                assert single.output(entries["TestExtractFiles"].outputs[0]) == single.refs
                with results.acquire(single.refs[0]) as path:
                    assert path.name == "A_3.fit" and path.read_bytes() == first.read_bytes()
                    assert path.parent.is_dir() and path.is_relative_to(app.node_cache.root)
                with pytest.raises(FileNotFoundError):
                    run("TestExtractFiles", folder_path=formal.refs, selection='["missing.fit"]')
                assert first.exists() and reserve.exists() and standalone.exists()
                assert all((canvas, str(i)) in results.nodes for i in range(1, len(entries) + 1))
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
                run, results, canvas, _, extras = bind_canvas(app, binding.active_library_services.media, entries, (multiplier, multiplier))
                source = run("TestFileSource", True, source=str(frame))
                trial = execute_node(multiplier, results, canvas, extras[0], {"image": source.refs[0], "factor": 1}, True)
                chained = execute_node(multiplier, results, canvas, extras[1], {"image": trial.refs[0], "factor": 1}, True)
                with results.acquire(chained.refs[0], formal=False) as path:
                    assert fits.getdata(path).shape == (8, 8)
                formal_source = run("TestFileSource", source=str(frame))
                formal_image = execute_node(multiplier, results, canvas, extras[0], {"image": formal_source.refs[0], "factor": 1}, False)
                with results.acquire(formal_image.refs[0]) as path:
                    assert fits.getdata(path).shape == (8, 8)
                    rendered, _ = render_pixels(
                        path, mode="none", linked=True, display_range=results.info(formal_image.refs[0]).display_range
                    )
                    original, _ = render_pixels(frame, mode="none", linked=True)
                    assert rendered == original

                folder = run("TestFolderSource", source=str(directory))
                # Preview a selection before its materialized directory exists.
                names = '["A.fits"]'
                selected = run("TestExtractFiles", True, folder_path=folder.refs, selection=names)
                preview_args = {"folders": {"folder0": folder.refs, "folder1": selected.refs}}
                merged = run("TestAggregate", True, **preview_args)
                assert results.member_names(merged.refs[0]) == ["A.fits", "B.fits"]
                copied = run("TestExtractFiles", folder_path=folder.refs, selection=names)
                formal_args = {"folders": {"folder0": folder.refs, "folder1": copied.refs}}
                combined = run("TestAggregate", **formal_args)
                assert results.member_names(combined.refs[0]) == ["A.fits", "B.fits"]
                assert run("TestExtractFiles", True, folder_path=folder.refs, selection=names) == copied
                assert run("TestAggregate", True, **formal_args) == combined
                with results.acquire(copied.refs[0]) as internal:
                    with pytest.raises(AstroPhotoError) as bad_source:
                        run("TestFileSource", source=str(internal))
                    assert bad_source.value.details == {"reason": "invalid_external_source"}

                fits.writeto(frame, np.zeros((64, 64), dtype=np.int16), overwrite=True)
                with pytest.raises(ValueError, match="Node source changed"):
                    with results.acquire(formal_source.refs[0]):
                        pytest.fail("Used the previous source identity")
                assert run("TestFileSource", source=str(frame)).refs != formal_source.refs
        finally:
            await app.close()

    asyncio.run(exercise())
