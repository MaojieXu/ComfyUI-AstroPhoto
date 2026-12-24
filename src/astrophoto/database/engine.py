"""SQLAlchemy connection factories for the verified local PostgreSQL instance."""

from dataclasses import dataclass, field

from sqlalchemy import URL, Engine, create_engine

from ..core.config.system import RUNTIME_DEFAULT_POSTGRES_SETTINGS, RuntimeDatabaseSettings, RuntimePostgresSettings


@dataclass(frozen=True, slots=True)
class Endpoint:
    """A short-lived database address, never serialized into a workflow."""

    port: int
    password: str = field(repr=False)
    user: str = "astrophoto"
    database: str = "astrophoto"
    postgres: RuntimePostgresSettings = RUNTIME_DEFAULT_POSTGRES_SETTINGS

    def url(self) -> URL:
        """Keep credentials out of interpolated DSN strings."""
        return URL.create("postgresql+psycopg", self.user, self.password, self.postgres.host, self.port, self.database)


def create_database_engine(endpoint: Endpoint, *, read_only: bool = False, settings: RuntimeDatabaseSettings | None = None) -> Engine:
    """Use a repeatable snapshot for reads and transaction-local serialization for writes."""
    postgres = endpoint.postgres
    timeout = max(1, int((settings or postgres).lock_timeout_seconds * 1000))
    return create_engine(
        endpoint.url(),
        isolation_level="REPEATABLE READ" if read_only else "READ COMMITTED",
        hide_parameters=True,
        pool_pre_ping=True,
        pool_size=postgres.pool_size,
        max_overflow=postgres.max_overflow,
        connect_args={
            "connect_timeout": postgres.connect_seconds,
            "hostaddr": postgres.host,
            "require_auth": postgres.auth,
            "sslmode": "disable",
            "gssencmode": "disable",
            "options": f"-c lock_timeout={timeout} -c default_transaction_read_only={'on' if read_only else 'off'}",
        },
    )
