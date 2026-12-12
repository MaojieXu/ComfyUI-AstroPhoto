from pathlib import Path

import pytest

from astrophoto.core.errors import StorageError
from astrophoto_software.siril import processing


def test_run_script_raises_a_bounded_message_and_keeps_the_log_out_of_it(monkeypatch, tmp_path):
    log = "\n".join([f"log: frame {index}" for index in range(200)] + ["log: ERROR: C:/Users/Alice/private.fit"])
    monkeypatch.setattr(processing, "run_cli", lambda *args, **kwargs: log)
    with pytest.raises(StorageError) as caught:
        processing.run_script(Path("siril-cli"), tmp_path, tmp_path, ("load input.fit", "denoise"), lambda: None)
    message = str(caught.value)
    assert len(message) <= 200
    assert "C:/Users/Alice" not in message
    assert "\n" not in message
    assert caught.value.code == "SIRIL_RUN_FAILED"
    assert caught.value.details["run_id"]
