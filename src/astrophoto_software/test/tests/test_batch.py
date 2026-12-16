"""Exercise every derived folder operation and its publication boundary."""

from hashlib import sha256
import json
from pathlib import Path

import numpy as np
import pytest
from astropy.io import fits

from astrophoto.core.errors import StorageError
from .cases import BATCH


SINGLE_FRAME = ("TestLinearStretch", "TestStarAlignment", "TestBackgroundExtraction")


@pytest.mark.parametrize("count,name", [(1, name) for name in SINGLE_FRAME] + [(3, name) for name in BATCH])
def test_batch_parity(name, count, stars, sky, write, execute, tmp_path):
    check_batch_parity(name, count, stars, sky, write, execute, tmp_path)


def check_batch_parity(name, count, stars, sky, write, execute, tmp_path):
    """Compare each delivered frame against independent single-frame execution."""
    fixed = {}
    data = sky[:24, :24]
    if name == "TestStarAlignment":
        fixed["reference"] = write("ref.fit", stars)
        data = np.roll(stars, 4, axis=1)
    if name in ("TestColorBalance", "TestSaturation"):
        data = np.stack([data, data * 2, data * 3])
    folder = tmp_path / "input"
    original = {}
    for j in range(count):
        path = Path(write(f"input/{j:03}.fit", data * (1 + j / 100)))
        original[path] = sha256(path.read_bytes()).digest()
    (folder / "notes.txt").write_text("ignored")
    outputs = execute(name + "Batch", image=str(folder), **fixed)
    for dest in outputs:
        assert {p.name for p in Path(dest).iterdir()} == {p.name for p in original}
    for path, digest in original.items():
        single = execute(name, image=str(path), key="5", **fixed)
        for one, many in zip(single, outputs, strict=True):
            np.testing.assert_allclose(fits.getdata(Path(many) / path.name, memmap=False),
                                       fits.getdata(one, memmap=False), rtol=1e-6, atol=1e-6)
        assert sha256(path.read_bytes()).digest() == digest


def test_partial_failure_and_interrupted_publication(execute, write, sky, tmp_path, monkeypatch):
    from astrophoto_software.test.environment import TestEnvironment

    folder = tmp_path / "frames"
    folder.mkdir()

    def run(name="TestLinearStretchBatch", **kw):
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
    result, background = map(Path, run("TestBackgroundExtractionBatch"))
    previous = {p: p.read_bytes() for d in (result, background) for p in d.iterdir()}
    assert len(previous) == 2 and all(p.name == "01.fit" for p in previous)
    save = TestEnvironment.save
    attempts = []

    def fail_second(self, pixels, header, destination):
        attempts.append(Path(destination))
        if len(attempts) == 2:
            raise OSError("write fault")
        save(self, pixels, header, destination)

    def cancel():
        if attempts:
            raise StorageError("OPERATION_CANCELLED", "cancelled after first output")

    monkeypatch.setattr(TestEnvironment, "save", fail_second)
    for checkpoint, length in ((cancel, 1), (lambda: None, 2)):
        attempts.clear()
        with pytest.raises(StorageError):
            run("TestBackgroundExtractionBatch", checkpoint=checkpoint)
        assert len(attempts) == length
        assert not any(path.exists() for path in attempts)
        assert all(p.read_bytes() == old for p, old in previous.items())
