"""Real HTTP protocol benchmarks against direct production Service calls."""

from __future__ import annotations

import json
import tempfile
import time
from contextlib import nullcontext
from pathlib import Path
from urllib.parse import urlencode
from uuid import uuid4

from tests.performance.database.business import create_asset_library_fixture
from tests.performance.support.async_bridge import BenchmarkEventLoopRunner
from tests.performance.support.equipment import (
    build_equipment_query_scenarios,
    create_benchmark_equipment_profiles,
)
from tests.performance.support.protocol import calculate_public_projection_fingerprint, run_http_application
from tests.performance.support.scenario import (
    BenchmarkScenarioContext,
    BenchmarkScenarioDefinition,
)
from tests.performance.support.sources import create_fits_sources
from tests.support.temp_roots import open_isolated_appdata_root

from astrophoto.api.router import HTTP_API_BASE_PATH
from astrophoto.schemas.assets import (
    AssetFilePageQueryInput,
    AssetPageQueryInput,
    AssetStatisticsQueryInput,
)
from astrophoto.schemas.equipment import EquipmentListInput


def _build_trial_profiler_span(benchmark_trial_context):
    """Return the scenario timing span for one benchmark trial.

    Args:
        benchmark_trial_context: Trial context that may own an active profiler.

    Returns:
        A profiler span context or a no-op context.
    """
    if benchmark_trial_context.benchmark_profiler_engine is None:
        return nullcontext()
    return benchmark_trial_context.benchmark_profiler_engine.record_profile_span(
        "scenario.total", declared_span_category="scenario"
    )


def _assert_projection_fingerprint(actual_projection_value, expected_projection_fingerprint):
    """Assert one public result matches the expected full-projection fingerprint.

    Args:
        actual_projection_value: Service model or decoded protocol response payload.
        expected_projection_fingerprint: Canonical fingerprint captured before timing.
    """
    actual_projection_fingerprint = calculate_public_projection_fingerprint(actual_projection_value)
    assert actual_projection_fingerprint == expected_projection_fingerprint, (
        actual_projection_fingerprint,
        expected_projection_fingerprint,
    )


def _decode_http_json_payload(http_response_result, expected_status_code):
    """Validate one HTTP response and decode its public JSON body.

    Args:
        http_response_result: Status, raw body bytes and request identifier tuple.
        expected_status_code: Exact HTTP status required for this response.

    Returns:
        Decoded JSON mapping and response byte length.
    """
    http_status_code, response_body_bytes, request_identifier_value = http_response_result
    assert http_status_code == expected_status_code, (http_status_code, response_body_bytes[:500])
    decoded_json_payload = json.loads(response_body_bytes)
    assert isinstance(decoded_json_payload, dict)
    assert decoded_json_payload.pop("request_id") == request_identifier_value
    return decoded_json_payload, len(response_body_bytes)


def _assert_http_error_payload(http_response_result, expected_status_code, expected_error_code):
    """Assert an HTTP failure exposes the exact status and controlled error code.

    Args:
        http_response_result: Status, raw body bytes and request identifier tuple.
        expected_status_code: Exact HTTP error status required for the response.
        expected_error_code: Exact public application error code required.
    """
    decoded_response_payload, _response_byte_count = _decode_http_json_payload(
        http_response_result,
        expected_status_code,
    )
    public_error_payload = decoded_response_payload["error"]
    assert isinstance(public_error_payload, dict)
    assert public_error_payload["code"] == expected_error_code, public_error_payload


async def _send_http_get_request(http_test_client, request_endpoint_url, protocol_request_headers):
    """Send one authenticated HTTP GET request and return its raw outcome.

    Args:
        http_test_client: Loopback client bound to the official HTTP routes.
        request_endpoint_url: Full versioned endpoint URL to request.
        protocol_request_headers: Caller and target identity headers.

    Returns:
        Status code, response body bytes and request identifier tuple.
    """
    async with http_test_client.get(request_endpoint_url, headers=protocol_request_headers) as aiohttp_response_object:
        response_body_bytes = await aiohttp_response_object.read()
        return (
            aiohttp_response_object.status,
            response_body_bytes,
            aiohttp_response_object.headers["X-Request-ID"],
        )


async def _send_http_post_request(
    http_test_client,
    request_endpoint_url,
    protocol_request_headers,
    request_json_payload,
):
    """Send one authenticated JSON HTTP POST request and return its raw outcome.

    Args:
        http_test_client: Loopback client bound to the official HTTP routes.
        request_endpoint_url: Full versioned endpoint URL to request.
        protocol_request_headers: Caller and target identity headers.
        request_json_payload: JSON-compatible request body mapping.

    Returns:
        Status code, response body bytes and request identifier tuple.
    """
    async with http_test_client.post(
        request_endpoint_url,
        headers=protocol_request_headers,
        json=request_json_payload,
    ) as aiohttp_response_object:
        response_body_bytes = await aiohttp_response_object.read()
        return (
            aiohttp_response_object.status,
            response_body_bytes,
            aiohttp_response_object.headers["X-Request-ID"],
        )


async def _send_http_put_request(
    http_test_client,
    request_endpoint_url,
    protocol_request_headers,
    upload_content_bytes,
):
    """Send one authenticated binary HTTP PUT request and return its raw outcome.

    Args:
        http_test_client: Loopback client bound to the official HTTP routes.
        request_endpoint_url: Full versioned endpoint URL to request.
        protocol_request_headers: Caller and target identity headers.
        upload_content_bytes: Raw uploaded file bytes.

    Returns:
        Status code, response body bytes and request identifier tuple.
    """
    async with http_test_client.put(
        request_endpoint_url,
        headers={**protocol_request_headers, "Content-Type": "application/octet-stream"},
        data=upload_content_bytes,
    ) as aiohttp_response_object:
        response_body_bytes = await aiohttp_response_object.read()
        return (
            aiohttp_response_object.status,
            response_body_bytes,
            aiohttp_response_object.headers["X-Request-ID"],
        )


def measure_http_equipment_list(
    benchmark_scenario_context: BenchmarkScenarioContext,
) -> None:
    """Measure authenticated equipment pagination against direct Service calls.

    Args:
        benchmark_scenario_context: Scenario configuration, trial factory and results.
    """
    equipment_seed_row_count = int(
        benchmark_scenario_context.scale_parameter_mapping["rows"]
    )
    with open_isolated_appdata_root() as application_work_path:
        benchmark_temporary_root_path = application_work_path / "data"
        asyncio_event_bridge = BenchmarkEventLoopRunner()
        try:
            with run_http_application(
                benchmark_temporary_root_path,
                asyncio_event_bridge,
                ("equipment",),
            ) as (
                running_application_instance,
                http_test_client,
                protocol_request_headers,
            ):
                with running_application_instance.library_storage_manager.acquire_library_service_binding() as setup_service_binding:
                    equipment_profile_service = setup_service_binding.active_library_services.equipment_device_service
                    database_transaction_manager = equipment_profile_service.database_transaction_manager
                    create_benchmark_equipment_profiles(database_transaction_manager, equipment_seed_row_count)
                    equipment_query_scenarios = build_equipment_query_scenarios(equipment_profile_service, 50)
                for equipment_query_scenario in equipment_query_scenarios:
                    equipment_query_parameters = equipment_query_scenario.query_parameter_mapping
                    equipment_list_query = EquipmentListInput.model_validate(equipment_query_parameters)
                    equipment_endpoint_url = HTTP_API_BASE_PATH + "/equipment?" + urlencode(equipment_query_parameters)
                    with running_application_instance.library_storage_manager.acquire_library_service_binding() as expected_service_binding:
                        expected_service_page = (
                            expected_service_binding.active_library_services.equipment_device_service.list_equipment_profiles(
                                equipment_list_query
                            )
                        )
                    expected_projection_fingerprint = calculate_public_projection_fingerprint(expected_service_page)
                    for benchmark_trial_index in range(
                        benchmark_scenario_context.warmup_trial_count
                        + benchmark_scenario_context.formal_trial_count
                    ):
                        is_warmup_trial = (
                            benchmark_trial_index
                            < benchmark_scenario_context.warmup_trial_count
                        )
                        protocol_execution_order = ("direct", "http") if benchmark_trial_index % 2 == 0 else ("http", "direct")
                        for protocol_path_name in protocol_execution_order:
                            benchmark_trial_context = benchmark_scenario_context.create_trial_context(
                                f"{equipment_query_scenario.query_case_name}-{protocol_path_name}",
                                benchmark_trial_index,
                                is_declared_trial_warmup=is_warmup_trial,
                                declared_trial_load={
                                    "rows": equipment_seed_row_count,
                                    "scenario": equipment_query_scenario.query_case_name,
                                    "path": protocol_path_name,
                                },
                                declared_trial_database=database_transaction_manager,
                            )
                            measured_metric_values: dict[str, int | float] = {}
                            if protocol_path_name == "http":

                                def measure_http_equipment_request(
                                    *,
                                    benchmark_trial_context=benchmark_trial_context,
                                    equipment_endpoint_url=equipment_endpoint_url,
                                    measured_metric_values=measured_metric_values,
                                    asyncio_event_bridge=asyncio_event_bridge,
                                    http_test_client=http_test_client,
                                    protocol_request_headers=protocol_request_headers,
                                ):
                                    """Run the measured official HTTP equipment list request.

                                    Args:
                                        benchmark_trial_context: Current benchmark trial context.
                                        equipment_endpoint_url: Equipment list endpoint URL to call.
                                        measured_metric_values: Mutable metric map for this trial.
                                        asyncio_event_bridge: Event loop bridge for protocol calls.
                                        http_test_client: Loopback HTTP test client.
                                        protocol_request_headers: Caller and target identity headers.
                                    """
                                    with _build_trial_profiler_span(benchmark_trial_context):
                                        receive_started_at = time.perf_counter()
                                        http_response_result = asyncio_event_bridge.run_coroutine_to_completion(
                                            _send_http_get_request(
                                                http_test_client,
                                                equipment_endpoint_url,
                                                protocol_request_headers,
                                            )
                                        )
                                        measured_metric_values["client_receive_ms"] = (time.perf_counter() - receive_started_at) * 1000
                                    parse_started_at = time.perf_counter()
                                    (
                                        decoded_response_payload,
                                        response_byte_count,
                                    ) = _decode_http_json_payload(http_response_result, 200)
                                    measured_metric_values["response_parse_ms"] = (time.perf_counter() - parse_started_at) * 1000
                                    measured_metric_values["response_bytes"] = response_byte_count
                                    return decoded_response_payload

                                def validate_http_equipment_projection(
                                    actual_projection_value,
                                    *,
                                    expected_projection_fingerprint=expected_projection_fingerprint,
                                ):
                                    """Validate the complete HTTP response projection.

                                    Args:
                                        actual_projection_value: Decoded HTTP response payload.
                                        expected_projection_fingerprint: Expected canonical projection digest.
                                    """
                                    _assert_projection_fingerprint(
                                        actual_projection_value,
                                        expected_projection_fingerprint,
                                    )

                                benchmark_trial_context.measure_operation_call(
                                    measure_http_equipment_request,
                                    validate_record_value_callback=validate_http_equipment_projection,
                                    declared_check_record=f"{equipment_query_scenario.query_case_name}: HTTP response matches direct service projection",
                                    collected_metric_records=measured_metric_values,
                                )
                            else:

                                def measure_direct_equipment_request(
                                    *,
                                    benchmark_trial_context=benchmark_trial_context,
                                    equipment_list_query=equipment_list_query,
                                    running_application_instance=running_application_instance,
                                ):
                                    """Run one direct Service query under an active library lease.

                                    Args:
                                        benchmark_trial_context: Current benchmark trial context.
                                        equipment_list_query: Validated equipment list query input.
                                        running_application_instance: Active application owning storage.
                                    """
                                    with _build_trial_profiler_span(benchmark_trial_context):
                                        with (
                                            running_application_instance.library_storage_manager.acquire_library_service_binding() as direct_service_binding
                                        ):
                                            return direct_service_binding.active_library_services.equipment_device_service.list_equipment_profiles(
                                                equipment_list_query
                                            )

                                def validate_direct_equipment_projection(
                                    actual_projection_value,
                                    *,
                                    expected_projection_fingerprint=expected_projection_fingerprint,
                                ):
                                    """Validate the complete direct Service result projection.

                                    Args:
                                        actual_projection_value: Direct Service result model.
                                        expected_projection_fingerprint: Expected canonical projection digest.
                                    """
                                    _assert_projection_fingerprint(
                                        actual_projection_value,
                                        expected_projection_fingerprint,
                                    )

                                benchmark_trial_context.measure_operation_call(
                                    measure_direct_equipment_request,
                                    validate_record_value_callback=validate_direct_equipment_projection,
                                    declared_check_record=f"{equipment_query_scenario.query_case_name}: direct service projection is correct",
                                    collected_metric_records=measured_metric_values,
                                )
                protocol_error_cases = (
                    (
                        "unauthorized",
                        HTTP_API_BASE_PATH + "/equipment?limit=50",
                        {},
                        403,
                        "UNAUTHORIZED_EQUIPMENT_OPERATION",
                    ),
                    (
                        "invalid-limit",
                        HTTP_API_BASE_PATH + "/equipment?limit=0",
                        protocol_request_headers,
                        422,
                        "INVALID_REQUEST",
                    ),
                )
                for (
                    error_case_label,
                    error_endpoint_url,
                    case_request_headers,
                    expected_status_code,
                    expected_error_code,
                ) in protocol_error_cases:
                    for error_trial_index in range(
                        benchmark_scenario_context.warmup_trial_count
                        + benchmark_scenario_context.formal_trial_count
                    ):
                        is_warmup_error_trial = (
                            error_trial_index
                            < benchmark_scenario_context.warmup_trial_count
                        )
                        error_trial_context = benchmark_scenario_context.create_trial_context(
                            f"{error_case_label}-http",
                            error_trial_index,
                            is_declared_trial_warmup=is_warmup_error_trial,
                            declared_trial_load={
                                "rows": equipment_seed_row_count,
                                "scenario": error_case_label,
                            },
                            declared_trial_database=database_transaction_manager,
                        )
                        error_metric_values: dict[str, int | float] = {}

                        def measure_error_http_request(
                            *,
                            error_trial_context=error_trial_context,
                            asyncio_event_bridge=asyncio_event_bridge,
                            http_test_client=http_test_client,
                            error_endpoint_url=error_endpoint_url,
                            case_request_headers=case_request_headers,
                            error_metric_values=error_metric_values,
                        ):
                            """Run the measured rejected HTTP equipment request.

                            Args:
                                error_trial_context: Current rejected-request benchmark trial context.
                                asyncio_event_bridge: Event loop bridge for protocol calls.
                                http_test_client: Loopback HTTP test client.
                                error_endpoint_url: Rejected equipment endpoint URL to call.
                                case_request_headers: Headers selected for this rejection case.
                                error_metric_values: Mutable metric map for this trial.
                            """
                            with _build_trial_profiler_span(error_trial_context):
                                http_response_result = asyncio_event_bridge.run_coroutine_to_completion(
                                    _send_http_get_request(
                                        http_test_client,
                                        error_endpoint_url,
                                        case_request_headers,
                                    )
                                )
                            error_metric_values["response_bytes"] = len(http_response_result[1])
                            return http_response_result

                        def validate_error_http_response(
                            http_response_result,
                            *,
                            expected_status_code=expected_status_code,
                            expected_error_code=expected_error_code,
                        ):
                            """Validate the rejected HTTP status and controlled error code.

                            Args:
                                http_response_result: Raw HTTP status, body and request identifier tuple.
                                expected_status_code: Exact rejected HTTP status code.
                                expected_error_code: Exact controlled public error code.
                            """
                            _assert_http_error_payload(
                                http_response_result,
                                expected_status_code,
                                expected_error_code,
                            )

                        error_trial_context.measure_operation_call(
                            measure_error_http_request,
                            validate_record_value_callback=validate_error_http_response,
                            declared_check_record=f"{error_case_label}: rejected with exact status and error code",
                            collected_metric_records=error_metric_values,
                        )
        finally:
            asyncio_event_bridge.close_event_loop()


def measure_http_asset_library(
    benchmark_scenario_context: BenchmarkScenarioContext,
) -> None:
    """Measure HTTP asset-library reads against direct Service projections.

    Args:
        benchmark_scenario_context: Scenario configuration, trial factory and results.
    """
    asset_seed_row_count = int(
        benchmark_scenario_context.scale_parameter_mapping["rows"]
    )
    with open_isolated_appdata_root() as application_work_path:
        benchmark_temporary_root_path = application_work_path / "data"
        asyncio_event_bridge = BenchmarkEventLoopRunner()
        try:
            with run_http_application(
                benchmark_temporary_root_path,
                asyncio_event_bridge,
                ("assets", "asset_statistics"),
            ) as (
                running_application_instance,
                http_test_client,
                protocol_request_headers,
            ):
                browser_request_headers = {**protocol_request_headers, "Sec-Fetch-Site": "same-origin"}
                with running_application_instance.library_storage_manager.acquire_library_service_binding() as setup_service_binding:
                    library_media_runtime = setup_service_binding.active_library_services.library_media_runtime
                    database_transaction_manager = library_media_runtime.database_transaction_manager
                    seeded_library_state = create_asset_library_fixture(
                        database_transaction_manager,
                        library_media_runtime.managed_media_paths.library_storage_root,
                        asset_seed_row_count,
                    )
                first_asset_record = seeded_library_state["first_asset"]
                first_sequence_record = seeded_library_state["first_sequence"]

                def list_unicode_asset_summaries(library_service_registry):
                    """Read the Unicode-filtered asset summary page from one service registry.

                    Args:
                        library_service_registry: Active library services lease to query.

                    Returns:
                        Complete service asset page for the Unicode query.
                    """
                    return library_service_registry.asset_record_service.list_asset_summaries(AssetPageQueryInput(limit=50, q="北京"))

                def list_image_asset_summaries(library_service_registry):
                    """Read the image-filtered asset summary page from one service registry.

                    Args:
                        library_service_registry: Active library services lease to query.

                    Returns:
                        Complete service asset page for the image filter.
                    """
                    return library_service_registry.asset_record_service.list_asset_summaries(AssetPageQueryInput(limit=50, media_type=["image"]))

                def read_primary_asset_detail(library_service_registry):
                    """Read the primary asset detail from one service registry.

                    Args:
                        library_service_registry: Active library services lease to query.

                    Returns:
                        Complete service detail for the primary asset.
                    """
                    return library_service_registry.asset_record_service.read_asset_detail(
                        first_asset_record.asset_record_identifier
                    )

                def report_asset_filter_statistics(library_service_registry):
                    """Read filter-grouped asset statistics from one service registry.

                    Args:
                        library_service_registry: Active library services lease to query.

                    Returns:
                        Complete service statistics result grouped by filter.
                    """
                    return library_service_registry.asset_record_service.report_asset_statistics(AssetStatisticsQueryInput(group_by="filter"))

                def read_primary_sequence_files(library_service_registry):
                    """Read the primary sequence file page from one service registry.

                    Args:
                        library_service_registry: Active library services lease to query.

                    Returns:
                        Complete service file page for the first sequence.
                    """
                    return library_service_registry.asset_record_service.read_asset_file_page(
                        first_sequence_record.asset_record_identifier,
                        AssetFilePageQueryInput(
                            expected_version=first_sequence_record.asset_row_version, limit=50
                        ),
                    )

                library_asset_cases = (
                    (
                        "assets-unicode",
                        list_unicode_asset_summaries,
                        HTTP_API_BASE_PATH + "/assets?limit=50&q=%E5%8C%97%E4%BA%AC",
                    ),
                    (
                        "assets-media-type",
                        list_image_asset_summaries,
                        HTTP_API_BASE_PATH + "/assets?limit=50&media_type=image",
                    ),
                    (
                        "assets-detail",
                        read_primary_asset_detail,
                        HTTP_API_BASE_PATH + f"/assets/{first_asset_record.asset_record_identifier}",
                    ),
                    (
                        "assets-statistics",
                        report_asset_filter_statistics,
                        HTTP_API_BASE_PATH + "/assets/statistics?group_by=filter",
                    ),
                    (
                        "assets-files",
                        read_primary_sequence_files,
                        HTTP_API_BASE_PATH
                        + f"/assets/{first_sequence_record.asset_record_identifier}/files?expected_version={first_sequence_record.asset_row_version}&limit=50",
                    ),
                )
                for (
                    library_case_label,
                    direct_service_action,
                    request_endpoint_url,
                ) in library_asset_cases:
                    with running_application_instance.library_storage_manager.acquire_library_service_binding() as expected_service_binding:
                        expected_service_result = direct_service_action(expected_service_binding.active_library_services)
                    expected_projection_fingerprint = calculate_public_projection_fingerprint(expected_service_result)
                    for benchmark_trial_index in range(
                        benchmark_scenario_context.warmup_trial_count
                        + benchmark_scenario_context.formal_trial_count
                    ):
                        is_warmup_trial = (
                            benchmark_trial_index
                            < benchmark_scenario_context.warmup_trial_count
                        )
                        protocol_execution_order = ("direct", "http") if benchmark_trial_index % 2 == 0 else ("http", "direct")
                        for protocol_path_name in protocol_execution_order:
                            benchmark_trial_context = benchmark_scenario_context.create_trial_context(
                                f"{library_case_label}-{protocol_path_name}",
                                benchmark_trial_index,
                                is_declared_trial_warmup=is_warmup_trial,
                                declared_trial_load={
                                    "rows": asset_seed_row_count,
                                    "path": protocol_path_name,
                                    "case": library_case_label,
                                },
                                declared_trial_database=database_transaction_manager,
                            )
                            measured_metric_values: dict[str, int | float] = {}
                            if protocol_path_name == "http":

                                def measure_http_library_request(
                                    *,
                                    benchmark_trial_context=benchmark_trial_context,
                                    asyncio_event_bridge=asyncio_event_bridge,
                                    http_test_client=http_test_client,
                                    request_endpoint_url=request_endpoint_url,
                                    browser_request_headers=browser_request_headers,
                                    measured_metric_values=measured_metric_values,
                                ):
                                    """Run the measured official HTTP asset-library request.

                                    Args:
                                        benchmark_trial_context: Current benchmark trial context.
                                        asyncio_event_bridge: Event loop bridge for protocol calls.
                                        http_test_client: Loopback HTTP test client.
                                        request_endpoint_url: Asset-library endpoint URL to call.
                                        browser_request_headers: Same-origin browser request headers.
                                        measured_metric_values: Mutable metric map for this trial.
                                    """
                                    with _build_trial_profiler_span(benchmark_trial_context):
                                        receive_started_at = time.perf_counter()
                                        http_response_result = asyncio_event_bridge.run_coroutine_to_completion(
                                            _send_http_get_request(
                                                http_test_client,
                                                request_endpoint_url,
                                                browser_request_headers,
                                            )
                                        )
                                        measured_metric_values["client_receive_ms"] = (time.perf_counter() - receive_started_at) * 1000
                                    parse_started_at = time.perf_counter()
                                    (
                                        decoded_response_payload,
                                        response_byte_count,
                                    ) = _decode_http_json_payload(http_response_result, 200)
                                    measured_metric_values["response_parse_ms"] = (time.perf_counter() - parse_started_at) * 1000
                                    measured_metric_values["response_bytes"] = response_byte_count
                                    return decoded_response_payload
                            else:

                                def measure_direct_library_request(
                                    *,
                                    benchmark_trial_context=benchmark_trial_context,
                                    running_application_instance=running_application_instance,
                                    direct_service_action=direct_service_action,
                                ):
                                    """Run one direct asset Service call under an active lease.

                                    Args:
                                        benchmark_trial_context: Current benchmark trial context.
                                        running_application_instance: Active application owning storage.
                                        direct_service_action: Direct Service action under test.
                                    """
                                    with _build_trial_profiler_span(benchmark_trial_context):
                                        with (
                                            running_application_instance.library_storage_manager.acquire_library_service_binding() as direct_service_binding
                                        ):
                                            return direct_service_action(direct_service_binding.active_library_services)

                            def validate_library_projection(
                                actual_projection_value,
                                *,
                                expected_projection_fingerprint=expected_projection_fingerprint,
                            ):
                                """Validate the complete public asset-library projection.

                                Args:
                                    actual_projection_value: Decoded HTTP or direct Service result.
                                    expected_projection_fingerprint: Expected canonical projection digest.
                                """
                                _assert_projection_fingerprint(
                                    actual_projection_value,
                                    expected_projection_fingerprint,
                                )

                            benchmark_trial_context.measure_operation_call(
                                (measure_http_library_request if protocol_path_name == "http" else measure_direct_library_request),
                                validate_record_value_callback=validate_library_projection,
                                declared_check_record=f"{library_case_label}: direct and HTTP projections match",
                                collected_metric_records=measured_metric_values,
                            )
        finally:
            asyncio_event_bridge.close_event_loop()


def _wait_for_http_import_receipt(
    asyncio_event_bridge,
    http_test_client,
    protocol_request_headers,
    import_operation_identifier,
    poll_receipt_item_count,
    measured_metric_values,
    benchmark_trial_profiler,
):
    """Poll one HTTP import receipt until the operation reaches a terminal status.

    Args:
        asyncio_event_bridge: Event loop bridge used for this benchmark trial.
        http_test_client: Loopback client bound to the official HTTP routes.
        protocol_request_headers: Caller and target identity headers.
        import_operation_identifier: Durable operation identifier to poll.
        poll_receipt_item_count: Maximum receipt unit entries requested per poll.
        measured_metric_values: Mutable metric mapping for wait and poll counts.
        benchmark_trial_profiler: Optional profiler receiving the wait span.

    Returns:
        Terminal HTTP import receipt payload.
    """
    poll_wait_started_at = time.perf_counter()
    poll_request_count = 0
    profiler_wait_context = (
        benchmark_trial_profiler.record_profile_span("http.poll_receipt", declared_span_category="wait")
        if benchmark_trial_profiler is not None
        else nullcontext()
    )
    with profiler_wait_context:
        while True:
            http_response_result = asyncio_event_bridge.run_coroutine_to_completion(
                _send_http_get_request(
                    http_test_client,
                    HTTP_API_BASE_PATH + f"/asset-imports/{import_operation_identifier}?limit={poll_receipt_item_count}",
                    protocol_request_headers,
                )
            )
            import_receipt_payload, _ignored_response_byte_count = _decode_http_json_payload(
                http_response_result,
                200,
            )
            poll_request_count += 1
            if import_receipt_payload["status"] not in ("queued", "running"):
                measured_metric_values["receipt_wait_ms"] = (time.perf_counter() - poll_wait_started_at) * 1000
                measured_metric_values["poll_count"] = poll_request_count
                return import_receipt_payload
            if time.perf_counter() - poll_wait_started_at > 60:
                raise TimeoutError("HTTP import did not finish")
            time.sleep(0.002)


def measure_http_media_import(
    benchmark_scenario_context: BenchmarkScenarioContext,
) -> None:
    """Measure HTTP import preview, commit, polling and rejected input routes.

    Args:
        benchmark_scenario_context: Scenario configuration, trial factory and results.
    """
    scenario_scale_parameters = benchmark_scenario_context.scale_parameter_mapping
    source_file_count = int(scenario_scale_parameters["count"])
    image_width_pixels = int(scenario_scale_parameters["width"])
    image_height_pixels = int(scenario_scale_parameters["height"])
    artifact_root_path = (Path(__file__).resolve().parents[3] / ".artifact").resolve()
    artifact_root_path.mkdir(parents=True, exist_ok=True)
    media_import_variants = ("host-paths", "upload", "invalid-request")
    if benchmark_scenario_context.execution_mode_name == "trace":
        media_import_variants = ("host-paths",)
    with tempfile.TemporaryDirectory(
        prefix="http-import-dataset-",
        dir=artifact_root_path,
    ) as dataset_directory_name:
        dataset_root_path = Path(dataset_directory_name)
        generated_source_paths = create_fits_sources(
            dataset_root_path / "sources",
            source_file_count,
            image_width_pixels=image_width_pixels,
            image_height_pixels=image_height_pixels,
            random_generation_seed=benchmark_scenario_context.random_generation_seed,
        )
        for import_variant_label in media_import_variants:
            for benchmark_trial_index in range(
                benchmark_scenario_context.warmup_trial_count
                + benchmark_scenario_context.formal_trial_count
            ):
                is_warmup_trial = (
                    benchmark_trial_index
                    < benchmark_scenario_context.warmup_trial_count
                )
                with open_isolated_appdata_root() as application_work_path:
                    benchmark_temporary_root_path = application_work_path / "data"
                    asyncio_event_bridge = BenchmarkEventLoopRunner()
                    try:
                        with run_http_application(
                            benchmark_temporary_root_path,
                            asyncio_event_bridge,
                            ("asset_import", "tasks", "assets"),
                        ) as (
                            running_application_instance,
                            http_test_client,
                            protocol_request_headers,
                        ):
                            browser_request_headers = {
                                **protocol_request_headers,
                                "Sec-Fetch-Site": "same-origin",
                            }
                            with running_application_instance.library_storage_manager.acquire_library_service_binding() as setup_service_binding:
                                library_media_runtime = setup_service_binding.active_library_services.library_media_runtime
                                database_transaction_manager = library_media_runtime.database_transaction_manager
                                managed_storage_root_path = library_media_runtime.managed_media_paths.library_storage_root
                            benchmark_trial_context = benchmark_scenario_context.create_trial_context(
                                import_variant_label,
                                benchmark_trial_index,
                                is_declared_trial_warmup=is_warmup_trial,
                                declared_trial_load={
                                    "count": source_file_count,
                                    "width": image_width_pixels,
                                    "height": image_height_pixels,
                                    "case": import_variant_label,
                                },
                                declared_trial_database=database_transaction_manager,
                            )
                            measured_metric_values: dict[str, int | float] = {}

                            def measure_http_import_workflow(
                                *,
                                benchmark_trial_context=benchmark_trial_context,
                                import_variant_label=import_variant_label,
                                benchmark_trial_index=benchmark_trial_index,
                                asyncio_event_bridge=asyncio_event_bridge,
                                browser_request_headers=browser_request_headers,
                                measured_metric_values=measured_metric_values,
                            ):
                                """Submit the prepared HTTP import workflow and return its outcome.

                                Args:
                                    benchmark_trial_context: Current benchmark trial context.
                                    import_variant_label: Selected HTTP import variant label.
                                    benchmark_trial_index: Zero-based trial iteration index.
                                    asyncio_event_bridge: Event loop bridge for protocol calls.
                                    browser_request_headers: Same-origin browser request headers.
                                    measured_metric_values: Mutable metric map for this trial.
                                """
                                with _build_trial_profiler_span(benchmark_trial_context):
                                    if import_variant_label == "invalid-request":
                                        http_response_result = asyncio_event_bridge.run_coroutine_to_completion(
                                            _send_http_post_request(
                                                http_test_client,
                                                HTTP_API_BASE_PATH + "/asset-imports/preview",
                                                browser_request_headers,
                                                {
                                                    "media_type": "image",
                                                    "source": {"kind": "host_paths", "paths": []},
                                                },
                                            )
                                        )
                                        measured_metric_values["response_bytes"] = len(http_response_result[1])
                                        return {
                                            "http_response_result": http_response_result,
                                            "expected_file_count": 0,
                                        }
                                    workflow_started_at = time.perf_counter()
                                    if import_variant_label == "host-paths":
                                        preview_http_response = asyncio_event_bridge.run_coroutine_to_completion(
                                            _send_http_post_request(
                                                http_test_client,
                                                HTTP_API_BASE_PATH + "/asset-imports/preview",
                                                browser_request_headers,
                                                {
                                                    "media_type": "sequence",
                                                    "source": {
                                                        "kind": "host_paths",
                                                        "paths": [
                                                            str(generated_source_path) for generated_source_path in generated_source_paths
                                                        ],
                                                    },
                                                },
                                            )
                                        )
                                        preview_finished_at = time.perf_counter()
                                        measured_metric_values["preview_ms"] = (preview_finished_at - workflow_started_at) * 1000
                                        import_plan_payload, _ignored_preview_byte_count = _decode_http_json_payload(
                                            preview_http_response, 200
                                        )
                                        assert import_plan_payload["allowed"], import_plan_payload
                                        expected_source_file_count = source_file_count
                                    else:
                                        upload_started_at = time.perf_counter()
                                        browser_upload_identifier = str(uuid4())
                                        upload_http_response = asyncio_event_bridge.run_coroutine_to_completion(
                                            _send_http_put_request(
                                                http_test_client,
                                                HTTP_API_BASE_PATH + f"/asset-uploads/{browser_upload_identifier}",
                                                browser_request_headers,
                                                generated_source_paths[0].read_bytes(),
                                            )
                                        )
                                        upload_finished_at = time.perf_counter()
                                        measured_metric_values["upload_ms"] = (upload_finished_at - upload_started_at) * 1000
                                        _decode_http_json_payload(upload_http_response, 201)
                                        preview_http_response = asyncio_event_bridge.run_coroutine_to_completion(
                                            _send_http_post_request(
                                                http_test_client,
                                                HTTP_API_BASE_PATH + "/asset-imports/preview",
                                                browser_request_headers,
                                                {
                                                    "media_type": "image",
                                                    "source": {
                                                        "kind": "uploads",
                                                        "items": [
                                                            {
                                                                "upload_id": browser_upload_identifier,
                                                                "name": generated_source_paths[0].name,
                                                            }
                                                        ],
                                                    },
                                                },
                                            )
                                        )
                                        preview_finished_at = time.perf_counter()
                                        measured_metric_values["preview_ms"] = (preview_finished_at - upload_finished_at) * 1000
                                        import_plan_payload, _ignored_preview_byte_count = _decode_http_json_payload(
                                            preview_http_response, 200
                                        )
                                        assert import_plan_payload["allowed"], import_plan_payload
                                        expected_source_file_count = 1
                                    commit_started_at = time.perf_counter()
                                    commit_http_response = asyncio_event_bridge.run_coroutine_to_completion(
                                        _send_http_post_request(
                                            http_test_client,
                                            HTTP_API_BASE_PATH + "/asset-imports",
                                            browser_request_headers,
                                            {
                                                "preview_id": import_plan_payload["preview_id"],
                                                "idempotency_key": f"http-{import_variant_label}-{benchmark_trial_index}",
                                            },
                                        )
                                    )
                                    commit_finished_at = time.perf_counter()
                                    measured_metric_values["commit_ms"] = (commit_finished_at - commit_started_at) * 1000
                                    accepted_operation_payload, _ignored_commit_byte_count = _decode_http_json_payload(
                                        commit_http_response, 202
                                    )
                                    import_receipt_payload = _wait_for_http_import_receipt(
                                        asyncio_event_bridge,
                                        http_test_client,
                                        browser_request_headers,
                                        accepted_operation_payload["operation_id"],
                                        expected_source_file_count + 1,
                                        measured_metric_values,
                                        benchmark_trial_context.benchmark_profiler_engine,
                                    )
                                    measured_metric_values["receipt_bytes"] = len(json.dumps(import_receipt_payload))
                                    return {
                                        "http_response_result": None,
                                        "import_receipt_payload": import_receipt_payload,
                                        "expected_file_count": expected_source_file_count,
                                    }

                            def validate_media_import_outcome(
                                workflow_outcome_payload,
                                *,
                                import_variant_label=import_variant_label,
                                managed_storage_root_path=managed_storage_root_path,
                            ):
                                """Check the response and completed import for this HTTP case.

                                Args:
                                    workflow_outcome_payload: Raw rejected response or completed receipt outcome.
                                    import_variant_label: Selected HTTP import variant label.
                                    managed_storage_root_path: Root of the isolated managed media storage tree.
                                """
                                if import_variant_label == "invalid-request":
                                    _assert_http_error_payload(
                                        workflow_outcome_payload["http_response_result"],
                                        422,
                                        "INVALID_REQUEST",
                                    )
                                    return
                                import_receipt_payload = workflow_outcome_payload["import_receipt_payload"]
                                expected_file_count = workflow_outcome_payload["expected_file_count"]
                                assert import_receipt_payload["status"] == "completed", import_receipt_payload
                                assert import_receipt_payload["failed_count"] == 0
                                assert import_receipt_payload["remaining_count"] == 0
                                assert import_receipt_payload["created_count"] == 1
                                assert import_receipt_payload["created"][0]["file_count"] == expected_file_count
                                stored_file_paths = [
                                    stored_file_path
                                    for stored_file_path in managed_storage_root_path.rglob("*.fits")
                                    if stored_file_path.is_file()
                                ]
                                assert len(stored_file_paths) == expected_file_count

                            benchmark_trial_context.measure_operation_call(
                                measure_http_import_workflow,
                                validate_record_value_callback=validate_media_import_outcome,
                                declared_check_record=f"{import_variant_label}: HTTP body parsing, import commit and receipt are consistent",
                                collected_metric_records=measured_metric_values,
                            )
                    finally:
                        asyncio_event_bridge.close_event_loop()


HTTP_BUSINESS_SCENARIOS = (
    BenchmarkScenarioDefinition(
        benchmark_scenario_identifier="http.equipment_list",
        scenario_layer_name="http",
        business_domain_name="equipment",
        scenario_display_title="HTTP equipment list versus direct Service",
        scenario_description_text="Authenticated real HTTP route, direct service comparison, parsing/bytes and rejected authorization/invalid input.",
        scenario_owner_name="tests/performance/http",
        scenario_entry_file_path="tests/performance/http/business.py",
        scenario_runner_callback=measure_http_equipment_list,
        scale_definitions_by_name={
            "smoke": {"rows": 100},
            "standard": {"rows": 1000},
            "large": {"rows": 10000},
        },
        search_tag_names=("http", "equipment", "auth", "pagination"),
    ),
    BenchmarkScenarioDefinition(
        benchmark_scenario_identifier="http.asset_library",
        scenario_layer_name="http",
        business_domain_name="asset_library",
        scenario_display_title="HTTP asset library and files",
        scenario_description_text="Real HTTP routes against a seeded library with direct service expected results.",
        scenario_owner_name="tests/performance/http",
        scenario_entry_file_path="tests/performance/http/business.py",
        scenario_runner_callback=measure_http_asset_library,
        scale_definitions_by_name={
            "smoke": {"rows": 100},
            "standard": {"rows": 1000},
            "large": {"rows": 10000},
        },
        search_tag_names=("http", "assets", "organization", "pagination"),
    ),
    BenchmarkScenarioDefinition(
        benchmark_scenario_identifier="http.media_import",
        scenario_layer_name="http",
        business_domain_name="media_import",
        scenario_display_title="HTTP upload, preview, commit and receipt",
        scenario_description_text="Real upload bytes, JSON validation, preview/commit, polling receipt and rejected request.",
        scenario_owner_name="tests/performance/http",
        scenario_entry_file_path="tests/performance/http/business.py",
        scenario_runner_callback=measure_http_media_import,
        scale_definitions_by_name={
            "smoke": {"count": 3, "width": 256, "height": 256},
            "standard": {"count": 10, "width": 512, "height": 384},
            "large": {"count": 50, "width": 1024, "height": 768},
        },
        search_tag_names=("http", "upload", "import", "tasks"),
    ),
)
