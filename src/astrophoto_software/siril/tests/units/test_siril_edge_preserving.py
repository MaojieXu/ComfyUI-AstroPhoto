from pathlib import Path

import numpy as np
import pytest
from astropy.io import fits

from astrophoto_software.siril.nodes import edge_preserving
from astrophoto_software.siril._dependencies import errors


def test_epf_command_validates_and_quotes_guidance():
    assert edge_preserving.epf_command() == "epf -d=0 -si=11 -ss=11 -mod=1"
    cmd = edge_preserving.epf_command("guided", guide=Path("C:/images/guide image.fit"))
    assert "-guided" in cmd and "-ss=" not in cmd and '"-guideimage=C:/images/guide image.fit"' in cmd
    for kwargs in ({"diameter": 21}, {"diameter": -1}, {"intensity": 0}, {"spatial": 33},
                   {"modulation": 0}, {"mode": "bilateral", "guide": "a.fit"}):
        with pytest.raises(errors.StorageError):
            edge_preserving.epf_command(**kwargs)


def test_guide_dimensions_and_mono_rgb_crash_are_checked(tmp_path):
    mono, rgb, wrong = (tmp_path / name for name in ("mono.fit", "rgb.fit", "wrong.fit"))
    fits.writeto(mono, np.zeros((16, 16), dtype=np.float32))
    fits.writeto(rgb, np.zeros((3, 16, 16), dtype=np.float32))
    fits.writeto(wrong, np.zeros((8, 16), dtype=np.float32))
    edge_preserving.inspect_inputs(rgb, mono, "guided")
    edge_preserving.inspect_inputs(mono, mono, "guided")
    for source, guide, mode in ((mono, rgb, "guided"), (mono, wrong, "guided"), (rgb, mono, "bilateral")):
        with pytest.raises(errors.StorageError):
            edge_preserving.inspect_inputs(source, guide, mode)


def test_bilateral_ignores_preserved_guide_connection(tmp_path, monkeypatch):
    from threading import Event
    from types import SimpleNamespace
    from uuid import uuid4
    from astrophoto.storage.node_results import NodeResultStore

    source = tmp_path / "source.fit"
    fits.writeto(source, np.zeros((16, 16), dtype=np.float32))
    runtime = SimpleNamespace(node_results=NodeResultStore(tmp_path), closing=Event())
    monkeypatch.setattr(edge_preserving.locations, "resolve_input", lambda _runtime, value: (None, Path(value)))
    monkeypatch.setattr(edge_preserving, "script_target", lambda *_args: ("siril", lambda: None))
    commands = []
    def runner(_cli, work, _scripts, lines, _checkpoint, **_kwargs):
        commands.extend(lines)
        fits.writeto(work / "result.fit", np.zeros((16, 16), dtype=np.float32))
    monkeypatch.setattr(edge_preserving, "run_script", runner)
    edge_preserving.filter_image(runtime, None, str(source), str(tmp_path / "unavailable-guide.fit"),
                                 str(uuid4()), lambda: None, mode="bilateral")
    assert not any("guideimage" in line for line in commands)
