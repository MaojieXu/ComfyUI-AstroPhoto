import pytest

from astrophoto_software.siril._dependencies import errors
from astrophoto_software.siril.nodes.green_reduction import SCNR_DIAGNOSTICS, green_reduction_command
from astrophoto_software.siril.processing import run_script


@pytest.mark.parametrize(("method", "amount", "preserve", "expected"), [
    ("average_neutral", 0.4, True, "rmgreen 0"),
    ("maximum_neutral", 0.4, False, "rmgreen -nopreserve 1"),
    ("maximum_mask", 1.0, True, "rmgreen 2 1"),
    ("additive_mask", 0.5, False, "rmgreen -nopreserve 3 0.5"),
])
def test_green_reduction_command(method, amount, preserve, expected):
    assert green_reduction_command(method, amount, preserve) == expected


def test_green_reduction_rejects_invalid_mask_strength():
    with pytest.raises(errors.StorageError):
        green_reduction_command("maximum_mask", 1.1, True)
    assert green_reduction_command("average_neutral", 1.1, True) == "rmgreen 0"


def test_only_expected_scnr_diagnostic_is_allowed(tmp_path, monkeypatch):
    monkeypatch.setattr("astrophoto_software.siril.processing.run_cli", lambda *_args, **_kwargs: SCNR_DIAGNOSTICS[0])
    run_script(tmp_path / "siril", tmp_path, tmp_path, ("rmgreen 2 1",), lambda: None,
               expected_diagnostics=SCNR_DIAGNOSTICS)
    (tmp_path / "siril.config").unlink()
    monkeypatch.setattr("astrophoto_software.siril.processing.run_cli", lambda *_args, **_kwargs: SCNR_DIAGNOSTICS[0] + "\nerror: different failure")
    with pytest.raises(errors.StorageError):
        run_script(tmp_path / "siril", tmp_path, tmp_path, ("rmgreen 2 1",), lambda: None,
                   expected_diagnostics=SCNR_DIAGNOSTICS)
