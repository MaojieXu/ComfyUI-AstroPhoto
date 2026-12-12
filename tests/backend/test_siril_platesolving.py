from threading import Event
from types import SimpleNamespace
from uuid import uuid4

import numpy as np
import pytest
from astropy.io import fits
from astropy.wcs import WCS

from astrophoto.storage.node_results import NodeResultStore
from astrophoto_software.siril.nodes import platesolving
from astrophoto_software.siril._dependencies import errors


def wcs_header():
    wcs = WCS(naxis=2)
    wcs.wcs.crpix = [16, 16]
    wcs.wcs.cdelt = [-.001, .001]
    wcs.wcs.crval = [10, 30]
    wcs.wcs.ctype = ["RA---TAN", "DEC--TAN"]
    return wcs.to_header()


def test_commands_preserve_optional_zero_and_ignore_inactive_blind_values():
    command = platesolving.solve_command(batch=True, coordinates="10,30", focal="500", pixel_size="4", radius="0")
    assert command == "seqplatesolve source_ 10,30 -focal=500 -pixelsize=4 -radius=0 -noreg"
    command = platesolving.solve_command(solver="local_asnet", coordinates="bad", focal="bad", pixel_size="bad",
                                         blind_position=True, blind_resolution=True)
    assert command == "platesolve -noflip -localasnet -blindpos -blindres"
    assert "-blindpos" not in platesolving.solve_command(solver="siril", blind_position=True)
    with pytest.raises(errors.StorageError):
        platesolving.solve_command(coordinates="400,30")


def test_sequence_evidence_rejects_conflicts_and_old_wcs_force():
    names = ["source_00001.fit", "source_00002.fit"]
    log = ("log: Image 1 already platesolved, skipping\n"
           "log: Image source_00002.fit platesolved and updated\n"
           "log: 2 images successfully platesolved out of 2 included\n")
    assert platesolving.sequence_evidence(log, names, force=False) == {
        names[0]: "skipped", names[1]: "updated"}
    for bad in (log, log + "log: Image source_00002.fit did not solve\n"):
        with pytest.raises(errors.StorageError):
            platesolving.sequence_evidence(bad, names, force=True)
    with pytest.raises(errors.StorageError):
        platesolving.sequence_evidence(log + "log: Image source_00002.fit did not solve\n", names, force=False)
    with pytest.raises(errors.StorageError):
        platesolving.sequence_evidence("Local Gaia catalog is unavailable", names, force=False)


def test_missing_astrometry_configuration_is_reported(monkeypatch):
    monkeypatch.delenv("ASTROPHOTO_SIRIL_ASTROMETRY", raising=False)
    with pytest.raises(errors.StorageError):
        platesolving._settings("local_asnet")


@pytest.mark.skipif(platesolving.os.name != "nt", reason="Windows-specific Siril shell script risk")
def test_windows_local_astrometry_is_rejected_before_launch(tmp_path, monkeypatch):
    monkeypatch.setenv("ASTROPHOTO_SIRIL_ASTROMETRY", str(tmp_path))
    with pytest.raises(errors.StorageError, match="unavailable on Windows"):
        platesolving._settings("local_asnet")


def test_sequence_external_solver_uses_managed_process_tree(tmp_path, monkeypatch):
    seen = {}
    def fake_cli(*_args, **kwargs):
        seen.update(kwargs)
        return ""
    monkeypatch.setattr(platesolving, "run_cli", fake_cli)
    platesolving._sequence_log("siril", tmp_path, ("seqplatesolve source_ -localasnet",), lambda: None,
                               manage_process_tree=True)
    assert seen["manage_process_tree"] is True


def test_batch_force_requires_current_solve_evidence_not_preexisting_wcs(tmp_path, monkeypatch):
    source = tmp_path / "input"
    source.mkdir()
    for index in (1, 2):
        fits.writeto(source / f"{index}.fit", np.full((32, 32), index, dtype=np.float32), wcs_header())
    runtime = SimpleNamespace(node_results=NodeResultStore(tmp_path), closing=Event())
    monkeypatch.setattr(platesolving, "script_target", lambda *_: ("siril", lambda: None))

    def fake_log(_cli, _work, _commands, _checkpoint):
        return ("log: Image source_00001.fit platesolved and updated\n"
                "log: Image 2: no stars found\n"
                "log: 1 images successfully platesolved out of 2 included\n")

    monkeypatch.setattr(platesolving, "_sequence_log", fake_log)
    output, report = platesolving.solve_batch(runtime, None, str(source), str(uuid4()), lambda: None, force=True)
    assert report == {"total": 2, "failed": 1}
    assert [file.name for file in output.glob("*.fit")] == ["solved_00001.fit"]
