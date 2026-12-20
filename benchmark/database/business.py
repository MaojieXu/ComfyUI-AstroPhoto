"""Database and repository benchmarks for transactions, equipment and the asset library."""

from __future__ import annotations

import tempfile
import time
from contextlib import nullcontext
from datetime import UTC, datetime, timedelta
from pathlib import Path
from threading import Event, Thread

from sqlalchemy import select, text

from astrophoto_new.core.config import DatabaseSettings
from astrophoto_new.core.error_catalog import ErrorCode
from astrophoto_new.core.errors import AstroPhotoError
from astrophoto_new.database import Database
from astrophoto_new.database.models import (
    Asset,
    AssetSource,
    Equipment,
    EquipmentSetup,
    EquipmentSetupMember,
    ManagedFile,
)
from astrophoto_new.database.schema import create_database
from astrophoto_new.domain.equipment import name_key
from astrophoto_new.schemas.assets import (
    AssetQuery,
    AssetStatisticsQuery,
    FileQuery,
    RelationQuery,
    SourceQuery,
)
from astrophoto_new.schemas.equipment import EquipmentCreate, EquipmentListInput, EquipmentPatch
from astrophoto_new.schemas.equipment_common import EquipmentUsageInput, PageInput
from astrophoto_new.schemas.equipment_setup import SetupListInput, SetupUsageInput
from astrophoto_new.schemas.projects import AddAssets, ProjectCreate, ProjectQuery
from astrophoto_new.services.assets import AssetService, AssetTokens
from astrophoto_new.services.equipment.devices import EquipmentService
from astrophoto_new.services.equipment.setups import EquipmentSetupService
from astrophoto_new.services.equipment.tokens import EquipmentTokens
from astrophoto_new.services.projects import ProjectService
from astrophoto_new.storage.layout import StorageLayout
from astrophoto_new.storage.media import ManagedMediaFiles
from benchmark.support.equipment import build_scenarios, seed_equipment, validate_page
from benchmark.support.scenario import Scenario, ScenarioContext


def _scope(trial):
    return trial.profiler.span("scenario.total", category="scenario") if trial.profiler is not None else nullcontext()


def _new_database(root: Path, *, busy_timeout: float = 3.0) -> tuple[Database, Path]:
    root.mkdir(parents=True, exist_ok=True)
    path = root / "bench.sqlite3"
    create_database(path, "bench")
    settings = DatabaseSettings(busy_timeout_seconds=busy_timeout)
    return Database(path, instance_id="bench", settings=settings), path


def _equipment(index: int) -> Equipment:
    name = f"Transaction Device {index:05d}"
    return Equipment(
        name=name,
        name_key=name_key(name),
        equipment_type="camera",
        product_name="ASI 2600",
        status="active",
    )


def run_transactions(context: ScenarioContext) -> None:
    rows = int(context.scale_parameters["rows"])
    batch = int(context.scale_parameters["batch"])
    batch_sizes = tuple(dict.fromkeys((1, 8, min(32, batch), batch)))
    variants = (
        "create-reopen-read",
        "read-identity",
        "write-single",
        *(f"batch-insert-{size}" for size in batch_sizes),
        "lock-hold",
        "lock-timeout-busy",
        "version-conflict",
    )
    if context.mode == "trace":
        variants = ("lock-hold",)
    artifact_root = (Path(__file__).resolve().parents[2] / ".artifact").resolve()
    artifact_root.mkdir(parents=True, exist_ok=True)
    for label in variants:
        for index in range(context.warmup + context.runs):
            warmup = index < context.warmup
            with tempfile.TemporaryDirectory(prefix="db-tx-bench-", dir=artifact_root) as temporary:
                root = Path(temporary)
                if label == "create-reopen-read":
                    trial = context.trial(label, index, warmup=warmup, load={"operation": label})
                    phases: dict[str, float | int] = {}
                    state: dict[str, Database | None] = {"db": None}

                    def create_operation():
                        path = root / "bench.sqlite3"
                        started = time.perf_counter()
                        create_database(path, "bench")
                        created = time.perf_counter()
                        phases["create_ms"] = (created - started) * 1000
                        first = Database(path, instance_id="bench")
                        if trial.profiler is not None:
                            trial.profiler.attach_engine(first._reader)
                            trial.profiler.attach_engine(first._writer)
                        opened = time.perf_counter()
                        with first.read() as session:
                            assert session.scalar(text("SELECT 1")) == 1
                        read_done = time.perf_counter()
                        first.close()
                        second = Database(path, instance_id="bench")
                        if trial.profiler is not None:
                            trial.profiler.attach_engine(second._reader)
                            trial.profiler.attach_engine(second._writer)
                        reopened = time.perf_counter()
                        with second.read() as session:
                            assert session.scalar(text("SELECT 1")) == 1
                        second_read = time.perf_counter()
                        state["db"] = second
                        phases["open_ms"] = (opened - created) * 1000
                        phases["first_read_ms"] = (read_done - opened) * 1000
                        phases["reopen_ms"] = (reopened - read_done) * 1000
                        phases["second_read_ms"] = (second_read - reopened) * 1000
                        return path

                    try:
                        trial.measure(
                            create_operation,
                            validate=lambda path: _assert_path(path),
                            check="create, read, close and reopen preserve storage identity",
                            metrics=phases,
                        )
                    finally:
                        if state["db"] is not None:
                            state["db"].close()
                    continue

                busy_timeout = 0.01 if label == "lock-timeout-busy" else 3.0
                database, database_path = _new_database(root, busy_timeout=busy_timeout)
                waiter_database: Database | None = None
                try:
                    if label in {"read-identity", "write-single"}:
                        with database.write() as tx:
                            for offset in range(min(rows, 100)):
                                tx.session.add(_equipment(offset))
                    elif label.startswith("batch-insert-"):
                        with database.write() as tx:
                            tx.session.add(_equipment(0))
                    elif label == "version-conflict":
                        service = EquipmentService(database, EquipmentTokens("bench", "bench"))
                        existing = service.create(
                            EquipmentCreate(name="Versioned", product_name="ASI 2600", equipment_type="camera")
                        ).result
                    elif label in {"lock-hold", "lock-timeout-busy"}:
                        with database.write() as tx:
                            tx.session.add(_equipment(0))
                        waiter_database = Database(
                            database_path,
                            instance_id="bench",
                            settings=DatabaseSettings(busy_timeout_seconds=busy_timeout),
                        )
                    trial = context.trial(label, index, warmup=warmup, load={"operation": label, "rows": rows}, database=database)
                    phases = {}

                    def operation():
                        with _scope(trial):
                            if label == "read-identity":
                                with database.read() as session:
                                    count = session.scalar(select(Equipment.id).limit(1))
                                    assert count is not None
                                return count
                            if label == "write-single":
                                with database.write() as tx:
                                    tx.session.add(_equipment(5000 + index))
                                return index
                            if label.startswith("batch-insert-"):
                                size = int(label.rsplit("-", 1)[1])
                                phases["inserted_rows"] = size
                                with database.write() as tx:
                                    tx.session.add_all([_equipment(10_000 + offset) for offset in range(size)])
                                return size
                            if label == "version-conflict":
                                try:
                                    service.update(
                                        existing.id,
                                        EquipmentPatch(expected_version=existing.row_version + 10, notes="stale"),
                                    )
                                except AstroPhotoError as exc:
                                    phases["error_code"] = 0
                                    return exc.code
                                raise AssertionError("stale version was accepted")
                            outcome: dict[str, object] = {}
                            waiter_error: list[BaseException] = []
                            finished = Event()

                            def waiter() -> None:
                                started_wait = time.perf_counter()
                                try:
                                    assert waiter_database is not None
                                    with waiter_database.write() as tx:
                                        tx.session.add(_equipment(7000 + index))
                                except BaseException as exc:
                                    waiter_error.append(exc)
                                finally:
                                    outcome["waiter_ms"] = round((time.perf_counter() - started_wait) * 1000, 6)
                                    finished.set()

                            hold_ms = 10.0 if label == "lock-hold" else 150.0
                            if trial.profiler is not None and waiter_database is not None:
                                trial.profiler.attach_engine(waiter_database._reader)
                                trial.profiler.attach_engine(waiter_database._writer)
                            with database.write() as tx:
                                tx.session.add(_equipment(6000 + index))
                                thread = Thread(target=waiter, name="bench-db-waiter")
                                thread.start()
                                time.sleep(hold_ms / 1000)
                            thread.join(timeout=5)
                            assert finished.is_set() and not thread.is_alive()
                            phases["hold_ms"] = hold_ms
                            phases["waiter_ms"] = float(outcome["waiter_ms"])
                            if waiter_error:
                                if label == "lock-timeout-busy":
                                    phases["busy"] = 1
                                return waiter_error[0]
                            return "completed"

                    def validate(result) -> None:
                        if label == "version-conflict":
                            assert result is ErrorCode.REVISION_CONFLICT
                        elif label == "lock-timeout-busy":
                            assert isinstance(result, AstroPhotoError) and result.code is ErrorCode.DATABASE_BUSY
                        elif label == "lock-hold":
                            assert result == "completed"
                        elif label.startswith("batch-insert-"):
                            size = int(label.rsplit("-", 1)[1])
                            with database.read() as session:
                                assert session.scalar(select(Equipment.id).where(Equipment.id > 0)) is not None
                            assert result == size
                        else:
                            assert result is not None
                        if label == "lock-timeout-busy":
                            phases["busy"] = 1

                    trial.measure(
                        operation,
                        validate=validate,
                        check=f"{label}: transaction result and outcome are correct",
                        metrics=phases,
                    )
                finally:
                    if waiter_database is not None:
                        waiter_database.close()
                    database.close()


def _setup_fingerprint(page) -> tuple[object, ...]:
    return ("setup", page.total, tuple(item.id for item in page.items))


def _last_cursor(call) -> str | None:
    after = None
    while True:
        query = PageInput(limit=50, **({"after": after} if after is not None else {}))
        page = call(query)
        if page.next_cursor is None:
            return after
        after = page.next_cursor


def run_equipment(context: ScenarioContext) -> None:
    count = int(context.scale_parameters["rows"])
    artifact_root = (Path(__file__).resolve().parents[2] / ".artifact").resolve()
    artifact_root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="db-equipment-", dir=artifact_root) as temporary:
        database, _path = _new_database(Path(temporary))
        try:
            seed_equipment(database, count)
            tokens = EquipmentTokens("bench", "bench")
            devices = EquipmentService(database, tokens)
            setups = EquipmentSetupService(database, tokens)
            with database.read() as session:
                camera_ids = list(
                    session.scalars(select(Equipment.id).where(Equipment.equipment_type == "camera").order_by(Equipment.id).limit(1000))
                )
                first_device_row = session.execute(select(Equipment.id, Equipment.name).order_by(Equipment.id).limit(1)).one()
                first_device_id, first_device_name = int(first_device_row[0]), str(first_device_row[1])
            assert camera_ids
            setup_count = max(4, count // 4)
            with database.write() as tx:
                for setup_index in range(setup_count):
                    setup = EquipmentSetup(
                        name=f"Setup {setup_index:05d}",
                        name_key=name_key(f"Setup {setup_index:05d}"),
                        status="inactive" if setup_index % 5 == 4 else "active",
                    )
                    tx.session.add(setup)
                    tx.session.flush()
                    tx.session.add(
                        EquipmentSetupMember(
                            setup_id=setup.id,
                            equipment_id=camera_ids[setup_index % len(camera_ids)],
                            role="camera",
                            position=0,
                        )
                    )
            query_cases: list[tuple[str, object, object]] = []
            for scenario in build_scenarios(devices, 50):
                query = EquipmentListInput.model_validate(scenario.params)
                query_cases.append(
                    (
                        f"device-{scenario.name}",
                        lambda query=query: devices.list(query),
                        lambda page, scenario=scenario: validate_page(page, scenario),
                    )
                )
            setup_query_cases: list[tuple[str, SetupListInput]] = [
                ("setup-default", SetupListInput(limit=50)),
                ("setup-q-hit", SetupListInput(limit=50, q="Setup")),
                ("setup-q-miss", SetupListInput(limit=50, q="NoSuchSetup")),
                ("setup-status-all", SetupListInput(limit=50, status="all")),
                ("setup-sort-name", SetupListInput(limit=50, sort="name", direction="asc")),
            ]
            last_after = _last_cursor(lambda query: setups.list(SetupListInput(**query.model_dump())))
            if last_after is not None:
                setup_query_cases.append(("setup-last-page", SetupListInput(limit=50, after=last_after)))
            for label, query in setup_query_cases:
                query_cases.append(
                    (
                        label,
                        lambda query=query: setups.list(query),
                        lambda page: _setup_fingerprint(page),
                    )
                )
            first_setup = next(item for item in setups.list(SetupListInput(limit=1)).items)
            query_cases.extend(
                [
                    ("device-get-id", lambda: devices.get(first_device_id), lambda value: value.id),
                    ("device-get-name", lambda: devices.get(first_device_name), lambda value: value.id),
                    (
                        "device-usage",
                        lambda: devices.usage(first_device_id, EquipmentUsageInput(limit=50)),
                        lambda page: (page.counts, tuple(item.id for item in page.items)),
                    ),
                    ("setup-get-id", lambda: setups.get(first_setup.id), lambda value: (value.id, value.row_version)),
                    ("setup-get-name", lambda: setups.get(first_setup.name), lambda value: value.id),
                    (
                        "setup-usage",
                        lambda: setups.usage(first_setup.id, SetupUsageInput(limit=50)),
                        lambda page: (page.counts, tuple(item.id for item in page.items)),
                    ),
                ]
            )
            for label, call, fingerprint in query_cases:
                expected = fingerprint(call())
                for index in range(context.warmup + context.runs):
                    trial = context.trial(
                        label,
                        index,
                        warmup=index < context.warmup,
                        load={"rows": count},
                        database=database,
                    )
                    metrics: dict[str, int] = {}

                    def operation(call=call, metrics=metrics):
                        with _scope(trial):
                            result = call()
                        metrics["result_rows"] = len(result.items) if hasattr(result, "items") else 1
                        return result

                    trial.measure(
                        operation,
                        validate=lambda result, fingerprint=fingerprint, expected=expected: _assert_equal(fingerprint(result), expected),
                        check=f"{label}: count, identity and ordering match baseline",
                        metrics=metrics,
                    )
        finally:
            database.close()


def _assert_equal(actual, expected) -> None:
    if actual != expected:
        raise AssertionError((actual, expected))


def _assert_path(path: Path) -> None:
    if not path.is_file():
        raise AssertionError("missing database")


def _ts(offset: int) -> str:
    value = datetime(2026, 12, 19, tzinfo=UTC) + timedelta(seconds=offset)
    return value.isoformat(timespec="microseconds").replace("+00:00", "Z")


def _seed_library(database: Database, storage_root: Path, count: int):
    storage_root.mkdir(parents=True, exist_ok=True)
    files = ManagedMediaFiles(StorageLayout(storage_root))
    tokens = AssetTokens("bench", "bench")
    assets_service = AssetService(database, tokens, files)
    projects_service = ProjectService(database, tokens)

    with database.write() as tx:
        camera = Equipment(name="Camera A", name_key="camera a", equipment_type="camera", product_name="ASI 2600")
        filter_device = Equipment(name="Ha", name_key="ha", equipment_type="filter", product_name="7nm")
        optics = Equipment(name="Refractor", name_key="refractor", equipment_type="primary_optics", product_name="80")
        setup = EquipmentSetup(name="Night rig", name_key="night rig", status="active")
        tx.session.add_all([camera, filter_device, optics, setup])
        tx.session.flush()
        tx.session.add_all(
            [
                EquipmentSetupMember(setup_id=setup.id, equipment_id=camera.id, role="camera", position=0),
                EquipmentSetupMember(setup_id=setup.id, equipment_id=filter_device.id, role="filter", position=0),
                EquipmentSetupMember(setup_id=setup.id, equipment_id=optics.id, role="primary_optics", position=0),
            ]
        )
        camera_id, filter_id, optics_id, setup_id = camera.id, filter_device.id, optics.id, setup.id

    media_types = ("image", "sequence", "video")
    frame_types = ("light", "dark", "flat", "bias", "dark_flat", "unknown")
    roles = ("capture", "unknown", "intermediate", "result")
    assets: list[Asset] = []
    for index in range(count):
        media_type = media_types[index % 3]
        role = "master" if media_type == "image" and index % 13 == 0 else roles[index % len(roles)]
        frame_type = None if media_type == "video" else frame_types[index % len(frame_types)]
        exposure = None if index % 9 == 0 else float(30 + index % 7) * 10.0
        asset_name = "Duplicate Name" if index in {1, 2} else f"NGC {index % 17:02d} 北京 {index:05d}"
        asset = Asset(
            media_type=media_type,
            origin=("imported", "workflow", "library_copy")[index % 3],
            name=asset_name,
            name_key=name_key(asset_name),
            role=role,
            frame_type=frame_type,
            is_calibrated=(True, False, None)[index % 3],
            target=f"Target {index % 9:02d}" if index % 4 else None,
            captured_at_utc=_ts(index) if index % 5 else None,
            exposure_s=exposure,
            gain=100.0 if index % 2 else 120.0,
            camera_id=camera_id if index % 3 else None,
            filter_id=filter_id if index % 4 else None,
            primary_optics_id=optics_id if index % 5 else None,
            equipment_setup_id=setup_id if index % 6 else None,
            notes=f"note {index}" if index % 7 == 0 else None,
            row_version=1,
            created_at_utc=_ts(index),
            updated_at_utc=_ts(index),
        )
        assets.append(asset)
        if len(assets) >= 500:
            with database.write() as chunk_tx:
                chunk_tx.session.add_all(assets)
            assets.clear()
    if assets:
        with database.write() as tx:
            tx.session.add_all(assets)
    with database.read() as session:
        ids = list(session.scalars(select(Asset.id).order_by(Asset.id)))
    assert len(ids) == count

    first_sequence_id = next(
        (asset_id for asset_id, media_type in _asset_types(database) if media_type == "sequence"),
        None,
    )
    assert first_sequence_id is not None
    first_sequence_files: list[ManagedFile] = []
    with database.write() as tx:
        for position, index in enumerate(ids):
            media_type = media_types[index % 3]
            format_name = "ser" if media_type == "video" else "fits"
            positions = (0, 3, 7) if index == first_sequence_id - 1 else ((0, 2) if media_type == "sequence" else (0,))
            if media_type == "sequence" and index % 3:
                positions = (0,)
            for sequence_position in positions:
                stored = f"frame_{sequence_position}.{format_name}"
                row = ManagedFile(
                    asset_id=index,
                    position=sequence_position,
                    original_filename=f"source_{sequence_position}.{format_name}",
                    stored_filename=stored,
                    stored_name_key=stored.casefold(),
                    file_format=format_name,
                    size_bytes=512 + index + sequence_position,
                    width=100 + index % 10,
                    height=80 + index % 10,
                    channels=3 if index % 11 == 0 else 1,
                    pixel_representation="rgb" if index % 11 == 0 else "mono",
                    bit_depth=16,
                    sample_type="uint16",
                    registered_fingerprint={
                        "size_bytes": 512 + index + sequence_position,
                        "modified_ns": index + sequence_position + 1,
                        "device": 1,
                        "inode": index * 10 + sequence_position + 1,
                    },
                    media_properties={"array_shape": [80 + index % 10, 100 + index % 10]},
                    conversion={"source_format": format_name, "conversion_method": "copy"},
                    excluded=media_type == "sequence" and sequence_position == 3 and index == first_sequence_id - 1,
                )
                tx.session.add(row)
                if index == first_sequence_id - 1:
                    first_sequence_files.append(row)
        tx.session.flush()
        source_id = ids[1]
        result_id = ids[2]
        tx.session.add(
            AssetSource(
                result_asset_id=result_id,
                position=0,
                source_asset_id=source_id,
                source_file_id=first_sequence_files[0].id,
                source_summary={"name": "source", "media_type": "sequence", "row_version": 1},
            )
        )
        source_file_id = first_sequence_files[0].id
    first_asset = assets_service.get(ids[0])
    first_sequence = assets_service.get(first_sequence_id)
    first_actual = files.asset_directory("sequence", first_sequence.name)
    first_actual.mkdir(parents=True, exist_ok=True)
    with database.read() as session:
        sequence_files = [
            (row.id, row.position, row.stored_filename, row.size_bytes)
            for row in session.scalars(select(ManagedFile).where(ManagedFile.asset_id == first_sequence_id).order_by(ManagedFile.position))
        ]
    for _file_id, _position, stored_filename, size_bytes in sequence_files:
        (first_actual / stored_filename).write_bytes(b"x" * min(size_bytes, 1024))


    project = projects_service.create(ProjectCreate(name="M31 项目")).result
    child = next(folder.id for folder in project.folders if folder.name == "原始素材")
    projects_service.add_assets(project.id, project.root_folder_id, AddAssets(expected_version=1, asset_ids=ids[:20]))
    project = projects_service.get(project.id)
    projects_service.add_assets(project.id, child, AddAssets(expected_version=project.row_version, asset_ids=[ids[0]]))
    other_project = projects_service.create(ProjectCreate(name="M42")).result
    projects_service.add_assets(other_project.id, other_project.root_folder_id, AddAssets(expected_version=1, asset_ids=[ids[0]]))
    project = projects_service.get(project.id)
    other_project = projects_service.get(other_project.id)
    first_asset = assets_service.get(ids[0])
    first_sequence = assets_service.get(first_sequence_id)
    combo_asset = assets_service.get(ids[min(5, count - 1)])
    return {
        "assets": assets_service,
        "projects": projects_service,
        "first_asset": first_asset,
        "first_sequence": first_sequence,
        "sequence_files": sequence_files,
        "combo_asset": combo_asset,
        "project": project,
        "other_project": other_project,
        "child": child,
        "source_id": source_id,
        "result_id": result_id,
        "source_file_id": source_file_id,
    }


def _asset_types(database: Database) -> list[tuple[int, str]]:
    with database.read() as session:
        return [(row.id, row.media_type) for row in session.scalars(select(Asset).order_by(Asset.id))]


def run_library(context: ScenarioContext) -> None:
    count = int(context.scale_parameters["rows"])
    artifact_root = (Path(__file__).resolve().parents[2] / ".artifact").resolve()
    artifact_root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="db-library-", dir=artifact_root) as temporary:
        root = Path(temporary)
        database, _path = _new_database(root)
        try:
            state = _seed_library(database, root / ".astrophoto", count)
            service = state["assets"]
            projects = state["projects"]
            first = state["first_asset"]
            combo = state["combo_asset"]
            sequence = state["first_sequence"]
            project = state["project"]
            other_project = state["other_project"]
            child = state["child"]
            query = AssetQuery(limit=50)
            last_after = None
            cursor_query = query
            while True:
                page = service.list(cursor_query)
                if page.next_cursor is None:
                    last_after = cursor_query.after if cursor_query.after is not None else None
                    break
                cursor_query = AssetQuery(limit=50, after=page.next_cursor)
            cases: list[tuple[str, object, object]] = []
            list_queries = {
                "default": query,
                "q-unicode-hit": AssetQuery(limit=50, q="北京"),
                "q-miss": AssetQuery(limit=50, q="不存在目标"),
                "media-image": AssetQuery(limit=50, media_type=["image"]),
                "frame-light": AssetQuery(limit=50, frame_type=["light"]),
                "role-capture": AssetQuery(limit=50, role=["capture"]),
                "calibration-calibrated": AssetQuery(limit=50, calibration_state=["calibrated"]),
                "camera-filter-combo": AssetQuery(limit=50, camera_id=combo.camera_id, filter_id=[combo.filter_id]),
                "captured-range": AssetQuery(
                    limit=50,
                    captured_from="2026-12-19T00:00:00Z",
                    captured_before="2026-12-19T00:10:00Z",
                ),
                "sort-name": AssetQuery(limit=50, sort="name", direction="asc"),
                "project": AssetQuery(limit=50, project_id=project.id),
                "project-folder": AssetQuery(limit=50, project_folder_id=child),
            }
            if last_after is not None:
                list_queries["last-page"] = AssetQuery(limit=50, after=last_after)
            for label, query_value in list_queries.items():
                if label == "camera-filter-combo" and (query_value.camera_id is None or not query_value.filter_id):
                    continue
                cases.append(
                    (
                        label,
                        lambda query_value=query_value: service.list(query_value),
                        lambda page: (page.total, tuple(item.id for item in page.items)),
                    )
                )
            cases.extend(
                [
                    ("get-detail", lambda: service.get(first.id), lambda value: (value.id, value.file_count, value.size_bytes)),
                    ("get-by-name", lambda: service.get(first.name), lambda value: value.id),
                    (
                        "files-first-page",
                        lambda: service.files(sequence.id, FileQuery(expected_version=sequence.row_version, limit=50)),
                        lambda page: (page.total, page.excluded_count, tuple(item.file_id for item in page.items)),
                    ),
                    (
                        "files-sparse-position",
                        lambda: service.files(
                            sequence.id,
                            FileQuery(expected_version=sequence.row_version, start_position=3, limit=50),
                        ),
                        lambda page: tuple(item.position for item in page.items),
                    ),
                    (
                        "provenance",
                        lambda: service.provenance(state["result_id"], SourceQuery(limit=50)),
                        lambda page: (page.total, tuple(item.source_asset_id for item in page.items)),
                    ),
                    (
                        "project-references",
                        lambda: service.references(first.id, RelationQuery(relation="project", limit=50)),
                        lambda page: (page.total, tuple(item.reference_id for item in page.items)),
                    ),
                    (
                        "statistics-total",
                        lambda: service.statistics(AssetStatisticsQuery()),
                        lambda value: (value.totals.asset_count, value.totals.file_count, value.totals.size_bytes),
                    ),
                    (
                        "statistics-filter",
                        lambda: service.statistics(AssetStatisticsQuery(group_by="filter")),
                        lambda value: tuple((item.filter_id, item.asset_count) for item in value.groups),
                    ),
                    (
                        "statistics-frame-role",
                        lambda: service.statistics(AssetStatisticsQuery(group_by="frame_type_role")),
                        lambda value: tuple((item.frame_type, item.role, item.asset_count) for item in value.groups),
                    ),
                    (
                        "statistics-project",
                        lambda: service.statistics(AssetStatisticsQuery(project_id=project.id)),
                        lambda value: value.totals.asset_count,
                    ),
                    ("projects-list", lambda: projects.list(ProjectQuery(limit=50)), lambda page: (page.total, tuple(i.id for i in page.items))),
                    ("project-get", lambda: projects.get(project.id), lambda value: (value.id, value.asset_count, value.row_version)),
                    ("project-other-get", lambda: projects.get(other_project.id), lambda value: value.asset_count),
                ]
            )

            def ambiguous_name():
                try:
                    service.get("Duplicate Name")
                except AstroPhotoError as exc:
                    return exc.code
                raise AssertionError("Duplicate name was not rejected")

            cases.append(("get-ambiguous-name", ambiguous_name, lambda value: value))
            for label, call, fingerprint in cases:
                expected = fingerprint(call())
                for index in range(context.warmup + context.runs):
                    trial = context.trial(
                        label,
                        index,
                        warmup=index < context.warmup,
                        load={"rows": count, "label": label},
                        database=database,
                    )
                    metrics: dict[str, int] = {}

                    def operation(call=call, metrics=metrics):
                        with _scope(trial):
                            result = call()
                        metrics["result_rows"] = len(result.items) if hasattr(result, "items") else 1
                        return result

                    trial.measure(
                        operation,
                        validate=lambda result, fingerprint=fingerprint, expected=expected: _assert_equal(fingerprint(result), expected),
                        check=f"{label}: counts, ordering, statistics and references match baseline",
                        metrics=metrics,
                    )
        finally:
            database.close()


SCENARIOS = (
    Scenario(
        id="database.transactions",
        layer="database",
        business="sqlite_transactions",
        title="SQLite lifecycle, transactions, batching and lock contention",
        description="Create/reopen identity, read/write transactions, batch insert windows, lock wait, busy timeout and version conflicts.",
        owner="benchmark/database",
        entry="benchmark/database/business.py",
        runner=run_transactions,
        scales={
            "smoke": {"rows": 100, "batch": 16},
            "standard": {"rows": 5000, "batch": 128},
            "large": {"rows": 50000, "batch": 128},
        },
        tags=("v02", "v05", "v08", "v09", "sqlite", "lock", "transaction"),
    ),
    Scenario(
        id="database.equipment",
        layer="database",
        business="equipment",
        title="Equipment and setup repository queries",
        description="Device and setup pagination, Unicode search, exact names, status, sorting, last-page cursors, details and usage references.",
        owner="benchmark/database",
        entry="benchmark/database/business.py",
        runner=run_equipment,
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
        description="Unicode/multi-filter search, detail, sparse frame positions, provenance, references, projects and statistics.",
        owner="benchmark/database",
        entry="benchmark/database/business.py",
        runner=run_library,
        scales={
            "smoke": {"rows": 100},
            "standard": {"rows": 10000},
            "large": {"rows": 100000},
        },
        tags=("assets", "organization", "project", "sql"),
    ),
)
