"""Create isolated roots that child processes can access under LOCALAPPDATA."""

import os
import shutil
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4


@contextmanager
def open_isolated_appdata_root() -> Iterator[Path]:
    """Yield a per-test work directory and restore LOCALAPPDATA afterward.

    Yields:
        Writable work directory owned by the temporary LOCALAPPDATA root.
    """
    local_appdata_base_path = Path(os.environ["LOCALAPPDATA"]).resolve(strict=True)
    isolated_appdata_root = local_appdata_base_path / f"astrophoto-test-{uuid4().hex}"
    isolated_appdata_root.mkdir()
    created_root_stat_result = isolated_appdata_root.lstat()
    working_data_directory = isolated_appdata_root / "work"
    working_data_directory.mkdir()
    previous_localappdata_value = os.environ.get("LOCALAPPDATA")
    os.environ["LOCALAPPDATA"] = str(isolated_appdata_root)
    try:
        yield working_data_directory
    finally:
        try:
            if isolated_appdata_root.resolve(strict=True) != isolated_appdata_root or not os.path.samestat(
                created_root_stat_result,
                isolated_appdata_root.lstat(),
            ):
                raise AssertionError("Test directory changed identity")
            if list(isolated_appdata_root.rglob("postmaster.pid")):
                raise AssertionError(
                    f"PostgreSQL may still be running in {isolated_appdata_root}"
                )
            shutil.rmtree(isolated_appdata_root)
        finally:
            if previous_localappdata_value is None:
                os.environ.pop("LOCALAPPDATA", None)
            else:
                os.environ["LOCALAPPDATA"] = previous_localappdata_value
