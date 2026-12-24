"""Process ownership checks for PostgreSQL launched under a library lock."""

import os
import subprocess
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID

import psutil

from ...core.filesystem.paths import resolve_checked_path
from .credentials import directory_id


@dataclass(frozen=True, slots=True)
class Handle:
    """Capture identities that must still agree before shutdown."""

    pid: int
    created: float
    directory: tuple[int, int]
    port: int
    token: str


def run(command: list[str | Path], timeout: int, *, prompts: bytes | None = None) -> int:
    """Run packaged executables directly, ignoring inherited libpq settings."""
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("PG")}
    if prompts:
        # PostgreSQL's Windows simple_prompt selects redirected stdin in this mode.
        env["OSTYPE"] = "msys"
    child = subprocess.run(
        command,
        input=prompts,
        stdin=None if prompts else subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=subprocess.CREATE_NO_WINDOW,
        timeout=timeout + 5,
        env=env,
    )
    return child.returncode


def inspect(data: Path, executable: Path) -> Handle | None:
    """Match the live process against the PID file and our per-launch token."""
    pid_file = resolve_checked_path(data / "postmaster.pid")
    try:
        lines = pid_file.read_bytes().splitlines()
    except FileNotFoundError:
        return None
    if len(lines) < 4 or int(lines[0]) <= 0:
        raise ValueError("Incomplete postmaster identity")
    pid, started, port = int(lines[0]), int(lines[2]), int(lines[3])
    try:
        process = psutil.Process(pid)
        created = process.create_time()
        args = process.cmdline()
        binary = Path(process.exe())
    except psutil.NoSuchProcess:
        return None  # PostgreSQL checks stale PID files itself.
    marker = resolve_checked_path(data.parent / "launch")
    token = UUID(marker.read_text(encoding="ascii")).hex
    if binary != executable or abs(created - started) > 5 or f"cluster_name=ap_{token}" not in args:
        raise ValueError("Unrecognized PostgreSQL process")
    if "-D" not in args or args.index("-D") + 1 >= len(args) or Path(args[args.index("-D") + 1]) != data:
        raise ValueError("Unexpected PostgreSQL data directory")
    return Handle(pid, created, directory_id(data), port, token)
