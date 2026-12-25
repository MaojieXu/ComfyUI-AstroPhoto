"""Parameter grids through the public MCP envelope and real IMAGE leases."""

import asyncio
import base64
from types import SimpleNamespace as StubRecordObject

import imagecodecs
import numpy as np
import pytest
from fastmcp import Client

from astrophoto.core.config.system import RuntimeCacheSettings
from astrophoto.mcp.discovery import PublicOperationCatalog
from astrophoto.mcp.operations.node_preview import build_domain_operations
from astrophoto.mcp.server import create_mcp_server
from astrophoto.schemas.workflow import Result
from astrophoto.services.nodes.cache import CanvasCacheNodeRecord, CanvasCacheSnapshotRecord, CanvasResultCache
from astrophoto.services.nodes.results import ImageParameterTrialRecord, PublishedResultMetadata


@pytest.fixture
def parameter_grid_fixture(tmp_path, request):
    """Build a temporary node result cache with one published parameter trial.

    Args:
        tmp_path: Per-test temporary directory for the node result cache.
        request: Pytest request carrying optional search parametrization.
    """
    canvas_result_cache = CanvasResultCache(
        tmp_path,
        RuntimeCacheSettings(minimum_free_bytes=0),
    )
    canvas_result_cache.start_canvas_cache(frozenset({"Test"}))
    canvas_node_records = [
        CanvasCacheNodeRecord(
            id=str(canvas_node_identifier),
            name="Test",
            type="Test",
        )
        for canvas_node_identifier in (1, 2)
    ]
    canvas_result_cache.sync_canvas_cache(CanvasCacheSnapshotRecord(canvas="grid", nodes=canvas_node_records))
    image_backend_call_records = []
    workflow_dispatch_records = []
    source_pixel_array = np.full((1, 6, 8, 3), 0.1, np.float32)

    def publish_trial_image(
        canvas_node_identifier,
        input_pixel_array,
        parameter_trial_record=None,
    ):
        """Publish one synthetic native IMAGE result in the test cache.

        Args:
            canvas_node_identifier: Native worker node identifier.
            input_pixel_array: Floating-point channel-first source pixels.
            parameter_trial_record: Optional parameter trial recipe attached to the result.

        Returns:
            Published image reference.
        """
        native_image_tensor = StubRecordObject(detach=lambda: StubRecordObject(numpy=lambda: input_pixel_array))
        with canvas_result_cache.node_result_store.open_native_image_writer(
            1,
            canvas_node_identifier,
            "preview",
            "Test",
        ) as (_, save_image_callback):
            return save_image_callback(
                "image",
                native_image_tensor,
                PublishedResultMetadata(),
                parameter_trial_record.source_node_reference if parameter_trial_record else None,
                image_trial_record=parameter_trial_record,
            )

    def run_image_backend(
        executable_file_path,
        source_pixel_values,
        *,
        source_key,
        cancel,
        gain,
        linked,
    ):
        """Run the synthetic gain-based IMAGE backend.

        Args:
            executable_file_path: Configured backend executable path.
            source_pixel_values: Floating-point channel-first source pixels.
            source_key: Source publication reference used for reuse checks.
            cancel: Callback invoked before each backend step.
            gain: Gain multiplier applied to source pixels.
            linked: Whether channels share one display stretch.

        Returns:
            Scaled floating-point channel-first pixels.
        """
        cancel()
        image_backend_call_records.append((source_key, gain, linked))
        return source_pixel_values * gain

    declared_parameter_records = [
        StubRecordObject(id="gain", default=2.0, min=0, max=5),
        StubRecordObject(id="linked", default=True, min=None, max=None),
    ]
    baseline_parameter_values = {"gain": 2.0, "linked": True}
    image_backend_callback = run_image_backend
    if getattr(request, "param", None) == "search":
        baseline_parameter_values = {
            "shadowsclip": -10.0,
            "targetbg": 1.0,
            "linked": True,
        }
        declared_parameter_records = [
            StubRecordObject(
                id=node_parameter_name,
                default=default_parameter_value,
                min=None,
                max=None,
            )
            for node_parameter_name, default_parameter_value in baseline_parameter_values.items()
        ]

        def run_search_backend(
            executable_file_path,
            source_pixel_values,
            *,
            source_key,
            cancel,
            shadowsclip,
            targetbg,
            linked,
        ):
            """Run the synthetic search-based IMAGE backend.

            Args:
                executable_file_path: Configured backend executable path.
                source_pixel_values: Floating-point channel-first source pixels.
                source_key: Source publication reference used for reuse checks.
                cancel: Callback invoked before each backend step.
                shadowsclip: Shadow clip parameter value.
                targetbg: Target background parameter value.
                linked: Whether channels share one display stretch.

            Returns:
                Scaled floating-point channel-first pixels.
            """
            cancel()
            image_backend_call_records.append(
                (
                    source_key,
                    shadowsclip,
                    targetbg,
                    linked,
                )
            )
            return source_pixel_values * (targetbg * 10)

        image_backend_callback = run_search_backend
    node_entry_record = StubRecordObject(
        node=StubRecordObject(
            parameters=declared_parameter_records,
            image_backend=image_backend_callback,
        ),
        bundle=object(),
    )
    parent_trial_reference = publish_trial_image("1", source_pixel_array)
    published_trial_reference = publish_trial_image(
        "2",
        source_pixel_array * 2,
        ImageParameterTrialRecord(
            node_entry_record,
            parent_trial_reference,
            baseline_parameter_values,
        ),
    )

    def resolve_preview_source(
        public_operation_name,
        workflow_request_payload,
    ):
        """Resolve the synthetic published source for one workflow request.

        Args:
            public_operation_name: Requested workflow operation name.
            workflow_request_payload: Workflow request payload being dispatched.

        Returns:
            Workflow result naming the published preview generation.
        """
        workflow_dispatch_records.append(public_operation_name)
        return Result(
            ok=True,
            data={
                "sources": [
                    dict(
                        canvas_id=1,
                        node_id="2",
                        generation=published_trial_reference.result_publication_generation,
                        port="image",
                    )
                ]
            },
        )

    software_program_stub = StubRecordObject(
        is_program_current=lambda: True,
        executable_file_path=tmp_path,
    )
    application_runtime_stub = StubRecordObject(
        image_demo=True,
        cache_available=True,
        stopping=False,
        node_cache=canvas_result_cache,
        application_runtime_context=StubRecordObject(is_trusted_local_host=True),
        workflow=StubRecordObject(
            call=resolve_preview_source,
            dispatch_workflow_request=resolve_preview_source,
        ),
        software=StubRecordObject(
            is_software_enabled=lambda _: True,
            get_software_program=lambda _: software_program_stub,
        ),
    )
    yield (
        application_runtime_stub,
        image_backend_call_records,
        workflow_dispatch_records,
        parent_trial_reference,
        published_trial_reference,
        lambda: publish_trial_image("1", source_pixel_array),
    )
    canvas_result_cache.close_canvas_cache()


def build_preview_catalog(application_runtime_stub):
    """Build a preview catalog for the synthetic application runtime."""
    return PublicOperationCatalog(
        {"node_preview": "Preview"},
        build_domain_operations(application_runtime_stub),
    )


@pytest.mark.parametrize(
    "parameter_grid_fixture",
    ["search"],
    indirect=True,
)
def test_ranked_reference_uses_original_and_preserves_canvas(
    parameter_grid_fixture,
):
    (
        application_runtime_stub,
        image_backend_call_records,
        _,
        parent_trial_reference,
        published_trial_reference,
        _,
    ) = parameter_grid_fixture

    async def verify_ranked_parameter_search():
        """Verify ranked search reuses the original source and preserves the canvas."""
        async with Client(create_mcp_server(build_preview_catalog(application_runtime_stub))) as mcp_protocol_client:
            await mcp_protocol_client.call_tool(
                "list_category_tools",
                {"category": "node_preview"},
            )
            rendered_tile_records = {}
            for search_request_payload, winning_candidate_index in [
                ({}, None),
                ({"leaders": [1, 2]}, 1),
                ({"leaders": [1, 2], "finalists": [16, 12]}, 16),
            ]:
                comparison_tool_arguments = dict(
                    canvas_id=1,
                    node_id=2,
                    expected_generation=(published_trial_reference.result_publication_generation),
                    search=search_request_payload,
                )
                comparison_tool_reply = await mcp_protocol_client.call_tool(
                    "call_tool",
                    {
                        "name": "compare_parameters",
                        "arguments": comparison_tool_arguments,
                    },
                )
                comparison_result_payload = comparison_tool_reply.structured_content["data"]
                decoded_grid_image = imagecodecs.png_decode(
                    base64.b64decode(
                        next(
                            content_part_record.data
                            for content_part_record in comparison_tool_reply.content
                            if content_part_record.type == "image"
                        )
                    )
                )
                assert comparison_result_payload["computations"] == (11 if winning_candidate_index else 10)
                for panel_ordinal_index, rendered_panel_record in enumerate(comparison_result_payload["panels"]):
                    panel_left_pixel, panel_top_pixel = rendered_panel_record["position"]
                    rendered_tile_bytes = decoded_grid_image[
                        panel_top_pixel : panel_top_pixel + 6,
                        panel_left_pixel : panel_left_pixel + 8,
                    ].tobytes()
                    if panel_ordinal_index == 1 and winning_candidate_index:
                        assert rendered_panel_record["label"] == f"Current (#{winning_candidate_index})"
                        assert (
                            rendered_panel_record["parameters"],
                            rendered_tile_bytes,
                        ) == rendered_tile_records[f"#{winning_candidate_index}"]
                    if panel_ordinal_index >= 2:
                        rendered_tile_records[rendered_panel_record["label"]] = (
                            rendered_panel_record["parameters"],
                            rendered_tile_bytes,
                        )
            assert len(rendered_tile_records) == 30

    asyncio.run(verify_ranked_parameter_search())
    assert len(image_backend_call_records) == 32
    assert all(backend_call_record[0] == parent_trial_reference for backend_call_record in image_backend_call_records)
    assert (
        application_runtime_stub.node_cache.node_result_store.resolve_image_trial_record(
            published_trial_reference
        ).selected_parameter_values["targetbg"]
        == 1.0
    )


def test_compare_parameters_image_reply(parameter_grid_fixture):
    (
        application_runtime_stub,
        image_backend_call_records,
        workflow_dispatch_records,
        parent_trial_reference,
        published_trial_reference,
        _,
    ) = parameter_grid_fixture

    async def verify_parameter_comparison_image():
        """Verify compare_parameters returns the labelled grid PNG and metadata."""
        async with Client(create_mcp_server(build_preview_catalog(application_runtime_stub))) as mcp_protocol_client:
            compare_operation_name = "compare_parameters"
            category_tools_response = await mcp_protocol_client.call_tool(
                "list_category_tools",
                {
                    "category": "node_preview",
                    "names": [compare_operation_name],
                },
            )
            assert "variants" in category_tools_response.structured_content["tools"][0]["inputSchema"]["properties"]
            requested_parameter_variants = [
                {"gain": 3},
                {"gain": 4, "linked": False},
                {"gain": 3},
                {"gain": 2},
            ]
            comparison_tool_reply = await mcp_protocol_client.call_tool(
                "call_tool",
                {
                    "name": compare_operation_name,
                    "arguments": dict(
                        canvas_id=1,
                        node_id=2,
                        variants=requested_parameter_variants,
                    ),
                },
            )
            comparison_result_payload = comparison_tool_reply.structured_content["data"]
            assert comparison_result_payload["generation"] == published_trial_reference.result_publication_generation
            assert comparison_result_payload["computations"] == 2
            decoded_grid_image = imagecodecs.png_decode(
                base64.b64decode(
                    next(
                        content_part_record.data
                        for content_part_record in comparison_tool_reply.content
                        if content_part_record.type == "image"
                    )
                )
            )
            assert len(comparison_result_payload["panels"]) == 6
            for rendered_panel_record, expected_pixel_value in zip(
                comparison_result_payload["panels"],
                [26, 51, 77, 102, 77, 51],
                strict=True,
            ):
                panel_left_pixel, panel_top_pixel = rendered_panel_record["position"]
                assert np.all(
                    decoded_grid_image[
                        panel_top_pixel : panel_top_pixel + 6,
                        panel_left_pixel : panel_left_pixel + 8,
                    ]
                    == expected_pixel_value
                )

    asyncio.run(verify_parameter_comparison_image())
    assert image_backend_call_records == [
        (parent_trial_reference, 3, True),
        (parent_trial_reference, 4, False),
    ]
    assert workflow_dispatch_records == ["get_preview", "get_preview"]
    assert application_runtime_stub.node_cache.node_result_store.resolve_image_trial_record(
        published_trial_reference
    ).selected_parameter_values == {"gain": 2.0, "linked": True}


@pytest.mark.parametrize(
    "invalid_variant_payload",
    [{"gain": True}, {"gain": 6}, {"linked": 1}, {"other": 1}],
)
def test_checks_every_variant_before_running(
    parameter_grid_fixture,
    invalid_variant_payload,
):
    application_runtime_stub, image_backend_call_records, *_ = parameter_grid_fixture
    invalid_variant_result = build_preview_catalog(application_runtime_stub).invoke_declared_operation(
        "compare_parameters",
        dict(
            canvas_id=1,
            node_id=2,
            variants=[{"gain": 3}, invalid_variant_payload],
        ),
    )
    assert invalid_variant_result["error"] == "INVALID_PARAMETER"
    assert invalid_variant_result["data"]["variant"] == 2
    assert not image_backend_call_records


def test_stale_or_unsupported_grid(parameter_grid_fixture):
    (
        application_runtime_stub,
        image_backend_call_records,
        _,
        _,
        published_trial_reference,
        replace_source_callback,
    ) = parameter_grid_fixture
    comparison_tool_arguments = dict(
        canvas_id=1,
        node_id=2,
        variants=[{"gain": 3}],
    )
    assert (
        build_preview_catalog(application_runtime_stub).invoke_declared_operation(
            "compare_parameters",
            dict(
                comparison_tool_arguments,
                expected_generation=(published_trial_reference.result_publication_generation + 1),
            ),
        )["error"]
        == "PREVIEW_STALE"
    )
    replace_source_callback()
    assert not build_preview_catalog(application_runtime_stub).invoke_declared_operation(
        "compare_parameters",
        comparison_tool_arguments,
    )["ok"]
    assert not image_backend_call_records
    application_runtime_stub.image_demo = False
    assert "compare_parameters" not in {
        declared_operation_definition.public_operation_name
        for declared_operation_definition in build_domain_operations(application_runtime_stub)
    }


def test_discard_grid_if_user_changes_the_canvas(parameter_grid_fixture):
    (
        application_runtime_stub,
        image_backend_call_records,
        workflow_dispatch_records,
        _,
        _,
        _,
    ) = parameter_grid_fixture
    resolve_original_request = application_runtime_stub.workflow.dispatch_workflow_request

    def dispatch_changed_workflow_request(
        public_operation_name,
        workflow_request_payload,
    ):
        """Return a stale failure after the initial workflow dispatch.

        Args:
            public_operation_name: Workflow operation being dispatched.
            workflow_request_payload: Validated workflow request payload.

        Returns:
            Stale failure after the first dispatch, otherwise the original result.
        """
        if workflow_dispatch_records:
            return Result(ok=False, error="PREVIEW_STALE")
        return resolve_original_request(
            public_operation_name,
            workflow_request_payload,
        )

    application_runtime_stub.workflow.dispatch_workflow_request = dispatch_changed_workflow_request
    comparison_tool_arguments = dict(
        canvas_id=1,
        node_id=2,
        variants=[{"gain": 3}],
        stretch="strong",
        stretch_scope="shared",
    )
    assert (
        build_preview_catalog(application_runtime_stub).invoke_declared_operation(
            "compare_parameters",
            comparison_tool_arguments,
        )["error"]
        == "PREVIEW_STALE"
    )
    assert len(image_backend_call_records) == 1


def test_compare_operations_declare_required_raw_fields(parameter_grid_fixture):
    preview_application_record, *_ = parameter_grid_fixture
    declared_operation_definitions_by_name = {
        declared_operation_definition.public_operation_name: declared_operation_definition
        for declared_operation_definition in build_domain_operations(preview_application_record)
    }
    assert declared_operation_definitions_by_name["compare_parameters"].raw_protocol_fields == frozenset()
    assert declared_operation_definitions_by_name["compare_preview"].raw_protocol_fields == frozenset({"after"})


@pytest.mark.parametrize(
    ("simulated_comparison_failure", "expected_preview_error"),
    [
        (RuntimeError("Preview changed"), "PREVIEW_STALE"),
        (RuntimeError("Software changed"), "PREVIEW_STALE"),
        (RuntimeError("Program or output changed"), "PREVIEW_STALE"),
        (RuntimeError("Cache node is unavailable"), "PREVIEW_UNAVAILABLE"),
        (RuntimeError("Stale or incompatible result"), "PREVIEW_UNAVAILABLE"),
        (RuntimeError("Working file unavailable during read"), "PREVIEW_UNAVAILABLE"),
        (KeyError("private-value"), "PREVIEW_UNAVAILABLE"),
        (OSError("private-value"), "PREVIEW_UNAVAILABLE"),
    ],
)
def test_compare_parameters_classifies_runtime_failures(
    parameter_grid_fixture,
    monkeypatch,
    simulated_comparison_failure,
    expected_preview_error,
):
    preview_application_record, *_ = parameter_grid_fixture

    def report_parameter_comparison_error(
        node_result_store,
        software_control_service,
        published_node_reference,
        parameter_comparison_request,
        application_stopping_predicate,
    ):
        """Raise the configured parameter comparison failure."""
        raise simulated_comparison_failure

    monkeypatch.setattr(
        "astrophoto.mcp.operations.node_preview.compare_node_parameters",
        report_parameter_comparison_error,
    )
    parameter_comparison_result = build_preview_catalog(preview_application_record).invoke_declared_operation(
        "compare_parameters",
        {"canvas_id": 1, "node_id": 2, "variants": [{"gain": 3}]},
    )
    assert parameter_comparison_result["ok"] is False
    assert parameter_comparison_result["error"] == expected_preview_error
    assert "private-value" not in str(parameter_comparison_result)
