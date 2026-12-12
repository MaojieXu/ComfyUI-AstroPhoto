from uuid import uuid4
from threading import Event
from types import SimpleNamespace
import json

import numpy as np
import pytest
from astropy.io import fits

from astrophoto.core.errors import StorageError
from astrophoto.storage.node_results import NodeResultStore
from astrophoto_software.siril import batch
from astrophoto_software.siril.nodes import background, bad_pixels, merge_cfa, split_cfa
from astrophoto_software.siril.frame_identity import MANIFEST, group_planes, read_manifest, write_manifest


def test_four_branches_match_identity_and_detect_missing_members(tmp_path):
    frame_id, missing_id = str(uuid4()), str(uuid4())
    folders = []
    for i in range(4):
        folder = tmp_path / str(i)
        folder.mkdir()
        (folder / "one.fit").write_bytes(f"plane-{i}".encode())
        entries = [("one.fit", frame_id, f"CFA{i}")]
        if i < 3:
            (folder / "two.fit").write_bytes(f"missing-{i}".encode())
            entries.append(("two.fit", missing_id, f"CFA{i}"))
        write_manifest(folder, entries)
        folders.append(folder)
    groups = group_planes(folders)
    assert set(groups[frame_id]) == {"CFA0", "CFA1", "CFA2", "CFA3"}
    assert set(groups[missing_id]) == {"CFA0", "CFA1", "CFA2"}
    with pytest.raises(StorageError):
        group_planes([folders[1], folders[0], *folders[2:]])


def test_manifest_rejects_replaced_extra_and_unsafe_files(tmp_path):
    file = tmp_path / "one.fit"
    file.write_bytes(b"before")
    write_manifest(tmp_path, [(file.name, str(uuid4()), "CFA0")])
    assert read_manifest(tmp_path)
    file.write_bytes(b"after")
    with pytest.raises(StorageError):
        read_manifest(tmp_path, required=True)
    file.write_bytes(b"before")
    (tmp_path / "extra.fit").write_bytes(b"extra")
    with pytest.raises(StorageError):
        read_manifest(tmp_path, required=True)
    (tmp_path / MANIFEST).write_text(json.dumps({"version": 1, "frames": [{
        "file": "../outside.fit", "frame_id": str(uuid4()), "branch": "CFA0", "sha256": "0" * 64,
    }]}), encoding="utf-8")
    with pytest.raises(StorageError):
        read_manifest(tmp_path, required=True)


def test_reconstruct_folders_publishes_only_complete_verified_groups(tmp_path, monkeypatch):
    first, incomplete = str(uuid4()), str(uuid4())
    folders = []
    for branch in range(4):
        folder = tmp_path / f"plane{branch}"
        folder.mkdir()
        names = [("one.fit", first, f"CFA{branch}")]
        fits.writeto(folder / "one.fit", np.ones((4, 5), dtype=np.float32))
        if branch < 3:
            fits.writeto(folder / "two.fit", np.ones((4, 5), dtype=np.float32))
            names.append(("two.fit", incomplete, f"CFA{branch}"))
        write_manifest(folder, names)
        folders.append(str(folder))
    runtime = SimpleNamespace(node_results=NodeResultStore(tmp_path), closing=Event())
    monkeypatch.setattr(merge_cfa, "script_target", lambda *_: ("siril", lambda: None))

    def run(_cli, staged, _work, commands, _checkpoint, **_options):
        assert commands[-1] == "seqmerge_cfa plane0_ plane1_ plane2_ plane3_ RGGB"
        header = fits.Header()
        header["BAYERPAT"] = "RGGB"
        fits.writeto(staged / "mCFA_plane0_00001.fit", np.ones((8, 10), dtype=np.float32), header)

    monkeypatch.setattr(merge_cfa, "run_script", run)
    output, report = merge_cfa.reconstruct_folders(runtime, None, folders, str(uuid4()), "RGGB", lambda: None)
    assert report == {"total": 2, "failed": 1}
    assert [path.name for path in output.glob("*.fit")] == [f"{first}.fit"]


def test_reconstruct_folders_binds_copied_planes_to_their_verified_digest(tmp_path, monkeypatch):
    frame_id = str(uuid4())
    folders = []
    for branch in range(4):
        folder = tmp_path / f"plane{branch}"
        folder.mkdir()
        fits.writeto(folder / "one.fit", np.ones((4, 5), dtype=np.float32))
        write_manifest(folder, [("one.fit", frame_id, f"CFA{branch}")])
        folders.append(str(folder))
    runtime = SimpleNamespace(node_results=NodeResultStore(tmp_path), closing=Event())
    monkeypatch.setattr(merge_cfa, "script_target", lambda *_: ("siril", lambda: None))
    layout = merge_cfa.plane_layout
    replaced = []

    def replace_one_plane(path, label):
        result = layout(path, label)
        if label == "CFA1" and not replaced:
            # The same-size replacement keeps the layout valid but changes the frame identity.
            replaced.append(True)
            fits.writeto(tmp_path / "plane1" / "one.fit", np.full((4, 5), 7, dtype=np.float32), overwrite=True)
        return result

    monkeypatch.setattr(merge_cfa, "plane_layout", replace_one_plane)
    monkeypatch.setattr(merge_cfa, "run_script", lambda *_args, **_options: pytest.fail(
        "a plane that no longer matches its verified digest must not reach Siril"))
    with pytest.raises(StorageError) as changed:
        merge_cfa.reconstruct_folders(runtime, None, folders, str(uuid4()), "RGGB", lambda: None)
    assert replaced and changed.value.code == "SIRIL_FRAME_INVALID"


def test_split_batch_records_same_ids_for_all_four_planes(tmp_path, monkeypatch):
    source = tmp_path / "input"
    source.mkdir()
    for index in (1, 2):
        header = fits.Header()
        header["BAYERPAT"] = "RGGB"
        fits.writeto(source / f"input{index}.fit", np.ones((8, 10), dtype=np.float32), header)
    runtime = SimpleNamespace(node_results=NodeResultStore(tmp_path), closing=Event())
    monkeypatch.setattr(batch, "script_target", lambda *_: ("siril", lambda: None))

    def run(_cli, staged, _work, _commands, _checkpoint, **_options):
        for original in staged.glob("source_*.fit"):
            for number in range(4):
                fits.writeto(staged / f"CFA{number}_{original.name}", np.ones((4, 5), dtype=np.float32))

    original = batch.process_batch
    monkeypatch.setattr(batch, "process_batch", lambda *args, **kwargs: original(*args, runner=run, **kwargs))
    outputs, report = split_cfa.split_folder(runtime, None, str(source), str(uuid4()), lambda: None)
    assert report == {"total": 2, "failed": 0}
    groups = group_planes(outputs)
    assert len(groups) == 2
    assert all(len(group) == 4 for group in groups.values())


def test_reconstruct_retries_failed_sequence_and_keeps_verified_frame(tmp_path, monkeypatch):
    identities = [str(uuid4()), str(uuid4())]
    folders = []
    for branch in range(4):
        folder = tmp_path / f"branch{branch}"
        folder.mkdir()
        for index in range(2):
            fits.writeto(folder / f"{index}.fit", np.full((4, 5), index, dtype=np.float32))
        write_manifest(folder, [(f"{i}.fit", identities[i], f"CFA{branch}") for i in range(2)])
        folders.append(folder)
    runtime = SimpleNamespace(node_results=NodeResultStore(tmp_path), closing=Event())
    monkeypatch.setattr(merge_cfa, "script_target", lambda *_: ("siril", lambda: None))

    def run(_cli, staged, _work, _commands, _checkpoint, **_options):
        sources = list(staged.glob("plane0_*.fit"))
        if len(sources) != 1 or fits.getdata(sources[0])[0, 0] == 1:
            raise StorageError("SIRIL_RUN_FAILED")
        header = fits.Header()
        header["BAYERPAT"] = "RGGB"
        fits.writeto(staged / "mCFA_plane0_00001.fit", np.zeros((8, 10), dtype=np.float32), header)

    monkeypatch.setattr(merge_cfa, "run_script", run)
    output, report = merge_cfa.reconstruct_folders(runtime, None, folders, str(uuid4()), "RGGB", lambda: None)
    assert report == {"total": 2, "failed": 1}
    assert [item.name for item in output.glob("*.fit")] == [f"{identities[0]}.fit"]


def test_batch_propagates_only_verified_successes_after_reordering(tmp_path, monkeypatch):
    source = tmp_path / "identified"
    source.mkdir()
    ids = [str(uuid4()) for _ in range(3)]
    for index in range(3):
        fits.writeto(source / f"{index}.fit", np.full((4, 5), index, dtype=np.float32))
    write_manifest(source, [(f"{i}.fit", ids[i], "CFA2") for i in range(3)])
    runtime = SimpleNamespace(node_results=NodeResultStore(tmp_path), closing=Event())
    monkeypatch.setattr(batch, "script_target", lambda *_: ("siril", lambda: None))

    def run(_cli, staged, _work, _commands, _checkpoint, **_options):
        frames = list(staged.glob("source_*.fit"))
        if len(frames) != 1 or fits.getdata(frames[0])[0, 0] == 1:
            raise StorageError("SIRIL_RUN_FAILED")
        fits.writeto(staged / f"done_{frames[0].name}", fits.getdata(frames[0]) + 10)

    # Reverse input order to ensure temporary indices cannot be mistaken for IDs.
    frames = [source / f"{i}.fit" for i in (2, 1, 0)]
    (folder,), report = batch.process_batch(runtime, None, source, str(uuid4()), lambda: None,
        "operation", (("folder_result", "done_"),), frames=frames, runner=run,
        sequence_name="source_", propagate_cfa_identity=True)
    records = read_manifest(folder, required=True)
    assert report == {"total": 3, "failed": 1}
    assert {row["frame_id"] for row in records.values()} == {ids[0], ids[2]}
    assert all(row["branch"] == "CFA2" for row in records.values())
    for row in records.values():
        assert fits.getdata(folder / row["file"])[0, 0] == 10 + ids.index(row["frame_id"])


def test_batch_does_not_propagate_without_explicit_opt_in_and_rejects_changed_source(tmp_path, monkeypatch):
    source = tmp_path / "identified"
    source.mkdir()
    file = source / "one.fit"
    fits.writeto(file, np.ones((4, 5), dtype=np.float32))
    write_manifest(source, [(file.name, str(uuid4()), "CFA0")])
    runtime = SimpleNamespace(node_results=NodeResultStore(tmp_path), closing=Event())
    monkeypatch.setattr(batch, "script_target", lambda *_: ("siril", lambda: None))

    def run(_cli, staged, _work, _commands, _checkpoint, **_options):
        fits.writeto(staged / "done_source_00001.fit", np.ones((4, 5), dtype=np.float32))

    (folder,), _ = batch.process_batch(runtime, None, source, str(uuid4()), lambda: None,
        "operation", (("folder_result", "done_"),), frames=[file], runner=run, sequence_name="source_")
    assert read_manifest(folder) is None
    with pytest.raises(ValueError):
        batch.process_batch(runtime, None, source, str(uuid4()), lambda: None,
            "operation", (("folder_result", "done_"),), runner=run, propagate_cfa_identity=True)

    def modify_during_processing(_cli, staged, _work, _commands, _checkpoint, **_options):
        run(_cli, staged, _work, _commands, _checkpoint, **_options)
        file.write_bytes(b"changed while running")

    with pytest.raises(StorageError):
        batch.process_batch(runtime, None, source, str(uuid4()), lambda: None,
            "operation", (("folder_result", "done_"),), frames=[file], runner=modify_during_processing,
            sequence_name="source_", propagate_cfa_identity=True)
    fits.writeto(file, np.ones((4, 5), dtype=np.float32), overwrite=True)
    file.write_bytes(b"changed")
    with pytest.raises(StorageError):
        batch.process_batch(runtime, None, source, str(uuid4()), lambda: None,
            "operation", (("folder_result", "done_"),), frames=[file], runner=run, propagate_cfa_identity=True)


def test_safe_consumers_opt_in_only_for_identified_mono_planes(tmp_path, monkeypatch):
    source = tmp_path / "input"
    source.mkdir()
    plane = source / "one.fit"
    fits.writeto(plane, np.ones((4, 5), dtype=np.float32))
    calls = []

    def fake_batch(*args, **kwargs):
        calls.append(kwargs)
        return (source,), {"total": 1, "failed": 0}

    monkeypatch.setattr(batch, "process_batch", fake_batch)
    _, report = bad_pixels.repair_pixels(None, None, str(source), str(uuid4()), True, lambda: None,
                                         image_type="Normal", cold_sigma=3, hot_sigma=3)
    assert report == {"total": 1, "failed": 0}
    assert calls[-1]["frames"] is None
    assert calls[-1]["propagate_cfa_identity"] is False
    write_manifest(source, [(plane.name, str(uuid4()), "CFA0")])
    bad_pixels.repair_pixels(None, None, str(source), str(uuid4()), True, lambda: None,
                             image_type="Normal", cold_sigma=3, hot_sigma=3)
    assert calls[-1]["propagate_cfa_identity"] is True
    assert calls[-1]["frames"] == [plane]
    with pytest.raises(StorageError):
        bad_pixels.repair_pixels(None, None, str(source), str(uuid4()), True, lambda: None,
                                 image_type="CFA", cold_sigma=3, hot_sigma=3)
    background.extract_background(None, None, "", str(source), str(uuid4()), lambda: None,
                                  model="Polynomial", degree=1, samples=4, tolerance=1,
                                  smooth=0.5, dither=False)
    assert calls[-1]["propagate_cfa_identity"] is True


def test_staged_plane_must_still_match_its_verified_digest(tmp_path):
    from astrophoto_software.siril.frame_identity import Plane, copy_verified, digest

    source = tmp_path / "plane.fit"
    source.write_bytes(b"first frame bytes")
    plane = Plane(source, digest(source))
    target = tmp_path / "staged.fit"

    copy_verified(plane, target, lambda: None)
    assert target.read_bytes() == b"first frame bytes"

    source.write_bytes(b"second frame bytes")
    replaced = tmp_path / "replaced.fit"
    with pytest.raises(StorageError) as caught:
        copy_verified(plane, replaced, lambda: None)
    assert caught.value.code == "SIRIL_FRAME_INVALID"
    assert not replaced.exists()
