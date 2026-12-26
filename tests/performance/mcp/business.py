"""Real Streamable HTTP MCP discovery and business-call benchmarks."""

from __future__ import annotations

import json
from contextlib import nullcontext

from fastmcp import Client
from tests.performance.database.business import create_asset_library_fixture
from tests.performance.support.async_bridge import BenchmarkEventLoopRunner
from tests.performance.support.equipment import (
    build_equipment_query_scenarios,
    create_benchmark_equipment_profiles,
)
from tests.performance.support.protocol import calculate_public_projection_fingerprint, run_mcp_application
from tests.performance.support.scenario import (
    BenchmarkScenarioContext,
    BenchmarkScenarioDefinition,
)
from tests.support.temp_roots import open_isolated_appdata_root

from astrophoto.mcp.operations.assets import AssetSearchPage, CompactAssetRecord
from astrophoto.schemas.assets import (
    AssetFilePageQueryInput,
    AssetPageQueryInput,
    AssetRelationPageQueryInput,
    AssetSourcePageQueryInput,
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


def _calculate_mcp_result_bytes(mcp_tool_result) -> int:
    """Return the encoded UTF-8 byte count of one MCP tool result payload.

    Args:
        mcp_tool_result: FastMCP tool result carrying structured or text content.

    Returns:
        Encoded response byte count excluding transport framing.
    """
    if mcp_tool_result.structured_content is not None:
        return len(json.dumps(mcp_tool_result.structured_content, ensure_ascii=False).encode("utf8"))
    return sum(len(getattr(result_content_item, "text", "").encode("utf8")) for result_content_item in mcp_tool_result.content)


async def _invoke_mcp_protocol_operation(
    mcp_protocol_client: Client,
    mcp_operation_name: str,
    mcp_operation_arguments: dict[str, object],
    *,
    should_wrap_business_operation: bool,
):
    """Invoke one MCP public entry or wrapped business operation.

    Args:
        mcp_protocol_client: Client connected to the real MCP listener endpoint.
        mcp_operation_name: Public operation or entry tool name to invoke.
        mcp_operation_arguments: Argument mapping forwarded to the selected tool.
        should_wrap_business_operation: Whether to wrap the operation in a call_tool request.

    Returns:
        Successful FastMCP tool result for the selected operation.
    """
    if should_wrap_business_operation:
        mcp_tool_result = await mcp_protocol_client.call_tool(
            "call_tool",
            {"name": mcp_operation_name, "arguments": mcp_operation_arguments},
            raise_on_error=False,
        )
    else:
        mcp_tool_result = await mcp_protocol_client.call_tool(
            mcp_operation_name,
            mcp_operation_arguments,
            raise_on_error=False,
        )
    if mcp_tool_result.is_error:
        raise RuntimeError(f"MCP call failed: {mcp_operation_name}: {mcp_tool_result.structured_content}")
    return mcp_tool_result


async def _resolve_mcp_last_page_cursor(
    mcp_protocol_client: Client,
    maximum_page_items: int,
) -> int | None:
    """Resolve the public numeric page cursor immediately before the last page.

    Args:
        mcp_protocol_client: Client connected to the real MCP listener endpoint.
        maximum_page_items: Maximum item count requested for each public page.

    Returns:
        Last non-null numeric page cursor, or None when one page is enough.
    """
    page_cursor_value: int | None = None
    while True:
        equipment_query_arguments: dict[str, object] = {"limit": maximum_page_items}
        if page_cursor_value is not None:
            equipment_query_arguments["after"] = page_cursor_value
        mcp_tool_result = await _invoke_mcp_protocol_operation(
            mcp_protocol_client,
            "equipment_list",
            equipment_query_arguments,
            should_wrap_business_operation=True,
        )
        next_page_cursor = mcp_tool_result.structured_content.get("next_cursor")
        if next_page_cursor is None:
            return page_cursor_value
        page_cursor_value = next_page_cursor


def _assert_discovery_payload(mcp_tool_result, mcp_tool_name: str) -> None:
    """Verify one public discovery result has the required public shape.

    Args:
        mcp_tool_result: Successful FastMCP tool result from a discovery entry.
        mcp_tool_name: Public discovery tool name that produced the result.
    """
    if mcp_tool_name == "usage_guide":
        assert _calculate_mcp_result_bytes(mcp_tool_result) > 0
        return
    structured_result_payload = mcp_tool_result.structured_content
    assert isinstance(structured_result_payload, dict), mcp_tool_name
    if mcp_tool_name == "list_tool_categories":
        assert structured_result_payload.get("categories"), structured_result_payload
    else:
        assert structured_result_payload.get("tools"), structured_result_payload


def _assert_projection_fingerprint(
    actual_projection_value,
    expected_projection_fingerprint,
    *,
    should_mask_protocol_references: bool,
):
    """Assert one public result matches the expected full-projection fingerprint.

    Args:
        actual_projection_value: Service model or structured protocol payload.
        expected_projection_fingerprint: Canonical fingerprint captured before timing.
        should_mask_protocol_references: Whether randomized MCP references are masked.
    """
    actual_projection_fingerprint = calculate_public_projection_fingerprint(
        actual_projection_value,
        should_mask_protocol_references=should_mask_protocol_references,
    )
    assert actual_projection_fingerprint == expected_projection_fingerprint, (
        actual_projection_fingerprint,
        expected_projection_fingerprint,
    )


def _project_compact_asset_search(asset_summary_page):
    """Project one Service asset page into the public compact MCP response model.

    Args:
        asset_summary_page: Complete asset page returned by the Service baseline.

    Returns:
        Public compact search page carrying every declared item field.
    """
    return AssetSearchPage(
        asset_search_items=[
            CompactAssetRecord(
                asset_record_identifier=asset_summary_item.asset_record_identifier,
                asset_display_name=asset_summary_item.asset_display_name,
                asset_media_type=asset_summary_item.asset_media_type,
                asset_file_count=asset_summary_item.asset_file_count,
                asset_row_version=asset_summary_item.asset_row_version,
                asset_search_match=asset_summary_item.file_match_record,
            )
            for asset_summary_item in asset_summary_page.page_item_records
        ],
        matched_asset_count=asset_summary_page.total_item_count,
        next_page_cursor=asset_summary_page.next_page_cursor,
    )


def measure_mcp_equipment_list(
    benchmark_scenario_context: BenchmarkScenarioContext,
) -> None:
    """Measure MCP discovery, connection and equipment projections over real HTTP.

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
            with run_mcp_application(
                benchmark_temporary_root_path,
                asyncio_event_bridge,
            ) as (
                running_application_instance,
                mcp_protocol_client,
                listener_endpoint_url,
            ):
                with running_application_instance.library_storage_manager.acquire_library_service_binding() as setup_service_binding:
                    equipment_profile_service = setup_service_binding.active_library_services.equipment_device_service
                    database_transaction_manager = equipment_profile_service.database_transaction_manager
                    create_benchmark_equipment_profiles(database_transaction_manager, equipment_seed_row_count)
                    equipment_query_scenarios = build_equipment_query_scenarios(equipment_profile_service, 50)
                    first_equipment_profile = equipment_profile_service.list_equipment_profiles(
                        EquipmentListInput(limit=1)
                    ).page_item_records[0]
                    scenario_fingerprints_by_name = {}
                    for equipment_query_scenario in equipment_query_scenarios:
                        equipment_list_query = EquipmentListInput.model_validate(
                            equipment_query_scenario.query_parameter_mapping
                        )
                        expected_service_page = equipment_profile_service.list_equipment_profiles(equipment_list_query)
                        scenario_fingerprints_by_name[equipment_query_scenario.query_case_name] = calculate_public_projection_fingerprint(
                            expected_service_page,
                            should_mask_protocol_references=True,
                        )
                    id_detail_fingerprint = calculate_public_projection_fingerprint(
                        equipment_profile_service.get_equipment_profile(
                            first_equipment_profile.equipment_profile_identifier
                        )
                    )
                    name_detail_fingerprint = calculate_public_projection_fingerprint(
                        equipment_profile_service.get_equipment_profile(
                            first_equipment_profile.profile_display_name
                        )
                    )
                mcp_last_page_cursor = asyncio_event_bridge.run_coroutine_to_completion(_resolve_mcp_last_page_cursor(mcp_protocol_client, 50))

                discovery_protocol_cases = (
                    ("categories", "list_tool_categories", {}),
                    ("category-tools-equipment", "list_category_tools", {"category": "equipment"}),
                    ("usage-guide", "usage_guide", {}),
                )
                for (
                    discovery_case_label,
                    discovery_tool_name,
                    discovery_operation_arguments,
                ) in discovery_protocol_cases:
                    for benchmark_trial_index in range(
                        benchmark_scenario_context.warmup_trial_count
                        + benchmark_scenario_context.formal_trial_count
                    ):
                        benchmark_trial_context = benchmark_scenario_context.create_trial_context(
                            f"mcp-{discovery_case_label}",
                            benchmark_trial_index,
                            is_declared_trial_warmup=benchmark_trial_index
                            < benchmark_scenario_context.warmup_trial_count,
                            declared_trial_load={"rows": equipment_seed_row_count, "kind": "discovery"},
                            declared_trial_database=database_transaction_manager,
                        )
                        discovery_metric_values: dict[str, int | float] = {}

                        def measure_discovery_protocol_call(
                            *,
                            benchmark_trial_context=benchmark_trial_context,
                            discovery_tool_name=discovery_tool_name,
                            discovery_operation_arguments=discovery_operation_arguments,
                            discovery_metric_values=discovery_metric_values,
                        ):
                            """Invoke one public MCP discovery entry.

                            Args:
                                benchmark_trial_context: Current benchmark trial context.
                                discovery_tool_name: Public discovery tool name to invoke.
                                discovery_operation_arguments: Arguments for the discovery entry.
                                discovery_metric_values: Mutable metric map for this trial.
                            """
                            with _build_trial_profiler_span(benchmark_trial_context):
                                mcp_tool_result = asyncio_event_bridge.run_coroutine_to_completion(
                                    _invoke_mcp_protocol_operation(
                                        mcp_protocol_client,
                                        discovery_tool_name,
                                        discovery_operation_arguments,
                                        should_wrap_business_operation=False,
                                    )
                                )
                            discovery_metric_values["response_bytes"] = _calculate_mcp_result_bytes(mcp_tool_result)
                            return mcp_tool_result

                        def validate_discovery_protocol_result(
                            mcp_tool_result,
                            *,
                            discovery_tool_name=discovery_tool_name,
                        ):
                            """Validate the public discovery result shape.

                            Args:
                                mcp_tool_result: Result returned by one discovery entry.
                                discovery_tool_name: Public discovery tool name that produced it.
                            """
                            _assert_discovery_payload(mcp_tool_result, discovery_tool_name)

                        benchmark_trial_context.measure_operation_call(
                            measure_discovery_protocol_call,
                            validate_record_value_callback=validate_discovery_protocol_result,
                            declared_check_record=f"{discovery_tool_name}: public MCP discovery returns valid content",
                            collected_metric_records=discovery_metric_values,
                        )

                for benchmark_trial_index in range(
                    benchmark_scenario_context.warmup_trial_count
                    + benchmark_scenario_context.formal_trial_count
                ):
                    connect_trial_context = benchmark_scenario_context.create_trial_context(
                        "mcp-connect-guide",
                        benchmark_trial_index,
                        is_declared_trial_warmup=benchmark_trial_index
                        < benchmark_scenario_context.warmup_trial_count,
                        declared_trial_load={"rows": equipment_seed_row_count, "kind": "connect"},
                        declared_trial_database=database_transaction_manager,
                    )
                    connect_metric_values: dict[str, int | float] = {}

                    def measure_connection_guide_call(
                        *,
                        connect_trial_context=connect_trial_context,
                        connect_metric_values=connect_metric_values,
                    ):
                        """Connect a fresh MCP client and read the public usage guide.

                        Args:
                            connect_trial_context: Current connection benchmark trial context.
                            connect_metric_values: Mutable metric map for this trial.
                        """

                        async def connect_and_read_usage_guide():
                            """Open a fresh Streamable HTTP client and call usage_guide."""
                            async with Client(listener_endpoint_url) as fresh_mcp_client:
                                return await _invoke_mcp_protocol_operation(
                                    fresh_mcp_client,
                                    "usage_guide",
                                    {},
                                    should_wrap_business_operation=False,
                                )

                        with _build_trial_profiler_span(connect_trial_context):
                            mcp_tool_result = asyncio_event_bridge.run_coroutine_to_completion(connect_and_read_usage_guide())
                        connect_metric_values["response_bytes"] = _calculate_mcp_result_bytes(mcp_tool_result)
                        return mcp_tool_result

                    def validate_guide_protocol_result(mcp_tool_result):
                        """Validate the first-connection usage guide payload.

                        Args:
                            mcp_tool_result: Result returned by the usage_guide entry.
                        """
                        _assert_discovery_payload(mcp_tool_result, "usage_guide")

                    connect_trial_context.measure_operation_call(
                        measure_connection_guide_call,
                        validate_record_value_callback=validate_guide_protocol_result,
                        declared_check_record="first MCP connection and guide are valid",
                        collected_metric_records=connect_metric_values,
                    )

                for equipment_query_scenario in equipment_query_scenarios:
                    equipment_query_parameters = equipment_query_scenario.query_parameter_mapping
                    equipment_list_query = EquipmentListInput.model_validate(equipment_query_parameters)
                    expected_projection_fingerprint = scenario_fingerprints_by_name[equipment_query_scenario.query_case_name]
                    for benchmark_trial_index in range(
                        benchmark_scenario_context.warmup_trial_count
                        + benchmark_scenario_context.formal_trial_count
                    ):
                        is_warmup_trial = (
                            benchmark_trial_index
                            < benchmark_scenario_context.warmup_trial_count
                        )
                        protocol_execution_order = ("direct", "mcp") if benchmark_trial_index % 2 == 0 else ("mcp", "direct")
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
                            if protocol_path_name == "mcp":
                                mcp_query_parameters = (
                                    {**equipment_query_parameters, "after": mcp_last_page_cursor}
                                    if equipment_query_scenario.query_case_name == "last_page"
                                    else equipment_query_parameters
                                )

                                def measure_mcp_equipment_request(
                                    *,
                                    benchmark_trial_context=benchmark_trial_context,
                                    equipment_query_parameters=mcp_query_parameters,
                                    measured_metric_values=measured_metric_values,
                                ):
                                    """Run the measured public call_tool equipment request.

                                    Args:
                                        benchmark_trial_context: Current benchmark trial context.
                                        equipment_query_parameters: Equipment query argument mapping.
                                        measured_metric_values: Mutable metric map for this trial.
                                    """
                                    with _build_trial_profiler_span(benchmark_trial_context):
                                        mcp_tool_result = asyncio_event_bridge.run_coroutine_to_completion(
                                            _invoke_mcp_protocol_operation(
                                                mcp_protocol_client,
                                                "equipment_list",
                                                equipment_query_parameters,
                                                should_wrap_business_operation=True,
                                            )
                                        )
                                    measured_metric_values["response_bytes"] = _calculate_mcp_result_bytes(mcp_tool_result)
                                    return mcp_tool_result.structured_content

                                measured_operation_action = measure_mcp_equipment_request
                            else:

                                def measure_direct_equipment_request(
                                    *,
                                    benchmark_trial_context=benchmark_trial_context,
                                    equipment_list_query=equipment_list_query,
                                    running_application_instance=running_application_instance,
                                ):
                                    """Run one direct equipment Service call under an active lease.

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

                                measured_operation_action = measure_direct_equipment_request

                            def validate_equipment_projection(
                                actual_projection_value,
                                *,
                                expected_projection_fingerprint=expected_projection_fingerprint,
                            ):
                                """Validate the complete public equipment projection.

                                Args:
                                    actual_projection_value: Structured MCP or direct Service result.
                                    expected_projection_fingerprint: Expected canonical projection digest.
                                """
                                _assert_projection_fingerprint(
                                    actual_projection_value,
                                    expected_projection_fingerprint,
                                    should_mask_protocol_references=True,
                                )

                            benchmark_trial_context.measure_operation_call(
                                measured_operation_action,
                                validate_record_value_callback=validate_equipment_projection,
                                declared_check_record=f"{equipment_query_scenario.query_case_name}: MCP call_tool matches direct projection",
                                collected_metric_records=measured_metric_values,
                            )

                equipment_get_cases = (
                    (
                        "equipment-get-id",
                        {"id": first_equipment_profile.equipment_profile_identifier},
                        id_detail_fingerprint,
                    ),
                    (
                        "equipment-get-name",
                        {"name": first_equipment_profile.profile_display_name},
                        name_detail_fingerprint,
                    ),
                )
                for (
                    get_case_label,
                    get_operation_arguments,
                    expected_get_fingerprint,
                ) in equipment_get_cases:
                    for benchmark_trial_index in range(
                        benchmark_scenario_context.warmup_trial_count
                        + benchmark_scenario_context.formal_trial_count
                    ):
                        get_trial_context = benchmark_scenario_context.create_trial_context(
                            f"mcp-{get_case_label}",
                            benchmark_trial_index,
                            is_declared_trial_warmup=benchmark_trial_index
                            < benchmark_scenario_context.warmup_trial_count,
                            declared_trial_load={"rows": equipment_seed_row_count, "kind": "detail"},
                            declared_trial_database=database_transaction_manager,
                        )
                        get_metric_values: dict[str, int | float] = {}

                        def measure_equipment_get_request(
                            *,
                            get_trial_context=get_trial_context,
                            get_operation_arguments=get_operation_arguments,
                            get_metric_values=get_metric_values,
                        ):
                            """Run one public call_tool equipment_get request.

                            Args:
                                get_trial_context: Current detail benchmark trial context.
                                get_operation_arguments: Equipment detail operation arguments.
                                get_metric_values: Mutable metric map for this trial.
                            """
                            with _build_trial_profiler_span(get_trial_context):
                                mcp_tool_result = asyncio_event_bridge.run_coroutine_to_completion(
                                    _invoke_mcp_protocol_operation(
                                        mcp_protocol_client,
                                        "equipment_get",
                                        get_operation_arguments,
                                        should_wrap_business_operation=True,
                                    )
                                )
                            get_metric_values["response_bytes"] = _calculate_mcp_result_bytes(mcp_tool_result)
                            return mcp_tool_result.structured_content

                        def validate_equipment_get_projection(
                            actual_projection_value,
                            *,
                            expected_get_fingerprint=expected_get_fingerprint,
                        ):
                            """Validate the complete public equipment detail projection.

                            Args:
                                actual_projection_value: Structured MCP equipment detail payload.
                                expected_get_fingerprint: Expected canonical detail projection digest.
                            """
                            _assert_projection_fingerprint(
                                actual_projection_value,
                                expected_get_fingerprint,
                                should_mask_protocol_references=False,
                            )

                        get_trial_context.measure_operation_call(
                            measure_equipment_get_request,
                            validate_record_value_callback=validate_equipment_get_projection,
                            declared_check_record=f"{get_case_label}: MCP detail matches direct target projection",
                            collected_metric_records=get_metric_values,
                        )
        finally:
            asyncio_event_bridge.close_event_loop()


def measure_mcp_asset_library(
    benchmark_scenario_context: BenchmarkScenarioContext,
) -> None:
    """Measure MCP asset-library projections against direct Service baselines.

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
            with run_mcp_application(
                benchmark_temporary_root_path,
                asyncio_event_bridge,
            ) as (
                running_application_instance,
                mcp_protocol_client,
                _listener_endpoint_url,
            ):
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
                result_asset_identifier = seeded_library_state["result_id"]

                def list_unicode_compact_summaries(library_service_registry):
                    """Read and compact-project the Unicode asset search page.

                    Args:
                        library_service_registry: Active library services lease to query.

                    Returns:
                        Public compact asset search page.
                    """
                    return _project_compact_asset_search(
                        library_service_registry.asset_record_service.list_asset_summaries(AssetPageQueryInput(limit=10, q="北京"))
                    )

                def list_sequence_summary_page(library_service_registry):
                    """Read the sequence-filtered asset summary page.

                    Args:
                        library_service_registry: Active library services lease to query.

                    Returns:
                        Complete service asset page for sequence assets.
                    """
                    return library_service_registry.asset_record_service.list_asset_summaries(AssetPageQueryInput(limit=50, media_type=["sequence"]))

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

                def read_sequence_asset_files(library_service_registry):
                    """Read the first sequence file page from one service registry.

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

                def report_filter_asset_statistics(library_service_registry):
                    """Read filter-grouped asset statistics from one service registry.

                    Args:
                        library_service_registry: Active library services lease to query.

                    Returns:
                        Complete service statistics result grouped by filter.
                    """
                    return library_service_registry.asset_record_service.report_asset_statistics(AssetStatisticsQueryInput(group_by="filter"))

                def read_result_asset_provenance(library_service_registry):
                    """Read ordered provenance from one service registry.

                    Args:
                        library_service_registry: Active library services lease to query.

                    Returns:
                        Complete service source page for the result asset.
                    """
                    return library_service_registry.asset_record_service.read_asset_provenance(
                        result_asset_identifier,
                        AssetSourcePageQueryInput(limit=50),
                    )

                def read_primary_asset_references(library_service_registry):
                    """Read derived-result references from one service registry.

                    Args:
                        library_service_registry: Active library services lease to query.

                    Returns:
                        Complete service reference page for the primary asset.
                    """
                    return library_service_registry.asset_record_service.read_asset_reference_page(
                        first_asset_record.asset_record_identifier,
                        AssetRelationPageQueryInput(relation="derived_result", limit=50),
                    )

                mcp_asset_cases = (
                    (
                        "asset-search-unicode",
                        list_unicode_compact_summaries,
                        "asset_search",
                        {"q": "北京", "limit": 10},
                    ),
                    (
                        "asset-search-summary",
                        list_sequence_summary_page,
                        "asset_search",
                        {"view": "summary", "limit": 50, "media_type": ["sequence"]},
                    ),
                    (
                        "asset-get",
                        read_primary_asset_detail,
                        "asset_get",
                        {"asset_id": first_asset_record.asset_record_identifier},
                    ),
                    (
                        "asset-files",
                        read_sequence_asset_files,
                        "asset_files",
                        {
                            "asset_id": first_sequence_record.asset_record_identifier,
                            "expected_version": first_sequence_record.asset_row_version,
                            "limit": 50,
                        },
                    ),
                    (
                        "asset-statistics",
                        report_filter_asset_statistics,
                        "asset_statistics",
                        {"group_by": "filter"},
                    ),
                    (
                        "asset-provenance",
                        read_result_asset_provenance,
                        "asset_provenance",
                        {"asset_id": result_asset_identifier, "limit": 50},
                    ),
                    (
                        "asset-references",
                        read_primary_asset_references,
                        "asset_references",
                        {
                            "asset_id": first_asset_record.asset_record_identifier,
                            "relation": "derived_result",
                            "limit": 50,
                        },
                    ),
                )
                for (
                    asset_case_label,
                    direct_service_action,
                    mcp_tool_name,
                    mcp_operation_arguments,
                ) in mcp_asset_cases:
                    with running_application_instance.library_storage_manager.acquire_library_service_binding() as expected_service_binding:
                        expected_service_result = direct_service_action(expected_service_binding.active_library_services)
                    expected_projection_fingerprint = calculate_public_projection_fingerprint(
                        expected_service_result,
                        should_mask_protocol_references=True,
                    )
                    for benchmark_trial_index in range(
                        benchmark_scenario_context.warmup_trial_count
                        + benchmark_scenario_context.formal_trial_count
                    ):
                        is_warmup_trial = (
                            benchmark_trial_index
                            < benchmark_scenario_context.warmup_trial_count
                        )
                        protocol_execution_order = ("direct", "mcp") if benchmark_trial_index % 2 == 0 else ("mcp", "direct")
                        for protocol_path_name in protocol_execution_order:
                            benchmark_trial_context = benchmark_scenario_context.create_trial_context(
                                f"{asset_case_label}-{protocol_path_name}",
                                benchmark_trial_index,
                                is_declared_trial_warmup=is_warmup_trial,
                                declared_trial_load={
                                    "rows": asset_seed_row_count,
                                    "case": asset_case_label,
                                    "path": protocol_path_name,
                                },
                                declared_trial_database=database_transaction_manager,
                            )
                            measured_metric_values: dict[str, int | float] = {}
                            if protocol_path_name == "mcp":

                                def measure_mcp_library_request(
                                    *,
                                    benchmark_trial_context=benchmark_trial_context,
                                    mcp_tool_name=mcp_tool_name,
                                    mcp_operation_arguments=mcp_operation_arguments,
                                    measured_metric_values=measured_metric_values,
                                ):
                                    """Run the measured public call_tool asset-library request.

                                    Args:
                                        benchmark_trial_context: Current benchmark trial context.
                                        mcp_tool_name: Public MCP asset-library tool name.
                                        mcp_operation_arguments: Asset-library operation arguments.
                                        measured_metric_values: Mutable metric map for this trial.
                                    """
                                    with _build_trial_profiler_span(benchmark_trial_context):
                                        mcp_tool_result = asyncio_event_bridge.run_coroutine_to_completion(
                                            _invoke_mcp_protocol_operation(
                                                mcp_protocol_client,
                                                mcp_tool_name,
                                                mcp_operation_arguments,
                                                should_wrap_business_operation=True,
                                            )
                                        )
                                    measured_metric_values["response_bytes"] = _calculate_mcp_result_bytes(mcp_tool_result)
                                    return mcp_tool_result.structured_content

                                measured_operation_action = measure_mcp_library_request
                            else:

                                def measure_direct_library_request(
                                    *,
                                    benchmark_trial_context=benchmark_trial_context,
                                    direct_service_action=direct_service_action,
                                    running_application_instance=running_application_instance,
                                ):
                                    """Run one direct asset-library Service call under an active lease.

                                    Args:
                                        benchmark_trial_context: Current benchmark trial context.
                                        direct_service_action: Direct Service action under test.
                                        running_application_instance: Active application owning storage.
                                    """
                                    with _build_trial_profiler_span(benchmark_trial_context):
                                        with (
                                            running_application_instance.library_storage_manager.acquire_library_service_binding() as direct_service_binding
                                        ):
                                            return direct_service_action(direct_service_binding.active_library_services)

                                measured_operation_action = measure_direct_library_request

                            def validate_library_projection(
                                actual_projection_value,
                                *,
                                expected_projection_fingerprint=expected_projection_fingerprint,
                            ):
                                """Validate the complete public asset-library projection.

                                Args:
                                    actual_projection_value: Structured MCP or direct Service result.
                                    expected_projection_fingerprint: Expected canonical projection digest.
                                """
                                _assert_projection_fingerprint(
                                    actual_projection_value,
                                    expected_projection_fingerprint,
                                    should_mask_protocol_references=True,
                                )

                            benchmark_trial_context.measure_operation_call(
                                measured_operation_action,
                                validate_record_value_callback=validate_library_projection,
                                declared_check_record=f"{asset_case_label}: MCP projection matches direct Service",
                                collected_metric_records=measured_metric_values,
                            )
        finally:
            asyncio_event_bridge.close_event_loop()


MCP_BUSINESS_SCENARIOS = (
    BenchmarkScenarioDefinition(
        benchmark_scenario_identifier="mcp.equipment_list",
        scenario_layer_name="mcp",
        business_domain_name="equipment",
        scenario_display_title="MCP connection, discovery and equipment calls",
        scenario_description_text="First connection/guide, category discovery, call_tool equipment list/detail and direct Service comparison.",
        scenario_owner_name="tests/performance/mcp",
        scenario_entry_file_path="tests/performance/mcp/business.py",
        scenario_runner_callback=measure_mcp_equipment_list,
        scale_definitions_by_name={
            "smoke": {"rows": 100},
            "standard": {"rows": 1000},
            "large": {"rows": 10000},
        },
        search_tag_names=("mcp", "equipment", "discovery", "schema"),
    ),
    BenchmarkScenarioDefinition(
        benchmark_scenario_identifier="mcp.asset_library",
        scenario_layer_name="mcp",
        business_domain_name="asset_library",
        scenario_display_title="MCP asset search, projection and references",
        scenario_description_text="call_tool search compact/summary, detail, files, statistics, provenance and derived references.",
        scenario_owner_name="tests/performance/mcp",
        scenario_entry_file_path="tests/performance/mcp/business.py",
        scenario_runner_callback=measure_mcp_asset_library,
        scale_definitions_by_name={
            "smoke": {"rows": 100},
            "standard": {"rows": 1000},
            "large": {"rows": 10000},
        },
        search_tag_names=("mcp", "assets", "projection", "schema"),
    ),
)
