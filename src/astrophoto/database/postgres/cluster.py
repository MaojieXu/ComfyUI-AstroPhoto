"""Manage packaged PostgreSQL without using the distributor's lifecycle wrapper."""

import errno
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
from ...core.logging import write_fallback_message
from .credentials import PostgresCredentialRecord
from .platform import run_postgres_command
from .processes import PostgresProcessRecord, inspect_postgres_process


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


def _is_listener_port_occupied(listener_host_address: str, candidate_listener_port: int) -> bool:
    """Retry a failed launch only when its port has actually become unavailable.

    Args:
        listener_host_address: Configured local address.
        candidate_listener_port: Port selected for the unsuccessful launch.
    """
    with socket.socket() as port_probe_socket:
        try:
            port_probe_socket.bind((listener_host_address, candidate_listener_port))
        except OSError as port_binding_error:
            if port_binding_error.errno == errno.EACCES:
                port_probe_socket.settimeout(0.25)
                return port_probe_socket.connect_ex((listener_host_address, candidate_listener_port)) == 0
            return port_binding_error.errno == errno.EADDRINUSE
    return False


class PostgresServerController:
    """Own a single PostgreSQL server under the caller's exclusive root lock."""

    def __init__(
        self,
        postgres_data_directory: Path,
        postgres_log_directory: Path,
        postgres_runtime_settings: RuntimePostgresSettings,
        *,
        postgres_tool_paths_by_name: dict[str, Path],
    ):
        """Bind checked paths and the caller's tools without launching a process.

        Args:
            postgres_data_directory: PostgreSQL cluster data directory.
            postgres_log_directory: Directory receiving PostgreSQL server logs.
            postgres_runtime_settings: Startup, connection and authentication limits.
            postgres_tool_paths_by_name: Verified tools shared by one library open operation.
        """
        self.postgres_data_directory = resolve_checked_path(postgres_data_directory)
        self.postgres_log_directory = resolve_checked_path(postgres_log_directory)
        self.postgres_runtime_settings = postgres_runtime_settings
        self.postgres_tool_paths_by_name = postgres_tool_paths_by_name
        self._unconfirmed_launch_token: str | None = None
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
        if self.postgres_process_handle is not None or self._unconfirmed_launch_token is not None:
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
        self._unconfirmed_launch_token = postgres_launch_token
        try:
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
        except (FileNotFoundError, PermissionError):
            # Windows rejected process creation before pg_ctl could run.
            self._unconfirmed_launch_token = None
            raise

    def start_postgres_server(self, *, should_recover_orphan: bool = False) -> PostgresProcessRecord:
        """Verify each candidate after binding and never connect to a competing server.

        Args:
            should_recover_orphan: Retire an identified orphan under the exclusive library lock.

        Returns:
            Verified handle for the newly started PostgreSQL process.

        Raises:
            RuntimeError: The server is already running, fails to start or does not confirm identity.
        """
        if should_recover_orphan:
            self.recover_postgres_process()
        elif self.postgres_process_handle or self._unconfirmed_launch_token or self.read_postgres_process_status():
            raise RuntimeError("Cluster already running")
        for _ in range(self.postgres_runtime_settings.listener_port_attempt_count):
            selected_listener_port = _select_postgres_listener_port(self.postgres_runtime_settings.listener_host_address)
            generated_launch_token = uuid4().hex
            startup_return_code = self._launch_postgres_process(selected_listener_port, generated_launch_token)
            live_process_handle = self.read_postgres_process_status()
            if live_process_handle is not None:
                if live_process_handle.postgres_launch_token != generated_launch_token:
                    raise RuntimeError("Unexpected PostgreSQL launch identity")
                self.postgres_process_handle = live_process_handle
                self._unconfirmed_launch_token = None
                if startup_return_code or live_process_handle.postgres_listener_port != selected_listener_port:
                    raise RuntimeError("PostgreSQL did not confirm startup")
                return live_process_handle
            if not startup_return_code or (self.postgres_data_directory / "postmaster.pid").exists():
                raise RuntimeError("PostgreSQL startup unconfirmed")
            self._unconfirmed_launch_token = None
            if not _is_listener_port_occupied(self.postgres_runtime_settings.listener_host_address, selected_listener_port):
                break
        raise RuntimeError("PostgreSQL failed to start")

    def stop_postgres_server(self) -> None:
        """Stop only the original process, checking the result even on timeout.

        Raises:
            RuntimeError: Ownership changed or shutdown cannot be confirmed.
        """
        if self._unconfirmed_launch_token is not None:
            launched_process_handle = self.read_postgres_process_status()
            if launched_process_handle is None or launched_process_handle.postgres_launch_token != self._unconfirmed_launch_token:
                raise RuntimeError("PostgreSQL startup ownership unconfirmed")
            self.postgres_process_handle = launched_process_handle
            self._unconfirmed_launch_token = None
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
        shutdown_command_error: TimeoutError | None = None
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
        except TimeoutError as command_execution_error:
            shutdown_command_error = command_execution_error
        if (self.postgres_data_directory / "postmaster.pid").exists() or psutil.pid_exists(live_process_handle.postgres_process_identifier):
            if shutdown_command_error:
                raise shutdown_command_error
            raise RuntimeError("PostgreSQL shutdown unconfirmed")
        self.postgres_process_handle = None
        if shutdown_command_error:
            write_fallback_message("stage=stop_postgres reason=timeout_after_exit")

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

    def initialize_postgres_database(
        self, postgres_login_credentials: PostgresCredentialRecord, *, is_recovery_target: bool = False
    ) -> None:
        """Create a non-owner login without global privileges or public database access.

        Args:
            postgres_login_credentials: Administrator and application login passwords.
            is_recovery_target: Use a fresh, non-reserved database during a verified restore.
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
            initial_database_name = "astrophoto_recovery" if is_recovery_target else "astrophoto"
            administrator_database_connection.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(initial_database_name)))
            for managed_database_name in ("postgres", "template1", initial_database_name):
                administrator_database_connection.execute(
                    sql.SQL("REVOKE ALL ON DATABASE {} FROM PUBLIC").format(sql.Identifier(managed_database_name))
                )
            administrator_database_connection.execute(
                sql.SQL("GRANT CONNECT ON DATABASE {} TO astrophoto").format(sql.Identifier(initial_database_name))
            )
