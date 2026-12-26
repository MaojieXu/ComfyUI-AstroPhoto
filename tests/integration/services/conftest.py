"""Share a deterministic operation queue and library fixtures across service tests."""

from collections.abc import Iterator
from contextlib import contextmanager
from threading import Event
from types import SimpleNamespace
from unittest.mock import patch

import numpy
import pytest
from sqlalchemy import Engine, event

from astrophoto.core.config.system import RuntimeMediaSettings
from astrophoto.services.assets.service import AssetLibraryService
from astrophoto.services.assets.tokens import AssetTokenManager
from astrophoto.services.media import MediaLibraryService, decoding
from astrophoto.services.media.imports import prepare as import_preparation_service
from astrophoto.services.media.runner import MediaOperationControlState
from astrophoto.storage.library.layout import LibraryStorageLayout
from astrophoto.storage.library.runtime import LibraryServiceBinding
from astrophoto.storage.media import ManagedMediaPaths
from astrophoto.storage.media import publication as media_publication_service


@pytest.fixture
def service_select_recorder():
    """Observe SELECTs across service-owned sessions with explicit listener lifetimes."""

    @contextmanager
    def record_service_selects(observed_database_engine: Engine, *matching_sql_fragments: str) -> Iterator[list[str]]:
        """Collect matching SELECT statements during a service operation.

        Args:
            observed_database_engine: Isolated read or write engine used by the service.
            *matching_sql_fragments: Match any of these fragments in normalized lowercase SQL.

        Yields:
            Statements in execution order without their bound parameters.
        """
        recorded_select_statements: list[str] = []

        def record_select_statement(
            database_driver_connection,
            database_driver_cursor,
            executed_sql_statement: str,
            bound_query_parameters,
            statement_execution_context,
            is_batch_execution: bool,
        ) -> None:
            """Record the SQL sent to the isolated engine.

            Args:
                database_driver_connection: Connection emitting the statement.
                database_driver_cursor: Driver cursor used for execution.
                executed_sql_statement: SQL before normalization.
                bound_query_parameters: Parameters omitted from the recording.
                statement_execution_context: SQLAlchemy context for this execution.
                is_batch_execution: Whether the driver executes a batch.
            """
            normalized_sql_statement = " ".join(executed_sql_statement.lower().split())
            if normalized_sql_statement.startswith("select") and any(
                sql_fragment_text in normalized_sql_statement for sql_fragment_text in matching_sql_fragments
            ):
                recorded_select_statements.append(normalized_sql_statement)

        event.listen(observed_database_engine, "before_cursor_execute", record_select_statement)
        try:
            yield recorded_select_statements
        finally:
            event.remove(observed_database_engine, "before_cursor_execute", record_select_statement)

    return record_service_selects


@pytest.fixture
def managed_media_paths(tmp_path):
    """Create managed media paths inside the isolated test library.

    Args:
        tmp_path: Per-test working directory.
    """
    library_storage_root = tmp_path / ".astrophoto"
    library_storage_root.mkdir()
    return ManagedMediaPaths(LibraryStorageLayout(library_storage_root))


@pytest.fixture
def asset_record_service(isolated_transaction_manager, managed_media_paths):
    """Bind asset metadata to the same storage and database as media operations."""
    return _build_asset_record_service(isolated_transaction_manager, managed_media_paths)


def _build_asset_record_service(database_transaction_manager, managed_media_paths):
    """Bind asset operations and tokens to the selected library.

    Args:
        database_transaction_manager: Library identity and available transaction methods.
        managed_media_paths: Storage isolated to the current test.
    """
    return AssetLibraryService(
        database_transaction_manager,
        AssetTokenManager("asset-service-test", database_transaction_manager.library_instance_id),
        managed_media_paths,
    )


class InlineMediaRunner:
    """Hold queued work until the test chooses its execution boundary."""

    def __init__(self, database_transaction_manager, media_runtime_settings):
        """Capture operation callbacks without starting background workers.

        Args:
            database_transaction_manager: Isolated library transaction manager.
            media_runtime_settings: Limits in effect when the runner starts.
        """
        self.media_runtime_settings = media_runtime_settings
        self.database_transaction_manager = database_transaction_manager
        self.media_jobs_by_id = {}

    @contextmanager
    def acquire_library_binding(self):
        """Yield a binding to the test library for the worker."""
        yield LibraryServiceBinding(self.database_transaction_manager.library_instance_id, object())

    def submit_media_operation(self, media_operation_id, media_work_callback):
        """Store an admitted job for deterministic execution."""
        self.media_jobs_by_id[media_operation_id] = media_work_callback

    def run_queued_operation(
        self,
        media_operation_id: int,
        operation_control_state: MediaOperationControlState | None = None,
        *,
        should_dequeue_job: bool = False,
    ) -> None:
        """Run the selected job synchronously at the boundary chosen by the test.

        Args:
            media_operation_id: Operation stored by the queue.
            operation_control_state: Explicit cancellation flags or fresh flags for this invocation.
            should_dequeue_job: Remove the job before execution to observe any later resubmission.
        """
        media_work_callback = (
            self.media_jobs_by_id.pop(media_operation_id) if should_dequeue_job else self.media_jobs_by_id[media_operation_id]
        )
        media_work_callback(operation_control_state or MediaOperationControlState(Event(), Event()))

    def request_operation_cancel(self, _media_operation_id):
        """Let tests exercise the durable cancellation flag."""
        return True


@pytest.fixture
def second_publication_failure():
    """Fail only the second asset publication and count all attempts, including retries."""
    publish_asset_stage = media_publication_service.publish_asset_stage

    def publish_except_second_attempt(*stage_publication_arguments, **stage_publication_options):
        """Delegate all but the second stage to the real publisher.

        Args:
            *stage_publication_arguments: Staged directory and its expected files.
            **stage_publication_options: Publication options passed by the current import path.
        """
        if asset_publication_mock.call_count == 2:
            raise OSError("second image publication failed")
        return publish_asset_stage(*stage_publication_arguments, **stage_publication_options)

    with patch.object(
        media_publication_service, "publish_asset_stage", side_effect=publish_except_second_attempt
    ) as asset_publication_mock:
        yield asset_publication_mock


@pytest.fixture
def media_runtime_factory(isolated_transaction_manager, asset_record_service, managed_media_paths):
    """Provide independent runtime and worker pairs for media tests.

    Args:
        isolated_transaction_manager: Isolated database provider.
        asset_record_service: Service sharing that database.
        managed_media_paths: Managed storage for the test library.
    """
    return _build_media_runtime_factory(isolated_transaction_manager, asset_record_service, managed_media_paths)


@pytest.fixture
def database_free_media_factory(managed_media_paths):
    """Expose only the library identity so any transaction attempt fails immediately.

    Args:
        managed_media_paths: Per-test storage shared across simulated restarts.
    """
    library_identity_stub = SimpleNamespace(library_instance_id="first")
    media_asset_service = _build_asset_record_service(library_identity_stub, managed_media_paths)
    return _build_media_runtime_factory(library_identity_stub, media_asset_service, managed_media_paths)


@pytest.fixture
def empty_query_media_factory(empty_query_manager, managed_media_paths):
    """Create isolated media runtimes for queries against the shared empty library.

    Args:
        empty_query_manager: Per-test transaction manager for the empty database.
        managed_media_paths: Storage isolated to the current test.
    """
    media_asset_service = _build_asset_record_service(empty_query_manager, managed_media_paths)
    return _build_media_runtime_factory(empty_query_manager, media_asset_service, managed_media_paths)


def _build_media_runtime_factory(database_transaction_manager, asset_record_service, managed_media_paths):
    """Keep runtime state and queued jobs private to each factory invocation.

    Args:
        database_transaction_manager: Transaction provider or identity-only stub.
        asset_record_service: Asset service bound to the same library.
        managed_media_paths: Storage shared by runtimes within this test.
    """

    def create_media_runtime(media_runtime_settings=None):
        """Construct the runtime with optional test limits.

        Args:
            media_runtime_settings: Budget override for this runtime.
        """
        media_runtime_settings = media_runtime_settings or RuntimeMediaSettings()
        media_operation_runner = InlineMediaRunner(database_transaction_manager, media_runtime_settings)
        library_media_runtime = MediaLibraryService(
            database_transaction_manager=database_transaction_manager,
            asset_record_service=asset_record_service,
            managed_media_paths=managed_media_paths,
            media_operation_runner=media_operation_runner,
            media_runtime_settings=media_runtime_settings,
        )
        return library_media_runtime, media_operation_runner

    return create_media_runtime


def probe_fixture_fits(_source_file_path, _source_media_type, *, original_file_name=None):
    """Describe a small FITS fixture without invoking a real decoder.

    Args:
        _source_file_path: Placeholder path supplied by the importer.
        _source_media_type: Requested asset category.
        original_file_name: Optional browser file name.
    """
    source_image_facts = decoding.MediaProbeFactsRecord(
        media_file_format="fits",
        media_file_size_bytes=12,
        image_width_pixels=2,
        image_height_pixels=2,
        image_channel_count=1,
        pixel_value_representation="mono",
        sample_bit_depth=16,
        sample_data_type="int16",
        media_format_properties={"hdu_count": 1},
    )
    return decoding.MediaProbeResult(
        import_media_action="to_zarr",
        source_file_format="fits",
        internal_file_format="zarr",
        pixel_value_representation="mono",
        source_sample_bit_depth=16,
        pixel_linearity_mode="unknown",
        media_format_properties=source_image_facts.media_format_properties,
        estimated_output_bytes=source_image_facts.estimated_decoded_bytes,
        probe_warning_codes=(),
        probe_blocker_codes=(),
        media_probe_facts=source_image_facts,
    )


@pytest.fixture
def fixture_fits_probe(monkeypatch):
    """Substitute metadata and tiny decoded samples for synthetic FITS inputs.

    Args:
        monkeypatch: Restore the real probe and decoder when the test finishes.
    """

    def read_fixture_samples(source_input_stream, media_probe_facts):
        """Give the coordinator distinct small samples for each synthetic input.

        Args:
            source_input_stream: Verified file containing a short marker.
            media_probe_facts: Layout declared by the fake probe.
        """
        return numpy.full((2, 2), source_input_stream.read(1)[0], dtype=media_probe_facts.sample_data_type)

    monkeypatch.setattr(decoding, "probe_media_input", probe_fixture_fits)
    monkeypatch.setattr(import_preparation_service, "read_media_pixels", read_fixture_samples)
