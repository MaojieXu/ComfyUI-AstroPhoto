"""Database and repository benchmarks for transactions, equipment and the asset library."""

from __future__ import annotations

import tempfile
import time
from contextlib import nullcontext
from datetime import UTC, datetime, timedelta
from pathlib import Path
from threading import Event, Thread

from sqlalchemy import func, select, text
from tests.performance.support.equipment import build_scenarios, seed_equipment, validate_page
from tests.performance.support.postgres import BenchmarkDatabaseManager
from tests.performance.support.scenario import Scenario, ScenarioContext

from astrophoto.core.config import RuntimeDatabaseSettings
from astrophoto.core.errors.catalog import ApplicationErrorCode
from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.database import DatabaseTransactionManager
from astrophoto.database.connection.engine import PostgresConnectionSettings
from astrophoto.database.models import (
    AssetSourceRecord,
    EquipmentProfileRecord,
    EquipmentSetupLinkRecord,
    EquipmentSetupRecord,
    LibraryIdentityRecord,
    ManagedFileRecord,
    MediaAssetRecord,
)
from astrophoto.domain.equipment import normalize_search_name_key
from astrophoto.schemas.assets import (
    AssetQuery,
    AssetStatisticsQuery,
    FileQuery,
    SourceQuery,
)
from astrophoto.schemas.equipment import EquipmentCreate, EquipmentListInput, EquipmentPatch
from astrophoto.schemas.equipment_common import EquipmentUsageInput, PageInput
from astrophoto.schemas.equipment_setup import SetupListInput, SetupUsageInput
from astrophoto.services.assets import AssetLibraryService, AssetTokenManager
from astrophoto.services.equipment.devices import EquipmentProfileService
from astrophoto.services.equipment.setups import EquipmentSetupService
from astrophoto.services.equipment.tokens import EquipmentTokenCodec
from astrophoto.storage.library.layout import LibraryStorageLayout
from astrophoto.storage.media import ManagedMediaPaths


def _open_scenario_profiler_span(benchmark_trial_context):
    """Open the scenario span when profiling is active.

    Args:
        benchmark_trial_context: Trial context that may provide an active profiler.
    """
    if benchmark_trial_context.profiler is None:
        return nullcontext()
    return benchmark_trial_context.profiler.span("scenario.total", declared_span_category="scenario")


def _create_benchmark_database(
    *,
    transaction_timeout_seconds: float = 3.0,
) -> tuple[BenchmarkDatabaseManager, PostgresConnectionSettings]:
    """Open a private benchmark library and return its connection settings.

    Args:
        transaction_timeout_seconds: Lock wait policy applied to application transactions.

    Returns:
        The owning benchmark database manager and its active connection settings.
    """
    benchmark_database_manager = BenchmarkDatabaseManager(
        database_runtime_settings=RuntimeDatabaseSettings(lock_timeout_seconds=transaction_timeout_seconds),
    )
    return benchmark_database_manager, benchmark_database_manager.database_connection_settings


def _build_equipment_record(equipment_record_index: int) -> EquipmentProfileRecord:
    """Build one equipment profile for transaction row checks.

    Args:
        equipment_record_index: Stable index encoded in the profile name.

    Returns:
        An unpersisted equipment profile record.
    """
    equipment_profile_name = f"Transaction Device {equipment_record_index:05d}"
    return EquipmentProfileRecord(
        equipment_profile_name=equipment_profile_name,
        equipment_name_key=normalize_search_name_key(equipment_profile_name),
        equipment_profile_equipment_type="camera",
        equipment_profile_product_name="ASI 2600",
        equipment_profile_status="active",
    )


def _verify_stored_database_identity(
    database_transaction_manager: DatabaseTransactionManager,
    expected_library_identity: str,
) -> None:
    """Verify that the persisted library identity matches the active manager.

    Args:
        database_transaction_manager: Transaction manager connected to the benchmark cluster.
        expected_library_identity: Identity reported by the opened PostgreSQL runtime.
    """
    with database_transaction_manager.open_read_session() as database_read_session:
        stored_library_identity = database_read_session.scalar(select(LibraryIdentityRecord.library_instance_id))
    if stored_library_identity != expected_library_identity:
        raise AssertionError((stored_library_identity, expected_library_identity))


def _read_equipment_profile_snapshots(
    database_transaction_manager: DatabaseTransactionManager,
) -> list[tuple[str, int]]:
    """Read persisted equipment names and row versions for outcome checks.

    Args:
        database_transaction_manager: Transaction manager connected to the benchmark cluster.

    Returns:
        Persisted equipment names paired with their current row versions.
    """
    with database_transaction_manager.open_read_session() as database_read_session:
        equipment_profile_rows = list(
            database_read_session.execute(
                select(
                    EquipmentProfileRecord.equipment_profile_name,
                    EquipmentProfileRecord.profile_row_version,
                ).order_by(EquipmentProfileRecord.equipment_profile_id)
            )
        )
    return [(equipment_profile_name, int(profile_row_version)) for equipment_profile_name, profile_row_version in equipment_profile_rows]


def run_database_transactions(benchmark_scenario_context: ScenarioContext) -> None:
    """Measure transaction outcomes within the selected benchmark scope.

    Args:
        benchmark_scenario_context: Scenario configuration, trial factory and output collector.
    """
    row_seed_count = int(benchmark_scenario_context.scale_parameters["rows"])
    batch_record_count = int(benchmark_scenario_context.scale_parameters["batch"])
    batch_record_sizes = tuple(dict.fromkeys((1, 8, min(32, batch_record_count), batch_record_count)))
    transaction_case_labels = (
        "create-reopen-read",
        "read-identity",
        "write-single",
        *(f"batch-insert-{batch_item_count}" for batch_item_count in batch_record_sizes),
        "lock-hold",
        "lock-timeout-busy",
        "version-conflict",
    )
    if benchmark_scenario_context.mode == "trace":
        transaction_case_labels = ("lock-hold",)
    artifact_directory_path = (Path(__file__).resolve().parents[3] / ".artifact").resolve()
    artifact_directory_path.mkdir(parents=True, exist_ok=True)
    for transaction_case_label in transaction_case_labels:
        for benchmark_trial_index in range(benchmark_scenario_context.warmup + benchmark_scenario_context.runs):
            is_warmup_trial = benchmark_trial_index < benchmark_scenario_context.warmup
            with tempfile.TemporaryDirectory(
                prefix="db-tx-bench-",
                dir=artifact_directory_path,
            ):
                if transaction_case_label == "create-reopen-read":
                    benchmark_trial_context = benchmark_scenario_context.trial(
                        transaction_case_label,
                        benchmark_trial_index,
                        is_declared_trial_warmup=is_warmup_trial,
                        declared_trial_load={"operation": transaction_case_label},
                    )
                    measured_phase_timings: dict[str, float | int] = {}
                    benchmark_databases_by_slot: dict[str, BenchmarkDatabaseManager | None] = {"db": None}
                    reported_library_identities_by_slot: dict[str, str] = {}

                    def run_reopen_lifecycle_probe(
                        *,
                        measured_phase_timings=measured_phase_timings,
                        benchmark_databases_by_slot=benchmark_databases_by_slot,
                        reported_library_identities_by_slot=reported_library_identities_by_slot,
                        benchmark_trial_context=benchmark_trial_context,
                    ):
                        """Create, read, close and reopen one benchmark database.

                        Args:
                            measured_phase_timings: Mutable phase-timing metrics for this sample.
                            benchmark_databases_by_slot: Current owner retained for validation and cleanup.
                            reported_library_identities_by_slot: Initial library identities captured before reopen.
                            benchmark_trial_context: Trial profiler and measurement context.

                        Returns:
                            The persisted PostgreSQL version marker path.
                        """
                        create_started_at = time.perf_counter()
                        created_database_manager = BenchmarkDatabaseManager()
                        benchmark_databases_by_slot["db"] = created_database_manager
                        reported_library_identities_by_slot["initial"] = created_database_manager.library_instance_id
                        database_version_path = (
                            created_database_manager.postgres_runtime_server.library_storage_layout.postgres_data_directory / "PG_VERSION"
                        )
                        cluster_create_finished_at = time.perf_counter()
                        measured_phase_timings["create_ms"] = (cluster_create_finished_at - create_started_at) * 1000
                        if benchmark_trial_context.profiler is not None:
                            benchmark_trial_context.profiler.attach_engine(created_database_manager._database_read_engine)
                            benchmark_trial_context.profiler.attach_engine(created_database_manager._database_write_engine)
                        database_open_finished_at = time.perf_counter()
                        with created_database_manager.open_read_session() as first_read_session:
                            assert first_read_session.scalar(text("SELECT 1")) == 1
                        first_read_finished_at = time.perf_counter()
                        created_database_manager.close_database_server()
                        reopened_database_manager = created_database_manager.open_database_cluster()
                        if benchmark_trial_context.profiler is not None:
                            benchmark_trial_context.profiler.attach_engine(reopened_database_manager._database_read_engine)
                            benchmark_trial_context.profiler.attach_engine(reopened_database_manager._database_write_engine)
                        database_reopen_finished_at = time.perf_counter()
                        with reopened_database_manager.open_read_session() as second_read_session:
                            assert second_read_session.scalar(text("SELECT 1")) == 1
                        second_read_finished_at = time.perf_counter()
                        benchmark_databases_by_slot["db"] = reopened_database_manager
                        measured_phase_timings["open_ms"] = (database_open_finished_at - cluster_create_finished_at) * 1000
                        measured_phase_timings["first_read_ms"] = (first_read_finished_at - database_open_finished_at) * 1000
                        measured_phase_timings["reopen_ms"] = (database_reopen_finished_at - first_read_finished_at) * 1000
                        measured_phase_timings["second_read_ms"] = (second_read_finished_at - database_reopen_finished_at) * 1000
                        return database_version_path

                    def validate_reopen_lifecycle_probe(
                        database_version_path: Path,
                        *,
                        benchmark_databases_by_slot=benchmark_databases_by_slot,
                        reported_library_identities_by_slot=reported_library_identities_by_slot,
                    ) -> None:
                        """Verify the version file and persisted identity after reopening.

                        Args:
                            database_version_path: PostgreSQL version marker returned by the probe.
                            benchmark_databases_by_slot: Current owner retained for identity verification.
                            reported_library_identities_by_slot: Initial library identities captured before reopen.
                        """
                        _verify_database_version_file(database_version_path)
                        reopened_database_manager = benchmark_databases_by_slot["db"]
                        assert reopened_database_manager is not None
                        expected_library_identity = reported_library_identities_by_slot["initial"]
                        if reopened_database_manager.library_instance_id != expected_library_identity:
                            raise AssertionError(
                                (
                                    reopened_database_manager.library_instance_id,
                                    expected_library_identity,
                                )
                            )
                        _verify_stored_database_identity(
                            reopened_database_manager,
                            expected_library_identity,
                        )

                    try:
                        benchmark_trial_context.measure(
                            run_reopen_lifecycle_probe,
                            validate_record_value_callback=validate_reopen_lifecycle_probe,
                            declared_check_record="create, read, close and reopen preserve storage identity",
                            collected_metric_records=measured_phase_timings,
                        )
                    finally:
                        database_to_close = benchmark_databases_by_slot["db"]
                        if database_to_close is not None:
                            database_to_close.close_benchmark_database()
                    continue

                transaction_timeout_seconds = 0.01 if transaction_case_label == "lock-timeout-busy" else 3.0
                (
                    benchmark_database_manager,
                    database_connection_settings,
                ) = _create_benchmark_database(
                    transaction_timeout_seconds=transaction_timeout_seconds,
                )
                equipment_device_service = existing_equipment_profile = None
                contending_database_manager: DatabaseTransactionManager | None = None
                try:
                    seed_record_count = min(row_seed_count, 100)
                    if transaction_case_label in {"read-identity", "write-single"}:
                        with benchmark_database_manager.open_write_transaction() as database_write_transaction:
                            for equipment_record_index in range(seed_record_count):
                                database_write_transaction.database_write_session.add(_build_equipment_record(equipment_record_index))
                    elif transaction_case_label.startswith("batch-insert-"):
                        with benchmark_database_manager.open_write_transaction() as database_write_transaction:
                            database_write_transaction.database_write_session.add(_build_equipment_record(0))
                    elif transaction_case_label == "version-conflict":
                        equipment_device_service = EquipmentProfileService(
                            benchmark_database_manager,
                            EquipmentTokenCodec("bench", "bench"),
                        )
                        existing_equipment_profile = equipment_device_service.create_equipment_profile(
                            EquipmentCreate(
                                name="Versioned",
                                product_name="ASI 2600",
                                equipment_type="camera",
                            )
                        ).confirmed_write_result
                    elif transaction_case_label in {"lock-hold", "lock-timeout-busy"}:
                        with benchmark_database_manager.open_write_transaction() as database_write_transaction:
                            database_write_transaction.database_write_session.add(_build_equipment_record(0))
                        contending_database_manager = DatabaseTransactionManager(
                            database_connection_settings,
                            library_instance_id=benchmark_database_manager.library_instance_id,
                            database_runtime_settings=RuntimeDatabaseSettings(lock_timeout_seconds=transaction_timeout_seconds),
                        )
                    benchmark_trial_context = benchmark_scenario_context.trial(
                        transaction_case_label,
                        benchmark_trial_index,
                        is_declared_trial_warmup=is_warmup_trial,
                        declared_trial_load={"operation": transaction_case_label, "rows": row_seed_count},
                        declared_trial_database=benchmark_database_manager,
                    )
                    measured_phase_timings = {}

                    def run_transaction_probe(
                        *,
                        benchmark_database_manager=benchmark_database_manager,
                        contending_database_manager=contending_database_manager,
                        equipment_device_service=equipment_device_service,
                        existing_equipment_profile=existing_equipment_profile,
                        measured_phase_timings=measured_phase_timings,
                        benchmark_trial_context=benchmark_trial_context,
                        benchmark_trial_index=benchmark_trial_index,
                        transaction_case_label=transaction_case_label,
                    ):
                        """Exercise the chosen transaction case on its isolated database.

                        Args:
                            benchmark_database_manager: Owning manager for the isolated benchmark cluster.
                            contending_database_manager: Optional second writer used by lock cases.
                            equipment_device_service: Service used by the version-conflict case.
                            existing_equipment_profile: Committed profile updated by the conflict case.
                            measured_phase_timings: Mutable phase-timing metrics for this sample.
                            benchmark_trial_context: Trial profiler and measurement context.
                            benchmark_trial_index: Zero-based trial index encoded into inserted names.
                            transaction_case_label: Selected transaction scenario variant.

                        Returns:
                            The value or error code validated for the selected scenario.
                        """
                        with _open_scenario_profiler_span(benchmark_trial_context):
                            if transaction_case_label == "read-identity":
                                with benchmark_database_manager.open_read_session() as database_read_session:
                                    selected_profile_id = database_read_session.scalar(
                                        select(EquipmentProfileRecord.equipment_profile_id).limit(1)
                                    )
                                    assert selected_profile_id is not None
                                return selected_profile_id
                            if transaction_case_label == "write-single":
                                with benchmark_database_manager.open_write_transaction() as database_write_transaction:
                                    database_write_transaction.database_write_session.add(
                                        _build_equipment_record(5000 + benchmark_trial_index)
                                    )
                                return benchmark_trial_index
                            if transaction_case_label.startswith("batch-insert-"):
                                batch_record_count = int(transaction_case_label.rsplit("-", 1)[1])
                                measured_phase_timings["inserted_rows"] = batch_record_count
                                with benchmark_database_manager.open_write_transaction() as database_write_transaction:
                                    database_write_transaction.database_write_session.add_all(
                                        [
                                            _build_equipment_record(10_000 + record_offset_index)
                                            for record_offset_index in range(batch_record_count)
                                        ]
                                    )
                                return batch_record_count
                            if transaction_case_label == "version-conflict":
                                try:
                                    equipment_device_service.update_equipment_profile(
                                        existing_equipment_profile.id,
                                        EquipmentPatch(
                                            expected_version=existing_equipment_profile.row_version + 10,
                                            notes="stale",
                                        ),
                                    )
                                except AstroPhotoError as version_conflict_failure:
                                    measured_phase_timings["error_code"] = 0
                                    return version_conflict_failure.code
                                raise AssertionError("stale version was accepted")
                            waiter_timing_metrics: dict[str, object] = {}
                            waiter_transaction_errors: list[BaseException] = []
                            waiter_finished_event = Event()

                            def run_waiter_transaction(
                                *,
                                benchmark_trial_index=benchmark_trial_index,
                                contending_database_manager=contending_database_manager,
                            ) -> None:
                                """Wait for transaction access on an independent worker.

                                Args:
                                    benchmark_trial_index: Zero-based trial index encoded into the row name.
                                    contending_database_manager: Second writer competing for the advisory lock.
                                """
                                waiter_wait_started_at = time.perf_counter()
                                try:
                                    assert contending_database_manager is not None
                                    with contending_database_manager.open_write_transaction() as database_write_transaction:
                                        database_write_transaction.database_write_session.add(
                                            _build_equipment_record(7000 + benchmark_trial_index)
                                        )
                                except BaseException as waiter_transaction_failure:
                                    waiter_transaction_errors.append(waiter_transaction_failure)
                                finally:
                                    waiter_timing_metrics["waiter_ms"] = round(
                                        (time.perf_counter() - waiter_wait_started_at) * 1000,
                                        6,
                                    )
                                    waiter_finished_event.set()

                            lock_hold_duration_ms = 10.0 if transaction_case_label == "lock-hold" else 150.0
                            if benchmark_trial_context.profiler is not None and contending_database_manager is not None:
                                benchmark_trial_context.profiler.attach_engine(contending_database_manager._database_read_engine)
                                benchmark_trial_context.profiler.attach_engine(contending_database_manager._database_write_engine)
                            with benchmark_database_manager.open_write_transaction() as database_write_transaction:
                                database_write_transaction.database_write_session.add(_build_equipment_record(6000 + benchmark_trial_index))
                                waiter_worker_thread = Thread(
                                    target=run_waiter_transaction,
                                    name="bench-db-waiter",
                                )
                                waiter_worker_thread.start()
                                time.sleep(lock_hold_duration_ms / 1000)
                            waiter_worker_thread.join(timeout=5)
                            assert waiter_finished_event.is_set() and not waiter_worker_thread.is_alive()
                            measured_phase_timings["hold_ms"] = lock_hold_duration_ms
                            measured_phase_timings["waiter_ms"] = float(waiter_timing_metrics["waiter_ms"])
                            if waiter_transaction_errors:
                                if transaction_case_label == "lock-timeout-busy":
                                    measured_phase_timings["busy"] = 1
                                return waiter_transaction_errors[0]
                            return "completed"

                    def validate_transaction_outcome(
                        transaction_probe_result,
                        *,
                        benchmark_database_manager=benchmark_database_manager,
                        benchmark_trial_index=benchmark_trial_index,
                        seed_record_count=seed_record_count,
                        transaction_case_label=transaction_case_label,
                    ) -> None:
                        """Check the committed outcome and persisted rows for this transaction case.

                        Args:
                            transaction_probe_result: Value or error code produced by the measured operation.
                            benchmark_database_manager: Manager used to verify persisted identity and rows.
                            benchmark_trial_index: Zero-based trial index encoded into inserted names.
                            seed_record_count: Number of baseline equipment rows inserted before measurement.
                            transaction_case_label: Selected transaction scenario variant.
                        """
                        if transaction_case_label == "version-conflict":
                            assert transaction_probe_result is ApplicationErrorCode.REVISION_CONFLICT
                            expected_profile_snapshots = [("Versioned", 1)]
                        elif transaction_case_label == "lock-timeout-busy":
                            assert isinstance(transaction_probe_result, AstroPhotoError)
                            assert transaction_probe_result.code is ApplicationErrorCode.DATABASE_BUSY
                            expected_profile_snapshots = [
                                ("Transaction Device 00000", 1),
                                (
                                    f"Transaction Device {6000 + benchmark_trial_index:05d}",
                                    1,
                                ),
                            ]
                        elif transaction_case_label == "lock-hold":
                            assert transaction_probe_result == "completed"
                            expected_profile_snapshots = [
                                ("Transaction Device 00000", 1),
                                (
                                    f"Transaction Device {6000 + benchmark_trial_index:05d}",
                                    1,
                                ),
                                (
                                    f"Transaction Device {7000 + benchmark_trial_index:05d}",
                                    1,
                                ),
                            ]
                        elif transaction_case_label.startswith("batch-insert-"):
                            batch_record_count = int(transaction_case_label.rsplit("-", 1)[1])
                            assert transaction_probe_result == batch_record_count
                            expected_profile_snapshots = [
                                ("Transaction Device 00000", 1),
                                *(
                                    (
                                        f"Transaction Device {10_000 + record_offset_index:05d}",
                                        1,
                                    )
                                    for record_offset_index in range(batch_record_count)
                                ),
                            ]
                        elif transaction_case_label == "read-identity":
                            assert transaction_probe_result is not None
                            expected_profile_snapshots = [
                                (f"Transaction Device {seed_record_index:05d}", 1) for seed_record_index in range(seed_record_count)
                            ]
                        elif transaction_case_label == "write-single":
                            assert transaction_probe_result == benchmark_trial_index
                            expected_profile_snapshots = [
                                *((f"Transaction Device {seed_record_index:05d}", 1) for seed_record_index in range(seed_record_count)),
                                (
                                    f"Transaction Device {5000 + benchmark_trial_index:05d}",
                                    1,
                                ),
                            ]
                        else:
                            raise AssertionError(f"Unknown transaction scenario {transaction_case_label}")
                        actual_profile_snapshots = _read_equipment_profile_snapshots(benchmark_database_manager)
                        if actual_profile_snapshots != expected_profile_snapshots:
                            raise AssertionError((actual_profile_snapshots, expected_profile_snapshots))
                        _verify_stored_database_identity(
                            benchmark_database_manager,
                            benchmark_database_manager.library_instance_id,
                        )

                    benchmark_trial_context.measure(
                        run_transaction_probe,
                        validate_record_value_callback=validate_transaction_outcome,
                        declared_check_record=f"{transaction_case_label}: identity, rows and transaction outcome are correct",
                        collected_metric_records=measured_phase_timings,
                    )
                finally:
                    try:
                        if contending_database_manager is not None:
                            contending_database_manager.close_database_engines()
                    finally:
                        benchmark_database_manager.close_benchmark_database()


def _calculate_setup_fingerprint(equipment_setup_page) -> tuple[object, ...]:
    """Return the stable count and identifier fingerprint for a setup page."""
    return (
        "setup",
        equipment_setup_page.total,
        tuple(setup_summary_entry.id for setup_summary_entry in equipment_setup_page.items),
    )


def _find_last_page_cursor(list_page_operation) -> str | None:
    """Return the last available cursor from a paginated setup query.

    Args:
        list_page_operation: Callable that lists one setup page for the supplied query.

    Returns:
        The cursor of the final non-empty page, or None when one page covers the result.
    """
    last_page_cursor = None
    while True:
        page_query_input = PageInput(
            limit=50,
            **({"after": last_page_cursor} if last_page_cursor is not None else {}),
        )
        setup_page_result = list_page_operation(page_query_input)
        if setup_page_result.next_cursor is None:
            return last_page_cursor
        last_page_cursor = setup_page_result.next_cursor


def run_equipment_queries(benchmark_scenario_context: ScenarioContext) -> None:
    """Measure equipment and setup query behavior against persisted rows.

    Args:
        benchmark_scenario_context: Scenario configuration, trial factory and output collector.
    """
    row_seed_count = int(benchmark_scenario_context.scale_parameters["rows"])
    artifact_directory_path = (Path(__file__).resolve().parents[3] / ".artifact").resolve()
    artifact_directory_path.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(
        prefix="db-equipment-",
        dir=artifact_directory_path,
    ):
        benchmark_database_manager, _ = _create_benchmark_database()
        try:
            seed_equipment(benchmark_database_manager, row_seed_count)
            equipment_access_tokens = EquipmentTokenCodec("bench", "bench")
            equipment_device_service = EquipmentProfileService(
                benchmark_database_manager,
                equipment_access_tokens,
            )
            equipment_setup_service = EquipmentSetupService(
                benchmark_database_manager,
                equipment_access_tokens,
            )
            with benchmark_database_manager.open_read_session() as database_read_session:
                camera_profile_ids = list(
                    database_read_session.scalars(
                        select(EquipmentProfileRecord.equipment_profile_id)
                        .where(EquipmentProfileRecord.equipment_profile_equipment_type == "camera")
                        .order_by(EquipmentProfileRecord.equipment_profile_id)
                        .limit(1000)
                    )
                )
                first_device_row = database_read_session.execute(
                    select(
                        EquipmentProfileRecord.equipment_profile_id,
                        EquipmentProfileRecord.equipment_profile_name,
                    )
                    .order_by(EquipmentProfileRecord.equipment_profile_id)
                    .limit(1)
                ).one()
                first_device_identifier = int(first_device_row[0])
                first_device_name = str(first_device_row[1])
            assert camera_profile_ids
            setup_record_count = max(4, row_seed_count // 4)
            with benchmark_database_manager.open_write_transaction() as database_write_transaction:
                for setup_record_index in range(setup_record_count):
                    setup_profile_name = f"Setup {setup_record_index:05d}"
                    equipment_setup_record = EquipmentSetupRecord(
                        equipment_profile_name=setup_profile_name,
                        equipment_name_key=normalize_search_name_key(setup_profile_name),
                        equipment_profile_status=("inactive" if setup_record_index % 5 == 4 else "active"),
                    )
                    database_write_transaction.database_write_session.add(equipment_setup_record)
                    database_write_transaction.database_write_session.flush()
                    database_write_transaction.database_write_session.add(
                        EquipmentSetupLinkRecord(
                            equipment_setup_id=equipment_setup_record.equipment_profile_id,
                            equipment_profile_id=camera_profile_ids[setup_record_index % len(camera_profile_ids)],
                            equipment_setup_link_role="camera",
                            equipment_setup_link_position=0,
                        )
                    )
            with benchmark_database_manager.open_read_session() as database_read_session:
                stored_profile_count = database_read_session.scalar(select(func.count()).select_from(EquipmentProfileRecord))
                stored_setup_count = database_read_session.scalar(select(func.count()).select_from(EquipmentSetupRecord))
                stored_link_count = database_read_session.scalar(select(func.count()).select_from(EquipmentSetupLinkRecord))
            assert stored_profile_count == row_seed_count
            assert stored_setup_count == setup_record_count
            assert stored_link_count == setup_record_count

            equipment_query_cases: list[tuple[str, object, object]] = []
            for equipment_scenario_definition in build_scenarios(
                equipment_device_service,
                50,
            ):
                equipment_query_input = EquipmentListInput.model_validate(equipment_scenario_definition.params)
                equipment_query_cases.append(
                    (
                        f"device-{equipment_scenario_definition.name}",
                        lambda equipment_query_input=equipment_query_input: equipment_device_service.list_equipment_profiles(
                            equipment_query_input
                        ),
                        lambda equipment_page_result, equipment_scenario_definition=equipment_scenario_definition: validate_page(
                            equipment_page_result,
                            equipment_scenario_definition,
                        ),
                    )
                )
            setup_query_cases: list[tuple[str, SetupListInput]] = [
                ("setup-default", SetupListInput(limit=50)),
                ("setup-q-hit", SetupListInput(limit=50, q="Setup")),
                ("setup-q-miss", SetupListInput(limit=50, q="NoSuchSetup")),
                ("setup-status-all", SetupListInput(limit=50, status="all")),
                (
                    "setup-sort-name",
                    SetupListInput(limit=50, sort="name", direction="asc"),
                ),
            ]
            last_page_cursor = _find_last_page_cursor(
                lambda setup_query_input: equipment_setup_service.list_setup_profiles(SetupListInput(**setup_query_input.model_dump()))
            )
            if last_page_cursor is not None:
                setup_query_cases.append(("setup-last-page", SetupListInput(limit=50, after=last_page_cursor)))
            for setup_query_label, setup_query_input in setup_query_cases:
                equipment_query_cases.append(
                    (
                        setup_query_label,
                        lambda setup_query_input=setup_query_input: equipment_setup_service.list_setup_profiles(setup_query_input),
                        lambda setup_page_result: _calculate_setup_fingerprint(setup_page_result),
                    )
                )
            first_setup_record = next(
                equipment_setup_summary
                for equipment_setup_summary in equipment_setup_service.list_setup_profiles(SetupListInput(limit=1)).items
            )
            equipment_query_cases.extend(
                [
                    (
                        "device-get-id",
                        lambda: equipment_device_service.get_equipment_profile(first_device_identifier),
                        lambda equipment_detail_result: equipment_detail_result.id,
                    ),
                    (
                        "device-get-name",
                        lambda: equipment_device_service.get_equipment_profile(first_device_name),
                        lambda equipment_detail_result: equipment_detail_result.id,
                    ),
                    (
                        "device-usage",
                        lambda: equipment_device_service.list_equipment_usage(
                            first_device_identifier,
                            EquipmentUsageInput(limit=50),
                        ),
                        lambda usage_page_result: (
                            usage_page_result.counts,
                            tuple(usage_summary_entry.id for usage_summary_entry in usage_page_result.items),
                        ),
                    ),
                    (
                        "setup-get-id",
                        lambda: equipment_setup_service.get_setup_profile(first_setup_record.id),
                        lambda setup_detail_result: (
                            setup_detail_result.id,
                            setup_detail_result.row_version,
                        ),
                    ),
                    (
                        "setup-get-name",
                        lambda: equipment_setup_service.get_setup_profile(first_setup_record.name),
                        lambda setup_detail_result: setup_detail_result.id,
                    ),
                    (
                        "setup-usage",
                        lambda: equipment_setup_service.list_setup_usage_assets(
                            first_setup_record.id,
                            SetupUsageInput(limit=50),
                        ),
                        lambda usage_page_result: (
                            usage_page_result.counts,
                            tuple(usage_summary_entry.id for usage_summary_entry in usage_page_result.items),
                        ),
                    ),
                ]
            )
            for (
                query_case_label,
                query_case_operation,
                query_case_fingerprint,
            ) in equipment_query_cases:
                expected_query_fingerprint = query_case_fingerprint(query_case_operation())
                for benchmark_trial_index in range(benchmark_scenario_context.warmup + benchmark_scenario_context.runs):
                    benchmark_trial_context = benchmark_scenario_context.trial(
                        query_case_label,
                        benchmark_trial_index,
                        is_declared_trial_warmup=benchmark_trial_index < benchmark_scenario_context.warmup,
                        declared_trial_load={"rows": row_seed_count},
                        declared_trial_database=benchmark_database_manager,
                    )
                    measured_trial_metrics: dict[str, int] = {}

                    def run_equipment_query(
                        equipment_query_operation=query_case_operation,
                        measured_trial_metrics=measured_trial_metrics,
                        *,
                        benchmark_trial_context=benchmark_trial_context,
                    ):
                        """Execute one equipment workload against the prepared database.

                        Args:
                            equipment_query_operation: Repository operation measured for this case.
                            measured_trial_metrics: Mutable metrics attached to the measurement row.
                            benchmark_trial_context: Trial profiler and measurement context.

                        Returns:
                            The service response produced by the query operation.
                        """
                        with _open_scenario_profiler_span(benchmark_trial_context):
                            equipment_query_result = equipment_query_operation()
                        measured_trial_metrics["result_rows"] = (
                            len(equipment_query_result.items) if hasattr(equipment_query_result, "items") else 1
                        )
                        return equipment_query_result

                    benchmark_trial_context.measure(
                        run_equipment_query,
                        validate_record_value_callback=lambda equipment_query_result, query_case_fingerprint=query_case_fingerprint, expected_query_fingerprint=expected_query_fingerprint: (
                            _verify_matching_values(
                                query_case_fingerprint(equipment_query_result),
                                expected_query_fingerprint,
                            )
                        ),
                        declared_check_record=f"{query_case_label}: count, identity and ordering match baseline",
                        collected_metric_records=measured_trial_metrics,
                    )
        finally:
            benchmark_database_manager.close_benchmark_database()


def _verify_matching_values(
    actual_validation_snapshot,
    expected_validation_snapshot,
) -> None:
    """Raise when two validation snapshots differ.

    Args:
        actual_validation_snapshot: Fingerprint read from the operation under test.
        expected_validation_snapshot: Fingerprint calculated from the prepared baseline.
    """
    if actual_validation_snapshot != expected_validation_snapshot:
        raise AssertionError((actual_validation_snapshot, expected_validation_snapshot))


def _verify_database_version_file(database_version_path: Path) -> None:
    """Ensure the PostgreSQL version marker exists after reopening.

    Args:
        database_version_path: Path to the persisted PostgreSQL version marker.
    """
    if not database_version_path.is_file():
        raise AssertionError("missing database version file")


def _format_utc_timestamp(timestamp_offset_seconds: int) -> str:
    """Format a deterministic UTC timestamp for synthetic rows.

    Args:
        timestamp_offset_seconds: Seconds added to the fixed benchmark base time.

    Returns:
        An ISO-8601 UTC timestamp with microsecond precision and a trailing Z.
    """
    formatted_timestamp_value = datetime(2026, 12, 19, tzinfo=UTC) + timedelta(seconds=timestamp_offset_seconds)
    return formatted_timestamp_value.isoformat(timespec="microseconds").replace(
        "+00:00",
        "Z",
    )


def create_asset_library_fixture(
    database_transaction_manager: DatabaseTransactionManager,
    storage_library_root: Path,
    asset_record_count: int,
):
    """Populate the synthetic library used by the database workload.

    Args:
        database_transaction_manager: Transaction manager receiving the seeded rows.
        storage_library_root: Root of the temporary managed-media storage layout.
        asset_record_count: Number of synthetic asset records to create.

    Returns:
        Service results and row identifiers consumed by the library benchmark.
    """
    storage_library_root.mkdir(parents=True, exist_ok=True)
    managed_media_files = ManagedMediaPaths(LibraryStorageLayout(storage_library_root))
    asset_access_tokens = AssetTokenManager("bench", "bench")
    asset_library_service = AssetLibraryService(
        database_transaction_manager,
        asset_access_tokens,
        managed_media_files,
    )

    with database_transaction_manager.open_write_transaction() as database_write_transaction:
        camera_profile_record = EquipmentProfileRecord(
            equipment_profile_name="Camera A",
            equipment_name_key="camera a",
            equipment_profile_equipment_type="camera",
            equipment_profile_product_name="ASI 2600",
        )
        filter_profile_record = EquipmentProfileRecord(
            equipment_profile_name="Ha",
            equipment_name_key="ha",
            equipment_profile_equipment_type="filter",
            equipment_profile_product_name="7nm",
        )
        optics_profile_record = EquipmentProfileRecord(
            equipment_profile_name="Refractor",
            equipment_name_key="refractor",
            equipment_profile_equipment_type="primary_optics",
            equipment_profile_product_name="80",
        )
        setup_profile_record = EquipmentSetupRecord(
            equipment_profile_name="Night rig",
            equipment_name_key="night rig",
            equipment_profile_status="active",
        )
        database_write_transaction.database_write_session.add_all(
            [
                camera_profile_record,
                filter_profile_record,
                optics_profile_record,
                setup_profile_record,
            ]
        )
        database_write_transaction.database_write_session.flush()
        database_write_transaction.database_write_session.add_all(
            [
                EquipmentSetupLinkRecord(
                    equipment_setup_id=setup_profile_record.equipment_profile_id,
                    equipment_profile_id=camera_profile_record.equipment_profile_id,
                    equipment_setup_link_role="camera",
                    equipment_setup_link_position=0,
                ),
                EquipmentSetupLinkRecord(
                    equipment_setup_id=setup_profile_record.equipment_profile_id,
                    equipment_profile_id=filter_profile_record.equipment_profile_id,
                    equipment_setup_link_role="filter",
                    equipment_setup_link_position=0,
                ),
                EquipmentSetupLinkRecord(
                    equipment_setup_id=setup_profile_record.equipment_profile_id,
                    equipment_profile_id=optics_profile_record.equipment_profile_id,
                    equipment_setup_link_role="primary_optics",
                    equipment_setup_link_position=0,
                ),
            ]
        )
        camera_profile_id = camera_profile_record.equipment_profile_id
        filter_profile_id = filter_profile_record.equipment_profile_id
        optics_profile_id = optics_profile_record.equipment_profile_id
        setup_profile_id = setup_profile_record.equipment_profile_id

    asset_media_types = ("image", "sequence", "video")
    asset_frame_types = ("light", "dark", "flat", "bias", "dark_flat", "unknown")
    asset_role_values = ("capture", "unknown", "intermediate", "result")
    staged_asset_records: list[MediaAssetRecord] = []
    for asset_record_index in range(asset_record_count):
        asset_media_type = asset_media_types[asset_record_index % 3]
        asset_role_value = (
            "master"
            if asset_media_type == "image" and asset_record_index % 13 == 0
            else asset_role_values[asset_record_index % len(asset_role_values)]
        )
        asset_frame_type = None if asset_media_type == "video" else asset_frame_types[asset_record_index % len(asset_frame_types)]
        asset_exposure_seconds = None if asset_record_index % 9 == 0 else float(30 + asset_record_index % 7) * 10.0
        asset_display_name = (
            "Duplicate Name" if asset_record_index in {1, 2} else f"NGC {asset_record_index % 17:02d} 北京 {asset_record_index:05d}"
        )
        media_asset_record = MediaAssetRecord(
            asset_media_type=asset_media_type,
            media_asset_origin=("imported", "workflow", "library_copy")[asset_record_index % 3],
            media_asset_name=asset_display_name,
            asset_name_key=normalize_search_name_key(asset_display_name),
            media_asset_role=asset_role_value,
            asset_frame_type=asset_frame_type,
            is_asset_calibrated=(True, False, None)[asset_record_index % 3],
            media_asset_target=(f"Target {asset_record_index % 9:02d}" if asset_record_index % 4 else None),
            captured_at_utc=(_format_utc_timestamp(asset_record_index) if asset_record_index % 5 else None),
            asset_exposure_seconds=asset_exposure_seconds,
            media_asset_gain=100.0 if asset_record_index % 2 else 120.0,
            media_asset_camera_id=(camera_profile_id if asset_record_index % 3 else None),
            media_asset_filter_id=(filter_profile_id if asset_record_index % 4 else None),
            primary_optics_id=optics_profile_id if asset_record_index % 5 else None,
            equipment_setup_id=setup_profile_id if asset_record_index % 6 else None,
            media_asset_notes=(f"note {asset_record_index}" if asset_record_index % 7 == 0 else None),
            asset_row_version=1,
            created_at_utc=_format_utc_timestamp(asset_record_index),
            updated_at_utc=_format_utc_timestamp(asset_record_index),
        )
        staged_asset_records.append(media_asset_record)
        if len(staged_asset_records) >= 500:
            with database_transaction_manager.open_write_transaction() as database_write_transaction:
                database_write_transaction.database_write_session.add_all(staged_asset_records)
            staged_asset_records.clear()
    if staged_asset_records:
        with database_transaction_manager.open_write_transaction() as database_write_transaction:
            database_write_transaction.database_write_session.add_all(staged_asset_records)
    with database_transaction_manager.open_read_session() as database_read_session:
        stored_asset_ids = list(
            database_read_session.scalars(select(MediaAssetRecord.media_asset_id).order_by(MediaAssetRecord.media_asset_id))
        )
    assert len(stored_asset_ids) == asset_record_count

    first_sequence_asset_id = next(
        (
            media_asset_id
            for media_asset_id, asset_media_type in _load_asset_media_types(database_transaction_manager)
            if asset_media_type == "sequence"
        ),
        None,
    )
    assert first_sequence_asset_id is not None
    first_sequence_file_records: list[ManagedFileRecord] = []
    with database_transaction_manager.open_write_transaction() as database_write_transaction:
        for media_asset_id in stored_asset_ids:
            asset_media_type = asset_media_types[media_asset_id % 3]
            file_format_name = "ser" if asset_media_type == "video" else "fits"
            managed_file_positions = (
                (0, 3, 7) if media_asset_id == first_sequence_asset_id - 1 else ((0, 2) if asset_media_type == "sequence" else (0,))
            )
            if asset_media_type == "sequence" and media_asset_id % 3:
                managed_file_positions = (0,)
            for managed_file_position in managed_file_positions:
                managed_file_stored_name = f"frame_{managed_file_position}.{file_format_name}"
                managed_file_record = ManagedFileRecord(
                    media_asset_id=media_asset_id,
                    managed_file_position=managed_file_position,
                    managed_file_original_filename=f"source_{managed_file_position}.{file_format_name}",
                    managed_file_stored_filename=managed_file_stored_name,
                    stored_name_key=managed_file_stored_name.casefold(),
                    managed_file_format=file_format_name,
                    managed_file_size_bytes=512 + media_asset_id + managed_file_position,
                    image_width_pixels=100 + media_asset_id % 10,
                    image_height_pixels=80 + media_asset_id % 10,
                    image_channel_count=3 if media_asset_id % 11 == 0 else 1,
                    managed_file_pixel_representation=("rgb" if media_asset_id % 11 == 0 else "mono"),
                    managed_file_bit_depth=16,
                    managed_file_sample_type="uint16",
                    managed_file_registered_fingerprint={
                        "size_bytes": 512 + media_asset_id + managed_file_position,
                        "modified_ns": media_asset_id + managed_file_position + 1,
                        "device": 1,
                        "inode": media_asset_id * 10 + managed_file_position + 1,
                    },
                    managed_file_media_properties={
                        "array_shape": [
                            80 + media_asset_id % 10,
                            100 + media_asset_id % 10,
                        ]
                    },
                    managed_file_conversion={
                        "source_format": file_format_name,
                        "conversion_method": "copy",
                    },
                    is_file_excluded=(
                        asset_media_type == "sequence" and managed_file_position == 3 and media_asset_id == first_sequence_asset_id - 1
                    ),
                )
                database_write_transaction.database_write_session.add(managed_file_record)
                if media_asset_id == first_sequence_asset_id - 1:
                    first_sequence_file_records.append(managed_file_record)
        database_write_transaction.database_write_session.flush()
        source_asset_id = stored_asset_ids[1]
        result_asset_id = stored_asset_ids[2]
        database_write_transaction.database_write_session.add(
            AssetSourceRecord(
                result_asset_id=result_asset_id,
                asset_source_position=0,
                source_asset_id=source_asset_id,
                source_file_id=first_sequence_file_records[0].managed_file_id,
                asset_source_summary={
                    "name": "source",
                    "media_type": "sequence",
                    "row_version": 1,
                },
            )
        )
        source_file_id = first_sequence_file_records[0].managed_file_id
    first_sequence_record = asset_library_service.read_asset_detail(first_sequence_asset_id)
    first_sequence_directory_path = managed_media_files.resolve_asset_directory(
        "sequence",
        first_sequence_record.name,
    )
    first_sequence_directory_path.mkdir(parents=True, exist_ok=True)
    with database_transaction_manager.open_read_session() as database_read_session:
        stored_sequence_files = [
            (
                managed_file_record.managed_file_id,
                managed_file_record.managed_file_position,
                managed_file_record.managed_file_stored_filename,
                managed_file_record.managed_file_size_bytes,
            )
            for managed_file_record in database_read_session.scalars(
                select(ManagedFileRecord)
                .where(ManagedFileRecord.media_asset_id == first_sequence_asset_id)
                .order_by(ManagedFileRecord.managed_file_position)
            )
        ]
        stored_source_count = database_read_session.scalar(select(func.count()).select_from(AssetSourceRecord))
    assert stored_source_count == 1
    for (
        _,
        _,
        managed_file_stored_filename,
        managed_file_size_bytes,
    ) in stored_sequence_files:
        managed_file_path = first_sequence_directory_path / managed_file_stored_filename
        managed_file_path.write_bytes(b"x" * min(managed_file_size_bytes, 1024))

    first_asset_record = asset_library_service.read_asset_detail(stored_asset_ids[0])
    combo_asset_record = asset_library_service.read_asset_detail(stored_asset_ids[min(5, asset_record_count - 1)])
    return {
        "assets": asset_library_service,
        "first_asset": first_asset_record,
        "first_sequence": first_sequence_record,
        "sequence_files": stored_sequence_files,
        "combo_asset": combo_asset_record,
        "source_id": source_asset_id,
        "result_id": result_asset_id,
        "source_file_id": source_file_id,
    }


def _load_asset_media_types(
    database_transaction_manager: DatabaseTransactionManager,
) -> list[tuple[int, str]]:
    """Read ordered asset identifiers and media types from the database.

    Args:
        database_transaction_manager: Transaction manager connected to the benchmark cluster.

    Returns:
        Ordered pairs of asset identifiers and media types.
    """
    with database_transaction_manager.open_read_session() as database_read_session:
        return [
            (media_asset_record.media_asset_id, media_asset_record.asset_media_type)
            for media_asset_record in database_read_session.scalars(select(MediaAssetRecord).order_by(MediaAssetRecord.media_asset_id))
        ]


def run_asset_library_queries(benchmark_scenario_context: ScenarioContext) -> None:
    """Measure asset-library list, detail, provenance and statistics queries.

    Args:
        benchmark_scenario_context: Scenario configuration, trial factory and output collector.
    """
    row_seed_count = int(benchmark_scenario_context.scale_parameters["rows"])
    artifact_directory_path = (Path(__file__).resolve().parents[3] / ".artifact").resolve()
    artifact_directory_path.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(
        prefix="db-library-",
        dir=artifact_directory_path,
    ) as benchmark_temporary_directory:
        benchmark_root_path = Path(benchmark_temporary_directory)
        benchmark_database_manager, _ = _create_benchmark_database()
        try:
            seeded_library_state = create_asset_library_fixture(
                benchmark_database_manager,
                benchmark_root_path / ".astrophoto",
                row_seed_count,
            )
            asset_library_service = seeded_library_state["assets"]
            first_asset_record = seeded_library_state["first_asset"]
            combo_asset_record = seeded_library_state["combo_asset"]
            first_sequence_record = seeded_library_state["first_sequence"]
            initial_asset_query = AssetQuery(limit=50)
            last_page_cursor = None
            cursor_asset_query = initial_asset_query
            while True:
                asset_page_result = asset_library_service.list_asset_summaries(cursor_asset_query)
                if asset_page_result.next_cursor is None:
                    last_page_cursor = cursor_asset_query.after if cursor_asset_query.after is not None else None
                    break
                cursor_asset_query = AssetQuery(
                    limit=50,
                    after=asset_page_result.next_cursor,
                )
            asset_queries_by_label = {
                "default": initial_asset_query,
                "q-unicode-hit": AssetQuery(limit=50, q="北京"),
                "q-miss": AssetQuery(limit=50, q="不存在目标"),
                "media-image": AssetQuery(limit=50, media_type=["image"]),
                "frame-light": AssetQuery(limit=50, frame_type=["light"]),
                "role-capture": AssetQuery(limit=50, role=["capture"]),
                "calibration-calibrated": AssetQuery(
                    limit=50,
                    calibration_state=["calibrated"],
                ),
                "camera-filter-combo": AssetQuery(
                    limit=50,
                    camera_id=combo_asset_record.camera_id,
                    filter_id=[combo_asset_record.filter_id],
                ),
                "captured-range": AssetQuery(
                    limit=50,
                    captured_from="2026-12-19T00:00:00Z",
                    captured_before="2026-12-19T00:10:00Z",
                ),
                "sort-name": AssetQuery(limit=50, sort="name", direction="asc"),
            }
            if last_page_cursor is not None:
                asset_queries_by_label["last-page"] = AssetQuery(
                    limit=50,
                    after=last_page_cursor,
                )
            library_query_cases: list[tuple[str, object, object]] = []
            for (
                query_case_label,
                selected_asset_query,
            ) in asset_queries_by_label.items():
                if query_case_label == "camera-filter-combo" and (
                    selected_asset_query.camera_id is None or not selected_asset_query.filter_id
                ):
                    continue
                library_query_cases.append(
                    (
                        query_case_label,
                        lambda selected_asset_query=selected_asset_query: asset_library_service.list_asset_summaries(selected_asset_query),
                        lambda asset_page_result: (
                            asset_page_result.total,
                            tuple(asset_summary_entry.id for asset_summary_entry in asset_page_result.items),
                        ),
                    )
                )
            library_query_cases.extend(
                [
                    (
                        "get-detail",
                        lambda: asset_library_service.read_asset_detail(first_asset_record.id),
                        lambda asset_detail_result: (
                            asset_detail_result.id,
                            asset_detail_result.file_count,
                            asset_detail_result.size_bytes,
                        ),
                    ),
                    (
                        "get-by-name",
                        lambda: asset_library_service.read_asset_detail(first_asset_record.name),
                        lambda asset_detail_result: asset_detail_result.id,
                    ),
                    (
                        "files-first-page",
                        lambda: asset_library_service.read_asset_file_page(
                            first_sequence_record.id,
                            FileQuery(
                                expected_version=first_sequence_record.row_version,
                                limit=50,
                            ),
                        ),
                        lambda file_page_result: (
                            file_page_result.total,
                            file_page_result.excluded_count,
                            tuple(managed_file_entry.file_id for managed_file_entry in file_page_result.items),
                        ),
                    ),
                    (
                        "files-sparse-position",
                        lambda: asset_library_service.read_asset_file_page(
                            first_sequence_record.id,
                            FileQuery(
                                expected_version=first_sequence_record.row_version,
                                start_position=3,
                                limit=50,
                            ),
                        ),
                        lambda sparse_file_page_result: tuple(
                            managed_file_entry.position for managed_file_entry in sparse_file_page_result.items
                        ),
                    ),
                    (
                        "provenance",
                        lambda: asset_library_service.read_asset_provenance(
                            seeded_library_state["result_id"],
                            SourceQuery(limit=50),
                        ),
                        lambda source_page_result: (
                            source_page_result.total,
                            tuple(asset_source_entry.source_asset_id for asset_source_entry in source_page_result.items),
                        ),
                    ),
                    (
                        "statistics-total",
                        lambda: asset_library_service.report_asset_statistics(AssetStatisticsQuery()),
                        lambda asset_statistics_result: (
                            asset_statistics_result.totals.asset_count,
                            asset_statistics_result.totals.file_count,
                            asset_statistics_result.totals.size_bytes,
                        ),
                    ),
                    (
                        "statistics-filter",
                        lambda: asset_library_service.report_asset_statistics(AssetStatisticsQuery(group_by="filter")),
                        lambda filter_statistics_result: tuple(
                            (
                                statistics_group_entry.filter_id,
                                statistics_group_entry.asset_count,
                            )
                            for statistics_group_entry in filter_statistics_result.groups
                        ),
                    ),
                    (
                        "statistics-frame-role",
                        lambda: asset_library_service.report_asset_statistics(AssetStatisticsQuery(group_by="frame_type_role")),
                        lambda frame_role_statistics_result: tuple(
                            (
                                statistics_group_entry.frame_type,
                                statistics_group_entry.role,
                                statistics_group_entry.asset_count,
                            )
                            for statistics_group_entry in frame_role_statistics_result.groups
                        ),
                    ),
                ]
            )

            def read_ambiguous_asset_name():
                """Return the conflict code raised for an ambiguous asset name."""
                try:
                    asset_library_service.read_asset_detail("Duplicate Name")
                except AstroPhotoError as asset_lookup_failure:
                    return asset_lookup_failure.code
                raise AssertionError("Duplicate name was not rejected")

            library_query_cases.append(
                (
                    "get-ambiguous-name",
                    read_ambiguous_asset_name,
                    lambda asset_error_code: asset_error_code,
                )
            )
            for (
                query_case_label,
                query_case_operation,
                query_case_fingerprint,
            ) in library_query_cases:
                expected_query_fingerprint = query_case_fingerprint(query_case_operation())
                for benchmark_trial_index in range(benchmark_scenario_context.warmup + benchmark_scenario_context.runs):
                    benchmark_trial_context = benchmark_scenario_context.trial(
                        query_case_label,
                        benchmark_trial_index,
                        is_declared_trial_warmup=benchmark_trial_index < benchmark_scenario_context.warmup,
                        declared_trial_load={"rows": row_seed_count, "label": query_case_label},
                        declared_trial_database=benchmark_database_manager,
                    )
                    measured_trial_metrics: dict[str, int] = {}

                    def run_library_query(
                        library_query_operation=query_case_operation,
                        measured_trial_metrics=measured_trial_metrics,
                        *,
                        benchmark_trial_context=benchmark_trial_context,
                    ):
                        """Run the selected library operation with this iteration's fixture.

                        Args:
                            library_query_operation: Repository operation measured for this case.
                            measured_trial_metrics: Mutable metrics attached to the measurement row.
                            benchmark_trial_context: Trial profiler and measurement context.

                        Returns:
                            The service response produced by the library query.
                        """
                        with _open_scenario_profiler_span(benchmark_trial_context):
                            asset_query_result = library_query_operation()
                        measured_trial_metrics["result_rows"] = len(asset_query_result.items) if hasattr(asset_query_result, "items") else 1
                        return asset_query_result

                    benchmark_trial_context.measure(
                        run_library_query,
                        validate_record_value_callback=lambda asset_query_result, query_case_fingerprint=query_case_fingerprint, expected_query_fingerprint=expected_query_fingerprint: (
                            _verify_matching_values(
                                query_case_fingerprint(asset_query_result),
                                expected_query_fingerprint,
                            )
                        ),
                        declared_check_record=f"{query_case_label}: counts, ordering, statistics and references match baseline",
                        collected_metric_records=measured_trial_metrics,
                    )
        finally:
            benchmark_database_manager.close_benchmark_database()


DATABASE_BENCHMARK_SCENARIOS = (
    Scenario(
        id="database.transactions",
        layer="database",
        business="postgresql_transactions",
        title="PostgreSQL lifecycle, transactions, batching and lock contention",
        description="Create/reopen identity, read/write transactions, batch insert windows, lock wait, busy timeout and version conflicts.",
        owner="tests/performance/database",
        entry="tests/performance/database/business.py",
        runner=run_database_transactions,
        scales={
            "smoke": {"rows": 100, "batch": 16},
            "standard": {"rows": 5000, "batch": 128},
            "large": {"rows": 50000, "batch": 128},
        },
        tags=("v02", "v05", "v08", "v09", "postgresql", "lock", "transaction"),
    ),
    Scenario(
        id="database.equipment",
        layer="database",
        business="equipment",
        title="Equipment and setup repository queries",
        description="Device and setup pagination, Unicode search, exact names, status, sorting, last-page cursors, details and usage references.",
        owner="tests/performance/database",
        entry="tests/performance/database/business.py",
        runner=run_equipment_queries,
        scales={
            "smoke": {"rows": 100},
            "standard": {"rows": 5000},
            "large": {"rows": 50000},
        },
        tags=("equipment", "setup", "pagination", "sql"),
    ),
    Scenario(
        id="database.library",
        layer="database",
        business="asset_library",
        title="Asset library, organization and statistics queries",
        description="Unicode/multi-filter search, detail, sparse frame positions, provenance, references and statistics.",
        owner="tests/performance/database",
        entry="tests/performance/database/business.py",
        runner=run_asset_library_queries,
        scales={
            "smoke": {"rows": 100},
            "standard": {"rows": 10000},
            "large": {"rows": 100000},
        },
        tags=("assets", "organization", "sql"),
    ),
)
