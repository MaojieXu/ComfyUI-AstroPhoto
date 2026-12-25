"""Single-FITS scenario for the progressive profiler."""

import argparse
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import numpy
import psutil
from astropy.io import fits

sys.path.insert(0, str(Path(__file__).resolve().parents[5] / ".agents/skills/performance-analysis/scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parents[5] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parents[5]))
from perf_resources import Sampler
from perf_tree import cli, read, save
from tests.support.postgres import open_postgres_connection

performance_test_directory_path = Path(__file__).resolve().parent
repository_root_path = performance_test_directory_path.parents[4]
host_repository_root_path = repository_root_path.parents[1]
IMPORT_SOURCE_IMAGE_PATH = Path(
    r"C:\Users\Administrator\Desktop\测试数据\NGC 7000\NA Nebula DSW - Hdrz57x600.fit"
)
IMPORT_SCENARIO_NAME = "fits-import"
DIRECT_IMPORT_SCENARIO_NAME = "fits-direct"
IS_DIRECT_IMPORT_MODE_ENABLED = False
IMPORT_PERFORMANCE_OBJECTIVES = {"latency"}
UI_SOURCE_PREFIX = (
    "src/frontend/src/features/assets/composables/useAssetImport"
)
MEDIA_API_SOURCE_PATH = "src/astrophoto/api/routes/media.py"
MEDIA_IMPORT_SOURCE_PREFIX = "src/astrophoto/services/media/imports/"


def build_import_contract():
    """Build the source identity, expected shape, and completion contract.

    Returns:
        Contract dictionary describing the import input and expected end state.
    """
    source_stat_result = IMPORT_SOURCE_IMAGE_PATH.stat()
    return dict(
        identity=[
            source_stat_result.st_size,
            source_stat_result.st_mtime_ns,
            source_stat_result.st_dev,
            source_stat_result.st_ino,
        ],
        shape=[1, 5008, 6652, 1],
        dtype="float32",
        pixels="exact",
        end="visible asset row",
    )


def check_import_preflight(expanded_plan_entries):
    """Validate requested expansion boundaries for the import scenario.

    Args:
        expanded_plan_entries: Expansion boundary names requested for this run.
    """
    supported_boundary_names = {
        "upload",
        "row",
        "background",
        "details",
        "form",
        "form.render",
        "form.render.fields",
        "background.batch.mkdir",
        "background.batch.preparing",
        "background.batch.register",
        "preview",
        "submit",
        "upload.stream",
        "upload.finish",
        "background.batch",
        "background.complete",
        "background.batch.stage",
        "upload.stream.dispatch",
    }
    if IS_DIRECT_IMPORT_MODE_ENABLED:
        supported_boundary_names = {
            supported_boundary_name
            for supported_boundary_name in supported_boundary_names
            if not supported_boundary_name.startswith("upload")
        }
    if missing_boundary_names := set(expanded_plan_entries) - supported_boundary_names:
        raise ValueError(
            f"Add source boundaries before running: {sorted(missing_boundary_names)}"
        )


def run_import_scenario(experiment_folder_path, expanded_plan_entries):
    """Launch one isolated import run and recover its timeline.

    Args:
        experiment_folder_path: Experiment epoch folder that receives recorded evidence.
        expanded_plan_entries: Expansion boundary names requested for this run.
    """
    launch_isolated_session(
        experiment_folder_path,
        IMPORT_SOURCE_IMAGE_PATH,
        "direct" if IS_DIRECT_IMPORT_MODE_ENABLED else "browser",
    )
    recover_import_scenario(experiment_folder_path, expanded_plan_entries)


def launch_isolated_session(
    experiment_folder_path,
    sample_image_path,
    launch_mode_name,
    sampler_factory_callback=Sampler,
):
    """Launch the isolated host and browser driver while sampling both processes.

    Args:
        experiment_folder_path: Experiment epoch folder receiving launch evidence.
        sample_image_path: Source FITS image path passed to the browser driver.
        launch_mode_name: Launch mode selecting direct, browser, or tune behavior.
        sampler_factory_callback: Factory creating the resource sampler for host and driver.
    """
    isolated_workspace_path = experiment_folder_path.parent.parent / (
        "image-"
        + experiment_folder_path.parent.name
        + "-"
        + experiment_folder_path.name
    )
    if isolated_workspace_path.exists():
        raise FileExistsError(isolated_workspace_path)
    save(experiment_folder_path / "work.json", isolated_workspace_path.name)
    launch_environment_values = os.environ.copy()
    launch_environment_values.pop("PYTHONPATH", None)
    launch_environment_values["ASTROPHOTO_IMPORT_PLAN"] = str(
        experiment_folder_path / "plan.json"
    )
    if launch_mode_name == "tune":
        launch_environment_values["ASTROPHOTO_TUNE_PLAN"] = (
            launch_environment_values["ASTROPHOTO_IMPORT_PLAN"]
        )
    else:
        launch_environment_values.pop("ASTROPHOTO_TUNE_PLAN", None)
    with (experiment_folder_path / "host.log").open(
        "w", encoding="utf8"
    ) as host_log_stream:
        isolated_host_process = subprocess.Popen(
            [
                host_repository_root_path / ".venv/Scripts/python.exe",
                "-B",
                performance_test_directory_path / "image_host.py",
                isolated_workspace_path,
                "--tree",
            ],
            cwd=repository_root_path,
            env=launch_environment_values,
            stdout=host_log_stream,
            stderr=subprocess.STDOUT,
        )
    try:
        for _poll_attempt_index in range(360):
            if isolated_host_process.poll() is not None:
                raise RuntimeError("Isolated host failed to start")
            try:
                with urllib.request.urlopen(
                    "http://127.0.0.1:18193/object_info/AstroPhotoImageSource",
                    timeout=0.5,
                ) as http_response_object:
                    is_node_ready = "AstroPhotoImageSource" in json.load(
                        http_response_object
                    )
                recorded_host_pid = json.loads(
                    (isolated_workspace_path / "events.jsonl")
                    .read_text(encoding="utf8")
                    .splitlines()[0]
                )[2]
                owner_process_record = psutil.Process(isolated_host_process.pid)
                if is_node_ready and recorded_host_pid in [
                    candidate_process_record.pid
                    for candidate_process_record in [
                        owner_process_record,
                        *owner_process_record.children(recursive=True),
                    ]
                ]:
                    listening_port_numbers = {
                        network_connection_record.laddr.port
                        for network_connection_record in psutil.Process(
                            recorded_host_pid
                        ).net_connections()
                        if network_connection_record.status == "LISTEN"
                    }
                    if listening_port_numbers >= {18193, 18769}:
                        break
            except (OSError, IndexError, json.JSONDecodeError):
                pass
            time.sleep(0.25)
        else:
            raise TimeoutError("Isolated host did not become ready")

        browser_script_name = (
            "image_atoms.mjs" if launch_mode_name == "tune" else "import_flow.mjs"
        )
        browser_driver_process = subprocess.Popen(
            [
                "node",
                str(performance_test_directory_path / browser_script_name),
                str(isolated_workspace_path),
                str(sample_image_path),
                launch_mode_name,
            ],
            cwd=repository_root_path,
            env=launch_environment_values,
        )
        resource_sampler_instance = sampler_factory_callback(
            recorded_host_pid, browser_driver_process.pid
        )
        resource_sampler_instance.thread.start()
        try:
            if browser_driver_process.wait(timeout=150):
                raise RuntimeError("Browser failed")
        finally:
            if browser_driver_process.poll() is None:
                browser_driver_process.terminate()
                browser_driver_process.wait(timeout=10)
            resource_sampler_instance.finish(
                experiment_folder_path / "resources.jsonl"
            )
    finally:
        if (
            isolated_workspace_path.exists()
            and isolated_host_process.poll() is None
        ):
            (isolated_workspace_path / "stop").touch()
            try:
                isolated_host_process.wait(timeout=30)
            except subprocess.TimeoutExpired:
                isolated_host_process.terminate()
                isolated_host_process.wait(timeout=10)
    if psutil.pid_exists(recorded_host_pid):
        raise RuntimeError("Host still running")


def resolve_workspace_directory(experiment_folder_path):
    """Resolve and validate the isolated workspace recorded for an epoch folder.

    Args:
        experiment_folder_path: Experiment epoch folder containing work.json.

    Returns:
        Validated isolated workspace directory path.
    """
    isolated_workspace_path = (
        experiment_folder_path.parent.parent
        / read(experiment_folder_path / "work.json")
    )
    if (
        isolated_workspace_path.resolve().parent
        != experiment_folder_path.parent.parent.resolve()
        or not isolated_workspace_path.name.startswith("image-")
    ):
        raise ValueError("Invalid isolated workspace")
    return isolated_workspace_path


def recover_import_timeline(experiment_folder_path, expanded_plan_entries):
    """Rebuild the import timeline from an existing browser trace.

    Args:
        experiment_folder_path: Experiment epoch folder containing recorded evidence.
        expanded_plan_entries: Expansion boundary names requested for this run.
    """
    isolated_workspace_path = resolve_workspace_directory(experiment_folder_path)
    build_import_timeline(
        experiment_folder_path,
        isolated_workspace_path,
        read(isolated_workspace_path / "browser.json"),
        expanded_plan_entries,
    )


def recover_import_scenario(experiment_folder_path, expanded_plan_entries):
    """Reconstruct the import timeline from a completed isolated run.

    Args:
        experiment_folder_path: Experiment epoch folder containing recorded evidence.
        expanded_plan_entries: Expansion boundary names requested for this run.
    """
    isolated_workspace_path = resolve_workspace_directory(experiment_folder_path)
    browser_trace_record = read(isolated_workspace_path / "browser.json")
    upload_call_records = [
        request_call_record
        for request_call_record in browser_trace_record["calls"]
        if "/asset-uploads/" in request_call_record["path"]
    ]
    if IS_DIRECT_IMPORT_MODE_ENABLED and (
        upload_call_records
        or browser_trace_record["resources"]
        or browser_trace_record.get("sourceKind") != "host_paths"
    ):
        raise ValueError("Expected host paths without a browser upload")
    library_directory_path = (
        isolated_workspace_path
        / "custom_nodes"
        / repository_root_path.name
        / ".artifact/image-demo/.astrophoto"
    )
    with open_postgres_connection(
        library_directory_path
    ) as library_database_connection:
        recorded_asset_count = library_database_connection.execute(
            "select count(*) from assets"
        ).fetchone()[0]
        import_operation_statuses = library_database_connection.execute(
            "select media_operation_status from asset_operations where media_operation_kind='import'"
        ).fetchall()
    if recorded_asset_count != 1 or import_operation_statuses != [("completed",)]:
        raise AssertionError((recorded_asset_count, import_operation_statuses))
    matrix_file_paths = list(library_directory_path.rglob("*.npy"))
    if len(matrix_file_paths) != 1:
        raise AssertionError(matrix_file_paths)
    imported_image_array = numpy.load(
        matrix_file_paths[0], mmap_mode="r", allow_pickle=False
    )
    original_fits_pixels = fits.getdata(IMPORT_SOURCE_IMAGE_PATH, ext=0)
    numpy.testing.assert_array_equal(
        imported_image_array[0, :, :, 0], original_fits_pixels
    )

    source_contract_record = read(experiment_folder_path.parent / "contract.json")
    save(
        experiment_folder_path / "validation.json",
        dict(
            visible=bool(
                browser_trace_record["marks"]["row_observed"]
                and (isolated_workspace_path / "listed.png").is_file()
            ),
            database=True,
            upload_requests=len(upload_call_records),
            source_kind=browser_trace_record.get("sourceKind"),
            precision=list(imported_image_array.shape)
            == source_contract_record["shape"]
            and imported_image_array.dtype.name
            == original_fits_pixels.dtype.name
            == source_contract_record["dtype"],
            source_unchanged=build_import_contract() == source_contract_record,
            shape=imported_image_array.shape,
            assets=recorded_asset_count,
            status=import_operation_statuses,
            output_bytes=matrix_file_paths[0].stat().st_size,
        ),
    )
    build_import_timeline(
        experiment_folder_path,
        isolated_workspace_path,
        browser_trace_record,
        expanded_plan_entries,
    )


def build_import_timeline(
    experiment_folder_path,
    isolated_workspace_path,
    browser_trace_record,
    expanded_plan_entries,
):
    """Build import timeline events from the browser trace and save epoch metadata.

    Args:
        experiment_folder_path: Experiment epoch folder receiving events and metadata.
        isolated_workspace_path: Isolated workspace containing captured trace files.
        browser_trace_record: Parsed browser trace describing calls and marks.
        expanded_plan_entries: Expansion boundary names requested for this run.
    """
    recorded_timeline_events = []
    browser_marks_record = browser_trace_record["marks"]

    def find_click_timestamp(click_label_text):
        """Return the first raw click timestamp matching a label.

        Args:
            click_label_text: Visible button or label text identifying the click.

        Returns:
            Raw click timestamp recorded by the browser trace.
        """
        return next(
            recorded_click_record["at"]
            for recorded_click_record in browser_trace_record["clicks"]
            if recorded_click_record["text"] == click_label_text
            and "type" not in recorded_click_record
        )

    preview_request_record = next(
        request_call_record
        for request_call_record in browser_trace_record["calls"]
        if request_call_record["path"].endswith("/asset-imports/preview")
    )
    submit_request_record = next(
        request_call_record
        for request_call_record in browser_trace_record["calls"]
        if request_call_record["path"].endswith("/asset-imports")
    )

    def convert_browser_time_to_ns(browser_time_seconds):
        """Convert a browser-relative timestamp in seconds to epoch nanoseconds.

        Args:
            browser_time_seconds: Browser timestamp in seconds relative to timeOrigin.

        Returns:
            Epoch timestamp in nanoseconds.
        """
        return round(browser_trace_record["timeOrigin"] * 1e6) + round(
            browser_time_seconds * 1e6
        )

    def append_timeline_event(
        timeline_event_identifier,
        event_start_seconds,
        event_end_seconds,
        event_kind_name,
        event_location_path,
        timeline_event_status="expandable",
        **additional_event_values,
    ):
        """Append one timeline event expressed in browser-relative seconds.

        Args:
            timeline_event_identifier: Stable timeline event identifier.
            event_start_seconds: Event start offset in seconds.
            event_end_seconds: Event end offset in seconds.
            event_kind_name: Timeline event category name.
            event_location_path: Source location associated with the event.
            timeline_event_status: Expansion status assigned to the event.
            additional_event_values: Extra fields merged into the event record.
        """
        recorded_timeline_events.append(
            dict(
                id=timeline_event_identifier,
                start=convert_browser_time_to_ns(event_start_seconds),
                end=convert_browser_time_to_ns(event_end_seconds),
                type=event_kind_name,
                location=event_location_path,
                status=timeline_event_status,
                lane="browser",
                **additional_event_values,
            )
        )

    check_click_seconds = find_click_timestamp("Check files")
    details_click_seconds = find_click_timestamp("Enter details")
    confirm_click_seconds = find_click_timestamp("Import images (1)")
    append_timeline_event(
        "select",
        browser_marks_record["selection"],
        browser_marks_record["selected"],
        "AUTOMATION",
        "enter path" if IS_DIRECT_IMPORT_MODE_ENABLED else "setInputFiles",
        "automation",
    )
    append_timeline_event(
        "check",
        browser_marks_record["selected"],
        check_click_seconds,
        "AUTOMATION",
        "Check files",
        "automation",
    )
    if IS_DIRECT_IMPORT_MODE_ENABLED:
        append_timeline_event(
            "direct",
            check_click_seconds,
            preview_request_record["start"],
            "UI_STATE",
            UI_SOURCE_PREFIX + "Plan.ts",
            "atomic",
        )
    else:
        upload_request_record = next(
            request_call_record
            for request_call_record in browser_trace_record["calls"]
            if "/asset-uploads/" in request_call_record["path"]
        )
        append_timeline_event(
            "upload",
            check_click_seconds,
            upload_request_record["end"],
            "HTTP",
            MEDIA_API_SOURCE_PATH + ":61",
            transfer_bytes=IMPORT_SOURCE_IMAGE_PATH.stat().st_size,
        )
        append_timeline_event(
            "switch",
            upload_request_record["end"],
            preview_request_record["start"],
            "UI_STATE",
            UI_SOURCE_PREFIX + "Plan.ts",
        )
    append_timeline_event(
        "preview",
        preview_request_record["start"],
        preview_request_record["end"],
        "HTTP",
        MEDIA_IMPORT_SOURCE_PREFIX + "preview.py",
    )
    browser_readiness_record = browser_trace_record["readiness"]
    append_timeline_event(
        "details",
        preview_request_record["end"],
        browser_readiness_record["details"],
        "UI_WAIT",
        UI_SOURCE_PREFIX + "Plan.ts",
    )
    append_timeline_event(
        "enter_wait",
        browser_readiness_record["details"],
        details_click_seconds,
        "AUTOMATION",
        "Enter details",
        "automation",
    )
    append_timeline_event(
        "form",
        details_click_seconds,
        browser_readiness_record["confirm"],
        "UI_RENDER",
        UI_SOURCE_PREFIX + "Plan.ts:249",
    )
    append_timeline_event(
        "form_wait",
        browser_readiness_record["confirm"],
        browser_marks_record["confirm_ready_observed"],
        "AUTOMATION",
        "Import images",
        "automation",
    )
    append_timeline_event(
        "confirm",
        browser_marks_record["confirm_ready_observed"],
        confirm_click_seconds,
        "AUTOMATION",
        "Import images",
        "automation",
    )
    append_timeline_event(
        "submit",
        confirm_click_seconds,
        submit_request_record["end"],
        "HTTP",
        MEDIA_IMPORT_SOURCE_PREFIX + "commit.py",
    )
    append_timeline_event(
        "background",
        submit_request_record["end"],
        browser_readiness_record["count"],
        "ASYNC_WAIT",
        MEDIA_IMPORT_SOURCE_PREFIX + "publish.py",
    )
    append_timeline_event(
        "count_wait",
        browser_readiness_record["count"],
        browser_marks_record["count_observed"],
        "AUTOMATION",
        "Images",
        "automation",
    )
    append_timeline_event(
        "expand_wait",
        browser_marks_record["count_observed"],
        browser_marks_record["expand_click"],
        "AUTOMATION",
        "Images",
        "automation",
    )
    append_timeline_event(
        "row",
        browser_marks_record["expand_click"],
        browser_readiness_record["row"],
        "UI_RENDER",
        UI_SOURCE_PREFIX + ".ts",
    )
    append_timeline_event(
        "row_wait",
        browser_readiness_record["row"],
        browser_marks_record["row_observed"],
        "AUTOMATION",
        "Images",
        "automation",
    )
    for scan_target_name, scan_target_start, scan_target_stop in (
        (
            "details",
            preview_request_record["end"],
            browser_readiness_record["details"],
        ),
        (
            "row",
            browser_marks_record["expand_click"],
            browser_readiness_record["row"],
        ),
    ):
        if scan_target_name in expanded_plan_entries:
            dom_scan_timestamp = browser_marks_record.get(scan_target_name + "Scan")
            if dom_scan_timestamp is not None:
                append_timeline_event(
                    scan_target_name + ".render",
                    scan_target_start,
                    dom_scan_timestamp,
                    "UI_RENDER",
                    UI_SOURCE_PREFIX + ".ts",
                )
                append_timeline_event(
                    scan_target_name + ".scan",
                    dom_scan_timestamp,
                    scan_target_stop,
                    "PROBE",
                    "MutationObserver",
                    "observer",
                )
            else:
                raise ValueError(f"Missing DOM scan boundary: {scan_target_name}")
    recorded_timeline_events.extend(
        read(isolated_workspace_path / "project.json")
    )
    if "background.batch.mkdir" in expanded_plan_entries:
        # ensure_directory is also called during startup and final publication.
        parent_directory_events = [
            timeline_event_record
            for timeline_event_record in recorded_timeline_events
            if timeline_event_record["id"] == "background.batch.mkdir"
        ]
        recorded_timeline_events = [
            timeline_event_record
            for timeline_event_record in recorded_timeline_events
            if not timeline_event_record["id"].startswith(
                "background.batch.mkdir."
            )
            or any(
                parent_directory_event["lane"] == timeline_event_record["lane"]
                and parent_directory_event["start"]
                <= timeline_event_record["start"]
                <= timeline_event_record["end"]
                <= parent_directory_event["end"]
                for parent_directory_event in parent_directory_events
            )
        ]

    if "upload" in expanded_plan_entries:
        append_timeline_event(
            "upload.prepare",
            check_click_seconds,
            upload_request_record["start"],
            "UI_STATE",
            UI_SOURCE_PREFIX + "Plan.ts",
            "atomic",
        )
    if "background" in expanded_plan_entries:
        for request_call_record in browser_trace_record["calls"]:
            if request_call_record["path"].endswith("/assets"):
                append_timeline_event(
                    "background.list",
                    request_call_record["start"],
                    request_call_record["end"],
                    "HTTP",
                    "src/frontend/src/features/assets/composables/useAssetBrowse.ts:77",
                    "observer",
                )
            if request_call_record["path"].endswith("/storage/operations"):
                append_timeline_event(
                    "background.operations",
                    request_call_record["start"],
                    request_call_record["end"],
                    "HTTP",
                    UI_SOURCE_PREFIX + ".ts",
                    "observer",
                )
    if "form" in expanded_plan_entries:
        first_equipment_request_start = min(
            (
                request_call_record["start"]
                for request_call_record in browser_trace_record["calls"]
                if "/equipment" in request_call_record["path"]
            ),
            default=browser_readiness_record["confirm"],
        )
        form_split_timestamp = min(
            first_equipment_request_start, browser_readiness_record["confirm"]
        )
        append_timeline_event(
            "form.render",
            details_click_seconds,
            form_split_timestamp,
            "UI_RENDER",
            UI_SOURCE_PREFIX + "Plan.ts:249",
        )
        if "form.render" in expanded_plan_entries:
            form_location_source_path = (
                "src/frontend/src/features/assets/components/AssetImportDetails.vue"
            )
            append_timeline_event(
                "form.render.transition",
                details_click_seconds,
                browser_marks_record["formSetup"],
                "UI_STATE",
                UI_SOURCE_PREFIX + "Plan.ts:249",
            )
            append_timeline_event(
                "form.render.fields",
                browser_marks_record["formSetup"],
                form_split_timestamp,
                "UI_RENDER",
                form_location_source_path,
            )
            if "form.render.fields" in expanded_plan_entries:
                optional_section_timestamps = [
                    section_timestamp_value
                    for section_timestamp_value in browser_marks_record["groups"]
                    if browser_marks_record["formSetup"]
                    <= section_timestamp_value
                    <= form_split_timestamp
                ]
                if len(optional_section_timestamps) != 3:
                    raise ValueError(
                        f"Unexpected optional sections: {optional_section_timestamps}"
                    )
                section_stage_bounds = [
                    browser_marks_record["formSetup"],
                    *optional_section_timestamps,
                    form_split_timestamp,
                ]
                for (
                    form_section_name,
                    form_section_start,
                    form_section_end,
                ) in zip(
                    ("basic", "equipment", "capture", "advanced"),
                    section_stage_bounds[:-1],
                    section_stage_bounds[1:],
                    strict=True,
                ):
                    append_timeline_event(
                        "form.render.fields." + form_section_name,
                        form_section_start,
                        form_section_end,
                        "UI_RENDER",
                        form_location_source_path,
                    )
        if form_split_timestamp < browser_readiness_record["confirm"]:
            append_timeline_event(
                "form.ready",
                form_split_timestamp,
                browser_readiness_record["confirm"],
                "UI_RENDER",
                UI_SOURCE_PREFIX + ".ts",
                "observer",
            )
        for request_call_record in browser_trace_record["calls"]:
            if "/equipment" in request_call_record["path"]:
                append_timeline_event(
                    "form." + request_call_record["path"].split("/")[-1],
                    request_call_record["start"],
                    request_call_record["end"],
                    "HTTP",
                    "src/frontend/src/features/assets/services/assetEquipmentOptions.ts",
                    "observer",
                )

    def find_events_by_identifier(timeline_event_identifier):
        """Return recorded timeline events matching one identifier.

        Args:
            timeline_event_identifier: Identifier shared by related events.

        Returns:
            Events whose identifier equals the requested identifier.
        """
        return [
            timeline_event_record
            for timeline_event_record in recorded_timeline_events
            if timeline_event_record["id"] == timeline_event_identifier
        ]

    native_stage_event_name = "background.batch.stage.native"
    for native_stage_operation in find_events_by_identifier(native_stage_event_name):
        if any(
            swap_stage_record["lane"] == native_stage_operation["lane"]
            and native_stage_operation["start"]
            <= swap_stage_record["start"]
            <= swap_stage_record["end"]
            <= native_stage_operation["end"]
            for swap_stage_record in find_events_by_identifier(
                native_stage_event_name + ".swap"
            )
        ):
            native_stage_operation["status"] = "expanded"

    if "upload.stream" in expanded_plan_entries:
        # The route awaits each write before requesting another chunk.
        upload_dispatch_records = find_events_by_identifier("upload.stream.dispatch")
        upload_receive_records = find_events_by_identifier("upload.stream.receive")
        if len(upload_receive_records) != len(upload_dispatch_records) + 1 or sum(
            upload_event_record["transfer_bytes"]
            for upload_event_record in upload_dispatch_records
        ) != IMPORT_SOURCE_IMAGE_PATH.stat().st_size:
            raise ValueError("Incomplete upload trace")
        for upload_event_record in upload_dispatch_records + upload_receive_records:
            upload_event_record["serial"] = True
    if "upload.stream.dispatch" in expanded_plan_entries:
        for dispatch_stage_index, (
            dispatch_state_record,
            worker_stage_record,
            write_stage_record,
        ) in enumerate(
            zip(
                upload_dispatch_records,
                find_events_by_identifier("upload.stream.dispatch.worker"),
                find_events_by_identifier("upload.stream.dispatch.worker.write"),
                strict=True,
            )
        ):
            if not (
                dispatch_state_record["start"]
                <= worker_stage_record["start"]
                <= write_stage_record["start"]
                <= write_stage_record["end"]
                <= worker_stage_record["end"]
                <= dispatch_state_record["end"]
            ):
                raise ValueError("Worker timing mismatch")
            for dispatch_stage_record in (
                dispatch_state_record,
                worker_stage_record,
                write_stage_record,
            ):
                dispatch_stage_record["link_id"] = dispatch_stage_index
            for (
                dispatch_suffix_name,
                dispatch_start_seconds,
                dispatch_end_seconds,
            ) in (
                (
                    "submit",
                    dispatch_state_record["start"],
                    worker_stage_record["start"],
                ),
                (
                    "resume",
                    worker_stage_record["end"],
                    dispatch_state_record["end"],
                ),
            ):
                recorded_timeline_events.append(
                    dict(
                        id="upload.stream.dispatch." + dispatch_suffix_name,
                        start=dispatch_start_seconds,
                        end=dispatch_end_seconds,
                        location="src/astrophoto/core/concurrency.py:22",
                        status="unresolved",
                        type="ASYNC_WAIT",
                        lane=dispatch_state_record["lane"],
                        link_id=dispatch_stage_index,
                    )
                )
    timeline_begin_ns = convert_browser_time_to_ns(
        browser_marks_record["selection"]
    )
    timeline_end_ns = convert_browser_time_to_ns(
        browser_marks_record["row_observed"]
    )
    top_level_timeline_events = sorted(
        (
            timeline_event_record
            for timeline_event_record in recorded_timeline_events
            if "." not in timeline_event_record["id"]
        ),
        key=lambda timeline_event_record: timeline_event_record["start"],
    )
    if any(
        timeline_event_record["start"] > timeline_event_record["end"]
        for timeline_event_record in recorded_timeline_events
    ) or [
        timeline_begin_ns
    ] + [
        timeline_event_record["end"]
        for timeline_event_record in top_level_timeline_events
    ] != [
        timeline_event_record["start"]
        for timeline_event_record in top_level_timeline_events
    ] + [
        timeline_end_ns
    ]:
        raise ValueError("Broken timeline")
    automation_duration_ns = sum(
        timeline_event_record["end"] - timeline_event_record["start"]
        for timeline_event_record in top_level_timeline_events
        if timeline_event_record["status"] == "automation"
    )
    save(
        experiment_folder_path / "epoch.json",
        dict(
            begin=timeline_begin_ns,
            end=timeline_end_ns,
            wall_ms=(timeline_end_ns - timeline_begin_ns) / 1e6,
            automation_ms=automation_duration_ns / 1e6,
            remaining_ms=(
                timeline_end_ns - timeline_begin_ns - automation_duration_ns
            )
            / 1e6,
            requests=len(browser_trace_record["calls"]),
            clock="browser timeOrigin, host wall clock; cross-process skew unknown",
            sample_interval_ms=10,
            platform=sys.platform,
            python=sys.version,
            conditions=browser_trace_record.get("conditions"),
        ),
    )
    recorded_timeline_events.sort(
        key=lambda timeline_event_record: timeline_event_record["start"]
    )
    (experiment_folder_path / "events.jsonl").write_text(
        "".join(
            json.dumps(dict(timeline_event_record, event=timeline_event_index))
            + "\n"
            for timeline_event_index, timeline_event_record in enumerate(
                recorded_timeline_events
            )
        ),
        encoding="utf8",
    )


SCENARIO_PROTOCOL_MODULE = sys.modules[__name__]
SCENARIO_PROTOCOL_MODULE.name = IMPORT_SCENARIO_NAME
SCENARIO_PROTOCOL_MODULE.objectives = IMPORT_PERFORMANCE_OBJECTIVES
SCENARIO_PROTOCOL_MODULE.contract = build_import_contract
SCENARIO_PROTOCOL_MODULE.preflight = check_import_preflight
SCENARIO_PROTOCOL_MODULE.run = run_import_scenario
SCENARIO_PROTOCOL_MODULE.recover = recover_import_scenario
SCENARIO_PROTOCOL_MODULE.rebuild = recover_import_timeline


if __name__ == "__main__":
    command_argument_parser = argparse.ArgumentParser(add_help=False)
    command_argument_parser.add_argument("--direct", action="store_true")
    parsed_command_arguments, remaining_command_arguments = (
        command_argument_parser.parse_known_args()
    )
    sys.argv[1:] = remaining_command_arguments
    if parsed_command_arguments.direct:
        IS_DIRECT_IMPORT_MODE_ENABLED = True
        SCENARIO_PROTOCOL_MODULE.name = DIRECT_IMPORT_SCENARIO_NAME
    cli(repository_root_path, SCENARIO_PROTOCOL_MODULE)
