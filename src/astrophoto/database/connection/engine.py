"""SQLAlchemy connection factories for the verified local PostgreSQL instance."""

from dataclasses import dataclass, field

from sqlalchemy import URL, Engine, create_engine

from ...core.config.system import RUNTIME_DEFAULT_POSTGRES_SETTINGS, RuntimeDatabaseSettings, RuntimePostgresSettings


@dataclass(frozen=True, slots=True)
class PostgresConnectionSettings:
    """A verified PostgreSQL address and login, never serialized into a workflow."""

    postgres_listener_port: int
    database_login_password: str = field(repr=False)
    database_login_name: str = "astrophoto"
    target_database_name: str = "astrophoto"
    postgres_runtime_settings: RuntimePostgresSettings = RUNTIME_DEFAULT_POSTGRES_SETTINGS


def create_database_engine(
    database_connection_settings: PostgresConnectionSettings,
    *,
    is_read_only: bool = False,
    database_runtime_settings: RuntimeDatabaseSettings | None = None,
) -> Engine:
    """Create a pool for repeatable reads or serialized library writes.

    Args:
        database_connection_settings: Verified server address and login.
        is_read_only: Request read-only repeatable snapshots from PostgreSQL.
        database_runtime_settings: Optional lock wait override for this pool.

    Returns:
        An engine owned by the caller, with SQL parameters hidden.
    """
    postgres_runtime_settings = database_connection_settings.postgres_runtime_settings
    database_lock_timeout_ms = max(1, int((database_runtime_settings or postgres_runtime_settings).lock_timeout_seconds * 1000))
    return create_engine(
        URL.create(
            "postgresql+psycopg",
            database_connection_settings.database_login_name,
            database_connection_settings.database_login_password,
            postgres_runtime_settings.listener_host_address,
            database_connection_settings.postgres_listener_port,
            database_connection_settings.target_database_name,
        ),
        isolation_level="REPEATABLE READ" if is_read_only else "READ COMMITTED",
        hide_parameters=True,
        pool_pre_ping=True,
        pool_size=postgres_runtime_settings.connection_pool_count,
        max_overflow=postgres_runtime_settings.connection_pool_overflow_count,
        connect_args={
            "connect_timeout": postgres_runtime_settings.connection_timeout_seconds,
            "hostaddr": postgres_runtime_settings.listener_host_address,
            "require_auth": postgres_runtime_settings.postgres_authentication_method,
            "sslmode": "disable",
            "gssencmode": "disable",
            "options": f"-c lock_timeout={database_lock_timeout_ms} -c default_transaction_read_only={'on' if is_read_only else 'off'}",
        },
    )
