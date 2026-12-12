from pathlib import Path

import pytest

from astrophoto_software.siril.nodes import spcc


def references():
    return {key: ["Example " + key] for key in spcc.LISTS}


def mono_values():
    return {**spcc.DEFAULTS, "monosensor": "Example monosensor", "rfilter": "Example redfilter",
            "gfilter": "Example greenfilter", "bfilter": "Example bluefilter", "whiteref": "Example whiteref"}


def test_reference_output_and_missing_headers():
    log = "".join(f"log: Running command: spcc_list\n42: running command spcc_list\nlog: {heading}\nlog: Example {key}\n" for key, heading in spcc.LISTS.items())
    log += "log: Setting CWD to test\nlog: Script execution finished successfully.\n"
    assert spcc.parse_references(log) == references()
    with pytest.raises(spcc.errors.StorageError):
        spcc.parse_references(log.replace("log: Red Filters", "log: missing"))


def test_command_validates_selected_references_and_ignores_inactive_values():
    values = mono_values()
    command = spcc.spcc_arguments(values, references())
    assert '"-monosensor=Example monosensor"' in command
    assert "-catalog=gaia" in command
    assert "-narrowband" not in command
    assert "-narrowband" in spcc.spcc_arguments({**values, "narrowband": True}, references())
    spcc.spcc_arguments({**values, "rwl": float("nan")}, references())
    with pytest.raises(spcc.errors.StorageError):
        spcc.spcc_arguments({**values, "narrowband": True, "rwl": 701}, references())
    with pytest.raises(spcc.errors.StorageError):
        spcc.spcc_arguments({**values, "monosensor": "Other sensor"}, references())


def test_local_fallback_never_publishes(tmp_path, monkeypatch):
    class Scope:
        def output(self, *args):
            raise AssertionError("unexpected publication")
    class Results:
        def for_scope(self, _):
            return Scope()
    class Context:
        def __enter__(self):
            return tmp_path
        def __exit__(self, *_):
            pass
    class Runtime:
        node_results = Results()
    monkeypatch.setattr(spcc.locations, "resolve_input", lambda *_: (None, tmp_path / "source.fit"))
    monkeypatch.setattr(spcc, "script_target", lambda *_: (Path("siril"), lambda: None))
    monkeypatch.setattr(spcc, "prepare_result", lambda *_: Context())
    monkeypatch.setattr(spcc, "_references", lambda *_: references())
    monkeypatch.setattr(spcc, "run_script", lambda *args, **kwargs: f"log: {spcc.LOCAL_FALLBACK}\nlog: {spcc.SUCCESS}")
    with pytest.raises(spcc.errors.StorageError):
        spcc.calibrate(Runtime(), None, "source.fit", "scope", lambda: None, {**mono_values(), "catalog": "local"}, str(tmp_path))


def test_success_uses_explicit_sensor_and_catalog_before_publishing(tmp_path, monkeypatch):
    class Results:
        def for_scope(self, _):
            return object()
    class Context:
        def __enter__(self):
            return tmp_path
        def __exit__(self, *_):
            pass
    class Runtime:
        node_results = Results()
    seen = []
    monkeypatch.setattr(spcc.locations, "resolve_input", lambda *_: (None, tmp_path / "source.fit"))
    monkeypatch.setattr(spcc, "script_target", lambda *_: (Path("siril"), lambda: None))
    monkeypatch.setattr(spcc, "prepare_result", lambda *_: Context())
    monkeypatch.setattr(spcc, "_references", lambda *_: references())
    def run(_cli, _work, _script, commands, _checkpoint, **_kwargs):
        seen.extend(commands)
        return f"log: {spcc.SUCCESS}\n"
    monkeypatch.setattr(spcc, "run_script", run)
    monkeypatch.setattr(spcc, "publish_frame", lambda _scope, _work, output, _checkpoint: str(output))
    result = spcc.calibrate(Runtime(), None, "source.fit", "scope", lambda: None, mono_values())
    assert result.endswith("result.fit")
    assert "set photometry.is_mono=true" in seen
    assert any(command.startswith("set core.catalogue_gaia_photo=") for command in seen)
    assert seen.index("spcc_list whiteref") < next(i for i, command in enumerate(seen) if command.startswith("spcc "))
