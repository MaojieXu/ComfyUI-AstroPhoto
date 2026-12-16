"""Exercise multi-frame and multi-source data through the actual MCP preview tools."""

import asyncio
from uuid import uuid4

import numpy as np
from astropy.io import fits

from tests.integration.test_canvas_tuning_workflows import live, images


def test_sequence_identity_and_rggb(tmp_path):
    check_sequence_identity(tmp_path, count=3, bad_index=1, selected_index=2, indices=(0, 2))


def check_sequence_identity(tmp_path, *, count, bad_index, selected_index, indices):
    """Check frame identity and channel alignment before and after the source list changes."""
    directory = tmp_path / "in"
    directory.mkdir()
    values = np.array([[0.1, 0.2], [0.3, 0.4]], dtype="f4")
    for number in range(1, count + 1):
        fits.writeto(directory / f"Light_{number:04}.fit", np.tile(values, (4, 6)), fits.Header({"ROWORDER": "TOP-DOWN"}))
    (directory / "notes.txt").touch()
    (directory / f"Light_{bad_index + 1:04}.fit").write_bytes(b"bad")
    graph = {"1": dict(type="AstroPhotoFolderSource", inputs=dict(source=str(directory))),
             "12": dict(type="TestSplitPlanesBatch", inputs=dict(image=dict(node="1", port="folder_path")))}
    ports = ["red", "green_1", "green_2", "blue"]

    async def run():
        async with live(tmp_path, graph, {}, ports, binning=1) as (call, tab, writes, runtime):
            node = dict(canvas_id=tab, node_id=12)
            target = dict(**node, stretch="none")
            for index in indices:
                reply = await call("node_preview", **target, port="red", index=index)
                images(reply, 1)
                meta = reply.structured_content
                assert meta["count"] == count and meta["filename"] == f"Light_{index+1:04}.fit"
                if index == selected_index:
                    frame = meta["frame_id"]
                    version = meta["current"].split(":")[1]
            for options in ({}, {"index": bad_index}, {"index": count}, {"index": selected_index, "frame_id": frame}):
                reply = await call("node_preview", **target, port="red", **options)
                assert reply.is_error and not any(block.type == "image" for block in reply.content)
            for port, expected in zip(ports, values.flat, strict=True):
                reply = await call("node_preview", **target, port=port, frame_id=frame)
                pixels, = images(reply, 1)
                assert pixels.shape[:2] == (4, 6)
                np.testing.assert_allclose(pixels, 255 * expected, atol=1)
                assert reply.structured_content["current"] == f"{port}:{version}"
            fits.writeto(directory / "A.fit", np.ones((8, 12), dtype="f4"))
            moved = await call("node_preview", **target, port="blue", frame_id=frame)
            assert moved.structured_content["index"] == selected_index + 1
            (directory / f"Light_{selected_index + 1:04}.fit").unlink()
            assert (await call("node_preview", **target, port="blue", frame_id=frame)).is_error
            assert not writes and not runtime.storage.operations.recent()

    asyncio.run(run())


def test_rgb_role_changes_invalidate_dependent_best(tmp_path):
    graph = {}
    links = {}
    for index, name in enumerate(("red", "green", "blue"), 1):
        path = tmp_path / (name + ".fit")
        fits.writeto(path, np.full((8, 12), index / 10, dtype="f4"))
        graph[str(index)] = dict(type="AstroPhotoFileSource", inputs=dict(source=str(path)))
        links[name] = dict(node=str(index), port="file_path")
    graph["4"] = dict(type="TestMergeRGB", inputs=links)
    params = dict(sigma=1.5, strength=0.3)
    graph["12"] = dict(type="TestGaussianDenoise", inputs=dict(image=dict(node="4", port="result"), **params))

    async def run():
        async with live(tmp_path, graph, params, ["result"]) as (call, tab, writes, runtime):
            target = dict(canvas_id=tab, node_id=12, port="result", stretch="none")
            for red, blue in [("1", "3"), ("3", "1"), ("2", "2")]:
                links["red"]["node"], links["blue"]["node"] = red, blue
                baseline = await call("node_compare", **target)
                assert not images(baseline, 0) and baseline.structured_content["state"] == "baseline_required"
                reply = await call("node_preview", **target)
                pixels, = images(reply, 1)
                np.testing.assert_allclose(pixels[1, 1], np.array([int(red), 2, int(blue)]) * 25.5, atol=1)
            path = tmp_path / "other.fit"
            fits.writeto(path, np.ones((18, 12), dtype="f4"))
            graph["1"]["inputs"]["source"] = str(path)
            links["red"]["node"] = "1"
            assert (await call("node_preview", **target)).is_error
            assert not writes

    asyncio.run(run())


def test_skip_summary_does_not_hide_failure_count(tmp_path):
    folder = tmp_path / "frames"
    folder.mkdir()
    for n in range(12):
        (folder / f"{n:03}.fit").write_bytes(b"bad")
    good = folder / "last.fit"
    fits.writeto(good, np.full((8, 12), 0.1, dtype="f4"))
    graph = {
        "1": dict(type="AstroPhotoFolderSource", inputs=dict(source=str(folder))),
        "12": dict(type="TestMultiplyPixelsBatch", inputs=dict(image=dict(node="1", port="folder_path"), factor=2.)),
        "13": dict(type="TestAverage", inputs=dict(frames=dict(node="12", port="result"))),
    }

    async def run():
        async with live(tmp_path, graph, {"factor": 2.}, ["result"]) as (call, tab, writes, runtime):
            target = dict(canvas_id=tab, node_id=13, port="result", stretch="none")
            assert (await call("node_preview", **target)).is_error
            change = await call("node_update", canvas_id=tab, node_id=12, command_id=str(uuid4()), parameters={"on_error": "skip"})
            assert change.data["state"] == "completed"
            reply = await call("node_preview", **target)
            np.testing.assert_allclose(images(reply, 1)[0], 51, atol=1)
            meta = reply.structured_content
            assert (meta["total"], meta["succeeded"], meta["failed"], len(meta["failures"])) == (13, 1, 12, 10)
            good.unlink()
            assert (await call("node_preview", **target)).is_error

    asyncio.run(run())
