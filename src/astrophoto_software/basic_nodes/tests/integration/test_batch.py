"""Exercise folder operations and their publication boundaries."""

import json
from pathlib import Path

import pytest

from astrophoto.core.errors import StorageError
from ..cases import BATCH, SINGLE_FRAME
from ..checks import check_batch_parity


@pytest.mark.parametrize("count,name", [(1, name) for name in SINGLE_FRAME] + [(3, name) for name in BATCH])
def test_batch_parity(name, count, stars, sky, write, execute, tmp_path):
    check_batch_parity(name, count, stars, sky, write, execute, tmp_path)


def test_partial_failure_and_interrupted_publication(execute, write, sky, tmp_path, monkeypatch):
    from astrophoto_software.basic_nodes.environment import BasicNodesEnvironment

    folder = tmp_path / "frames"
    folder.mkdir()

    def run(name="AstroPhotoLinearStretchBatch", **kw):
        return execute(name, image=str(folder), **kw)

    with pytest.raises(StorageError):
        run()
    (folder / "ignore.txt").touch()
    with pytest.raises(StorageError):
        run()
    bad = folder / "10.fit"
    bad.write_bytes(b"bad")
    with pytest.raises(StorageError, match="10.fit"):
        run(on_error="skip")
    write("frames/01.fit", sky)
    with pytest.raises(StorageError, match="10.fit"):
        run()
    result, = map(Path, run(on_error="skip"))
    report = json.loads((result.parent / "failures.json").read_text())
    assert [f["filename"] for f in report["failures"]] == ["10.fit"]
    bad.unlink()
    result, background = map(Path, run("AstroPhotoBackgroundExtractionBatch"))
    previous = {p: p.read_bytes() for d in (result, background) for p in d.iterdir()}
    assert len(previous) == 2 and all(p.name == "01.fit" for p in previous)
    save = BasicNodesEnvironment.save
    attempts = []

    def fail_second(self, pixels, header, destination):
        attempts.append(Path(destination))
        if len(attempts) == 2:
            raise OSError("write fault")
        save(self, pixels, header, destination)

    def cancel():
        if attempts:
            raise StorageError("OPERATION_CANCELLED", "cancelled after first output")

    monkeypatch.setattr(BasicNodesEnvironment, "save", fail_second)
    for checkpoint, length in ((cancel, 1), (lambda: None, 2)):
        attempts.clear()
        with pytest.raises(StorageError):
            run("AstroPhotoBackgroundExtractionBatch", checkpoint=checkpoint)
        assert len(attempts) == length
        assert not any(path.exists() for path in attempts)
        assert all(p.read_bytes() == old for p, old in previous.items())
