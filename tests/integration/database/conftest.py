"""Application-role engines and session-scoped SQL observations for database tests."""

from collections.abc import Callable
from contextlib import contextmanager

import pytest
from sqlalchemy import event
from sqlalchemy.orm import Session

from astrophoto.database.connection.engine import create_database_engine


@pytest.fixture
def application_database_engine(application_database_endpoint):
    """Create a short-lived application-role engine for one isolated database.

    Args:
        application_database_endpoint: Application endpoint for the isolated schema.
    """
    with _open_application_engine(application_database_endpoint) as isolated_database_engine:
        yield isolated_database_engine


@pytest.fixture
def empty_query_engine(empty_query_endpoint):
    """Connect to the shared schema with the original application role and isolation.

    Args:
        empty_query_endpoint: Shared clone without business data.
    """
    with _open_application_engine(empty_query_endpoint) as application_query_engine:
        yield application_query_engine


@contextmanager
def _open_application_engine(application_database_endpoint):
    """Limit the connection pool to the test using it.

    Args:
        application_database_endpoint: Login and target database for the test.
    """
    isolated_database_engine = create_database_engine(application_database_endpoint)
    try:
        yield isolated_database_engine
    finally:
        isolated_database_engine.dispose()


@pytest.fixture
def select_statement_recorder() -> Callable[[Session], list[str]]:
    """Observe SELECT statements issued after the session's identity check."""

    def record_session_statements(database_read_session: Session) -> list[str]:
        """Attach a recorder to this session's connection only.

        Args:
            database_read_session: Active session whose business queries are observed.
        """
        recorded_select_statements: list[str] = []

        @event.listens_for(database_read_session.connection(), "before_cursor_execute")
        def record_select_statement(
            event_database_connection,
            database_query_cursor,
            executed_sql_statement: str,
            bound_query_parameters,
            statement_execution_context,
            is_batch_execution: bool,
        ) -> None:
            """Record a SELECT without retaining its bound parameters.

            Args:
                event_database_connection: Database connection emitting the event.
                database_query_cursor: Driver cursor used for the statement.
                executed_sql_statement: SQL text about to execute.
                bound_query_parameters: Parameters bound to the statement.
                statement_execution_context: SQLAlchemy execution context.
                is_batch_execution: Whether the driver is executing a parameter batch.
            """
            if executed_sql_statement.lstrip().upper().startswith("SELECT"):
                recorded_select_statements.append(executed_sql_statement)

        return recorded_select_statements

    return record_session_statements
