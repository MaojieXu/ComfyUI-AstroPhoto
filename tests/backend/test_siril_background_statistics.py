from pathlib import Path

import pytest

from astrophoto_software.siril.nodes import background_statistics as stats


def test_parse_rgb_and_single_channel_outputs():
    def log(channels):
        return "".join(f"log: Background {kind} (channel: #{channel}): 123 (1.234e-001)\n"
                       for kind in ("value", "noise value") for channel in range(channels))
    assert stats.parse_statistics(log(1), 1) == (0.1234, None, None, 0.1234, None, None)
    assert stats.parse_statistics(log(3), 3) == (0.1234,) * 6
    with pytest.raises(stats.errors.StorageError):
        stats.parse_statistics(log(1), 3)
    with pytest.raises(stats.errors.StorageError):
        stats.parse_statistics(log(1).replace("1.234e-001", "nan"), 1)


def test_real_siril_mono_and_rgb_statistics(tmp_path):
    import numpy as np
    from astropy.io import fits

    cli = Path("C:/Program Files/Siril/bin/siril-cli.exe")
    if not cli.is_file():
        pytest.skip("Siril 1.4.5 CLI is not installed")
    source = np.random.default_rng(1).normal(0.2, 0.02, (64, 64)).astype(np.float32)
    for name, data, channels in (("mono", source, 1), ("rgb", np.stack((source, source + 0.1, source + 0.2)), 3)):
        work = tmp_path / name
        work.mkdir()
        fits.writeto(work / "source.fit", data)
        before = (work / "source.fit").read_bytes()
        log = stats.run_script(cli, work, work, ("load source.fit", "bg", "bgnoise"), lambda: None)
        output = stats.parse_statistics(log, channels)
        assert output[0] == pytest.approx(0.2, abs=0.005)
        assert output[3] == pytest.approx(0.02, abs=0.005)
        if channels == 3:
            assert output[1] == pytest.approx(0.3, abs=0.005)
            assert output[2] == pytest.approx(0.4, abs=0.005)
        else:
            assert output[1:3] == (None, None) and output[4:] == (None, None)
        assert (work / "source.fit").read_bytes() == before
