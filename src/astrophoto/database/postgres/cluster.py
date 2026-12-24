"""Manage packaged PostgreSQL without using the distributor's lifecycle wrapper."""

import socket
from importlib.metadata import distribution
from pathlib import Path
from uuid import uuid4

import psutil
import psycopg
from psycopg import sql

from ...core.config.system import RuntimePostgresSettings
from ...core.filesystem.operations import write_atomic_bytes
from ...core.filesystem.paths import resolve_checked_path
from .credentials import Credentials
from .postmaster import Handle, inspect, run

TOOLS = ("postgres", "initdb", "pg_ctl", "pg_dump", "pg_restore")


def _select_candidate_port(host: str) -> int:
    """Choose an ephemeral port without reserving it during server startup."""
    with socket.socket() as candidate:
        candidate.bind((host, 0))
        return candidate.getsockname()[1]


def resolve_tools() -> dict[str, Path]:
    """Locate Windows tools without importing the vendor lifecycle wrapper.

    Raises:
        FileNotFoundError: A required program is absent or empty.
    """
    package = distribution("embedded-postgres")
    folder = Path(package.locate_file("embedded_postgres/pginstall/bin"))
    tools = {name: resolve_checked_path(folder / f"{name}.exe") for name in TOOLS}
    for path in tools.values():
        if not path.is_file() or not path.stat().st_size:
            raise FileNotFoundError(path.name)
    return tools


class Cluster:
    """Own a single PostgreSQL server under the caller's exclusive root lock."""

    def __init__(self, data: Path, logs: Path, settings: RuntimePostgresSettings):
        """Bind checked paths and resolve the packaged toolchain without launching it."""
        self.data = resolve_checked_path(data)
        self.logs = resolve_checked_path(logs)
        self.settings = settings
        self.tools = resolve_tools()
        self.handle: Handle | None = None

    def initialize(self, password: str) -> None:
        """Initialize an empty cluster without credentials in argv or the environment."""
        code = run(
            [
                self.tools["initdb"],
                "-D",
                self.data,
                "-U",
                "postgres",
                "--encoding=UTF8",
                f"--auth={self.settings.auth}",
                "--pwprompt",
            ],
            self.settings.startup_seconds,
            prompts=(password + "\n").encode() * 2,
        )
        if code:
            raise RuntimeError("PostgreSQL initialization failed")

    def status(self) -> Handle | None:
        """Return verified live process identity, never just a PID."""
        return inspect(self.data, self.tools["postgres"])

    def recover(self) -> None:
        """Retire a proven orphan under the lock before a fresh start."""
        if self.handle is not None:
            raise RuntimeError("Cluster already in use")
        self.handle = self.status()
        if self.handle:
            self.stop()

    def _launch(self, port: int, token: str) -> int:
        """Persist the launch token before invoking pg_ctl with explicit durability."""
        policy = self.settings
        options = (
            f"-h {policy.host} -p {port} -c cluster_name=ap_{token} -c max_connections={policy.max_connections} "
            f"-c fsync=on -c synchronous_commit=on -c password_encryption={policy.auth}"
        )
        write_atomic_bytes(resolve_checked_path(self.data.parent / "launch"), token.encode())
        log = resolve_checked_path(self.logs / "postgres.log")
        if log.exists() and log.stat().st_nlink != 1:
            raise ValueError("Shared PostgreSQL log")
        return run(
            [
                self.tools["pg_ctl"],
                "-D",
                self.data,
                "-w",
                "-t",
                str(policy.startup_seconds),
                "-l",
                log,
                "-o",
                options,
                "start",
            ],
            policy.startup_seconds,
        )

    def start(self) -> Handle:
        """Verify each candidate after binding and never connect to a competing server."""
        if self.handle or self.status():
            raise RuntimeError("Cluster already running")
        for _ in range(self.settings.port_attempts):
            port, token = _select_candidate_port(self.settings.host), uuid4().hex
            try:
                result = self._launch(port, token)
            finally:
                live = self.status()
                if live and live.token == token:
                    self.handle = live
            if self.handle is not None:
                if result or self.handle.port != port:
                    raise RuntimeError("PostgreSQL did not confirm startup")
                return self.handle
            if live or not result or (self.data / "postmaster.pid").exists():
                break
        raise RuntimeError("PostgreSQL failed to start")

    def stop(self) -> None:
        """Stop only the original process, checking the result even on timeout."""
        if self.handle is None:
            return
        live = self.status()
        if live is None and not (self.data / "postmaster.pid").exists() and not psutil.pid_exists(self.handle.pid):
            self.handle = None
            return
        if live != self.handle:
            raise RuntimeError("PostgreSQL ownership changed")
        timeout = self.settings.shutdown_seconds
        try:
            run([self.tools["pg_ctl"], "-D", self.data, "-w", "-t", str(timeout), "-m", "fast", "stop"], timeout)
        finally:
            if not (self.data / "postmaster.pid").exists() and not psutil.pid_exists(live.pid):
                self.handle = None
        if self.handle:
            raise RuntimeError("PostgreSQL shutdown unconfirmed")

    def connect(self, password: str, *, admin: bool = False, database: str | None = None) -> psycopg.Connection:
        """Require local SCRAM and verify the exact launch before returning a session."""
        live = self.handle
        if not live or self.status() != live:
            raise RuntimeError("PostgreSQL is not running")
        user = "postgres" if admin else "astrophoto"
        conn = psycopg.connect(
            host=self.settings.host,
            hostaddr=self.settings.host,
            port=live.port,
            user=user,
            dbname=database or user,
            password=password,
            connect_timeout=self.settings.connect_seconds,
            autocommit=True,
            require_auth=self.settings.auth,
            sslmode="disable",
            gssencmode="disable",
        )
        try:
            if conn.execute("SHOW cluster_name").fetchone() != (f"ap_{live.token}",):
                raise RuntimeError("Incorrect PostgreSQL instance")
        except BaseException:
            conn.close()
            raise
        return conn

    def bootstrap(self, credentials: Credentials) -> None:
        """Create a non-owner login without global privileges or public database access."""
        with self.connect(credentials.admin, admin=True) as conn:
            verifier = conn.pgconn.encrypt_password(credentials.application.encode(), b"astrophoto", self.settings.auth.encode("ascii"))
            conn.execute(sql.SQL("CREATE ROLE astrophoto LOGIN PASSWORD {}").format(verifier.decode()))
            conn.execute("CREATE DATABASE astrophoto")
            for database in ("postgres", "template1", "astrophoto"):
                conn.execute(sql.SQL("REVOKE ALL ON DATABASE {} FROM PUBLIC").format(sql.Identifier(database)))
            conn.execute("GRANT CONNECT ON DATABASE astrophoto TO astrophoto")
