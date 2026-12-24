"""Create isolated roots that child processes can access under LOCALAPPDATA."""

import os
import shutil
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4


@contextmanager
def local_appdata_root() -> Iterator[Path]:
    """Yield a per-test work directory and restore LOCALAPPDATA afterward."""
    base = Path(os.environ["LOCALAPPDATA"]).resolve(strict=True)
    root = base / f"astrophoto-test-{uuid4().hex}"
    root.mkdir()
    created = root.lstat()
    work = root / "work"
    work.mkdir()
    previous = os.environ.get("LOCALAPPDATA")
    os.environ["LOCALAPPDATA"] = str(root)
    try:
        yield work
    finally:
        try:
            if root.resolve(strict=True) != root or not os.path.samestat(created, root.lstat()):
                raise AssertionError("Test directory changed identity")
            if list(root.rglob("postmaster.pid")):
                raise AssertionError(f"PostgreSQL may still be running in {root}")
            shutil.rmtree(root)
        finally:
            if previous is None:
                os.environ.pop("LOCALAPPDATA", None)
            else:
                os.environ["LOCALAPPDATA"] = previous
