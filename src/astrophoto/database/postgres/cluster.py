"""Manage packaged PostgreSQL without using the distributor's lifecycle wrapper."""

import socket
import stat
from pathlib import Path
from uuid import uuid4

import psutil
import psycopg
from psycopg import sql

from ...core.config.system import RuntimePostgresSettings
from ...core.filesystem.operations import write_atomic_bytes
from ...core.filesystem.paths import resolve_checked_path
from .credentials import PostgresCredentialRecord
from .platform import resolve_postgres_tools
from .processes import PostgresProcessRecord, inspect_postgres_process, run_postgres_command


def _select_postgres_listener_port(postgres_listener_host: str) -> int:
    """Choose an ephemeral PostgreSQL port without reserving it during startup.

    Args:
        postgres_listener_host: Loopback host used for the candidate bind.

    Returns:
        An ephemeral TCP listener port on the requested host.
    """
    with socket.socket() as port_probe_socket:
        port_probe_socket.bind((postgres_listener_host, 0))
        return int(port_probe_socket.getsockname()[1])


class PostgresServerController:
    """Own a single PostgreSQL server under the caller's exclusive root lock."""

    def __init__(
        self,
        postgres_data_directory: Path,
        postgres_log_directory: Path,
        postgres_runtime_settings: RuntimePostgresSettings,
    ):
        """Bind checked paths and resolve the packaged toolchain without launching it.

        Args:
            postgres_data_directory: PostgreSQL cluster data directory.
            postgres_log_directory: Directory receiving PostgreSQL server logs.
            postgres_runtime_settings: Startup, connection and authentication limits.
        """
        self.postgres_data_directory = resolve_checked_path(postgres_data_directory)
        self.postgres_log_directory = resolve_checked_path(postgres_log_directory)
        self.postgres_runtime_settings = postgres_runtime_settings
        self.postgres_tool_paths_by_name = resolve_postgres_tools()
        self.postgres_process_handle: PostgresProcessRecord | None = None

    def initialize_postgres_cluster(self, postgres_administrator_password: str) -> None:
        """Initialize an empty cluster without credentials in argv or the environment.

        Args:
            postgres_administrator_password: Password assigned to the built-in postgres role.

        Raises:
            RuntimeError: PostgreSQL initialization exits unsuccessfully.
        """
        process_return_code = run_postgres_command(
            [
                self.postgres_tool_paths_by_name["initdb"],
                "-D",
                self.postgres_data_directory,
                "-U",
                "postgres",
                "--encoding=UTF8",
                f"--auth={self.postgres_runtime_settings.postgres_authentication_method}",
                "--pwprompt",
            ],
            self.postgres_runtime_settings.startup_timeout_seconds,
            stdin_prompt_bytes=(postgres_administrator_password + "\n").encode() * 2,
        )
        if process_return_code:
            raise RuntimeError("PostgreSQL initialization failed")

    def read_postgres_process_status(self) -> PostgresProcessRecord | None:
        """Return verified live process identity instead of trusting just a PID.

        Returns:
            Verified process identity, or no handle when the server is not running.
        """
        return inspect_postgres_process(self.postgres_data_directory, self.postgres_tool_paths_by_name["postgres"])

    def recover_postgres_process(self) -> None:
        """Retire a proven orphan under the lock before a fresh start.

        Raises:
            RuntimeError: This controller already tracks a process handle.
        """
        if self.postgres_process_handle is not None:
            raise RuntimeError("Cluster already in use")
        self.postgres_process_handle = self.read_postgres_process_status()
        if self.postgres_process_handle:
            self.stop_postgres_server()

    def _launch_postgres_process(self, postgres_listener_port: int, postgres_launch_token: str) -> int:
        """Persist the launch token before invoking pg_ctl with explicit durability.

        Args:
            postgres_listener_port: Loopback listener port assigned to this launch.
            postgres_launch_token: Per-launch token verified through the cluster name.

        Returns:
            The pg_ctl process exit status.

        Raises:
            ValueError: The PostgreSQL log path is shared or not a regular file.
        """
        postgres_runtime_policy = self.postgres_runtime_settings
        postgres_server_options = (
            f"-h {postgres_runtime_policy.listener_host_address} -p {postgres_listener_port} "
            f"-c cluster_name=ap_{postgres_launch_token} -c max_connections={postgres_runtime_policy.maximum_server_connection_count} "
            f"-c fsync=on -c synchronous_commit=on -c password_encryption={postgres_runtime_policy.postgres_authentication_method}"
        )
        write_atomic_bytes(
            resolve_checked_path(self.postgres_data_directory.parent / "launch"),
            postgres_launch_token.encode(),
        )
        postgres_log_path = resolve_checked_path(self.postgres_log_directory / "postgres.log")
        try:
            postgres_log_stat_info = postgres_log_path.stat()
        except FileNotFoundError:
            pass
        else:
            if not stat.S_ISREG(postgres_log_stat_info.st_mode) or postgres_log_stat_info.st_nlink != 1:
                raise ValueError("Shared PostgreSQL log")
        return run_postgres_command(
            [
                self.postgres_tool_paths_by_name["pg_ctl"],
                "-D",
                self.postgres_data_directory,
                "-w",
                "-t",
                str(postgres_runtime_policy.startup_timeout_seconds),
                "-l",
                postgres_log_path,
                "-o",
                postgres_server_options,
                "start",
            ],
            postgres_runtime_policy.startup_timeout_seconds,
        )

    def start_postgres_server(self) -> PostgresProcessRecord:
        """Verify each candidate after binding and never connect to a competing server.

        Returns:
            Verified handle for the newly started PostgreSQL process.

        Raises:
            RuntimeError: The server is already running, fails to start or does not confirm identity.
        """
        if self.postgres_process_handle or self.read_postgres_process_status():
            raise RuntimeError("Cluster already running")
        for _ in range(self.postgres_runtime_settings.listener_port_attempt_count):
            selected_listener_port = _select_postgres_listener_port(self.postgres_runtime_settings.listener_host_address)
            generated_launch_token = uuid4().hex
            try:
                startup_return_code = self._launch_postgres_process(selected_listener_port, generated_launch_token)
            finally:
                live_process_handle = self.read_postgres_process_status()
                if live_process_handle and live_process_handle.postgres_launch_token == generated_launch_token:
                    self.postgres_process_handle = live_process_handle
            if self.postgres_process_handle is not None:
                if startup_return_code or self.postgres_process_handle.postgres_listener_port != selected_listener_port:
                    raise RuntimeError("PostgreSQL did not confirm startup")
                return self.postgres_process_handle
            if live_process_handle or not startup_return_code or (self.postgres_data_directory / "postmaster.pid").exists():
                break
        raise RuntimeError("PostgreSQL failed to start")

    def stop_postgres_server(self) -> None:
        """Stop only the original process, checking the result even on timeout.

        Raises:
            RuntimeError: Ownership changed or shutdown cannot be confirmed.
        """
        if self.postgres_process_handle is None:
            return
        live_process_handle = self.read_postgres_process_status()
        if (
            live_process_handle is None
            and not (self.postgres_data_directory / "postmaster.pid").exists()
            and not psutil.pid_exists(self.postgres_process_handle.postgres_process_identifier)
        ):
            self.postgres_process_handle = None
            return
        if live_process_handle != self.postgres_process_handle:
            raise RuntimeError("PostgreSQL ownership changed")
        shutdown_timeout_seconds = self.postgres_runtime_settings.shutdown_timeout_seconds
        try:
            run_postgres_command(
                [
                    self.postgres_tool_paths_by_name["pg_ctl"],
                    "-D",
                    self.postgres_data_directory,
                    "-w",
                    "-t",
                    str(shutdown_timeout_seconds),
                    "-m",
                    "fast",
                    "stop",
                ],
                shutdown_timeout_seconds,
            )
        finally:
            if not (self.postgres_data_directory / "postmaster.pid").exists() and not psutil.pid_exists(
                live_process_handle.postgres_process_identifier
            ):
                self.postgres_process_handle = None
        if self.postgres_process_handle:
            raise RuntimeError("PostgreSQL shutdown unconfirmed")

    def connect_postgres_database(
        self,
        postgres_login_password: str,
        *,
        is_administrator_login: bool = False,
        target_database_name: str | None = None,
    ) -> psycopg.Connection:
        """Require local SCRAM and verify the exact launch before returning a session.

        Args:
            postgres_login_password: Password for the selected PostgreSQL login role.
            is_administrator_login: Use the built-in postgres administrator role.
            target_database_name: Database to open, defaulting to the selected role name.

        Returns:
            An open autocommit PostgreSQL connection to the verified cluster.

        Raises:
            RuntimeError: The process identity is not running or cluster verification fails.
        """
        live_process_handle = self.postgres_process_handle
        if not live_process_handle or self.read_postgres_process_status() != live_process_handle:
            raise RuntimeError("PostgreSQL is not running")
        database_login_name = "postgres" if is_administrator_login else "astrophoto"
        postgres_database_connection = psycopg.connect(
            host=self.postgres_runtime_settings.listener_host_address,
            hostaddr=self.postgres_runtime_settings.listener_host_address,
            port=live_process_handle.postgres_listener_port,
            user=database_login_name,
            dbname=target_database_name or database_login_name,
            password=postgres_login_password,
            connect_timeout=self.postgres_runtime_settings.connection_timeout_seconds,
            autocommit=True,
            require_auth=self.postgres_runtime_settings.postgres_authentication_method,
            sslmode="disable",
            gssencmode="disable",
        )
        try:
            if postgres_database_connection.execute("SHOW cluster_name").fetchone() != (f"ap_{live_process_handle.postgres_launch_token}",):
                raise RuntimeError("Incorrect PostgreSQL instance")
        except BaseException:
            postgres_database_connection.close()
            raise
        return postgres_database_connection

    def initialize_postgres_database(self, postgres_login_credentials: PostgresCredentialRecord) -> None:
        """Create a non-owner login without global privileges or public database access.

        Args:
            postgres_login_credentials: Administrator and application login passwords.
        """
        with self.connect_postgres_database(
            postgres_login_credentials.database_administrator_password,
            is_administrator_login=True,
        ) as administrator_database_connection:
            encrypted_password_verifier = administrator_database_connection.pgconn.encrypt_password(
                postgres_login_credentials.database_application_password.encode(),
                b"astrophoto",
                self.postgres_runtime_settings.postgres_authentication_method.encode("ascii"),
            )
            administrator_database_connection.execute(
                sql.SQL("CREATE ROLE astrophoto LOGIN PASSWORD {}").format(encrypted_password_verifier.decode())
            )
            administrator_database_connection.execute("CREATE DATABASE astrophoto")
            for managed_database_name in ("postgres", "template1", "astrophoto"):
                administrator_database_connection.execute(
                    sql.SQL("REVOKE ALL ON DATABASE {} FROM PUBLIC").format(sql.Identifier(managed_database_name))
                )
            administrator_database_connection.execute("GRANT CONNECT ON DATABASE astrophoto TO astrophoto")
