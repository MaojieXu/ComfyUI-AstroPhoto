"""Parameter grids through the public MCP envelope and real IMAGE leases."""

import asyncio
import base64
from types import SimpleNamespace as StubRecordObject

import imagecodecs
import numpy
import pytest
from fastmcp import Client
from tests.support.nodes.service_parameter_trials import open_native_trial_environment, publish_native_record

from astrophoto.mcp.discovery import PublicOperationCatalog
from astrophoto.mcp.operations.node_preview import build_domain_operations
from astrophoto.mcp.server import create_mcp_server
from astrophoto.schemas.workflow import WorkflowCallResult


@pytest.fixture
def parameter_grid_fixture(tmp_path, request):
    """Build a temporary node result cache with one published parameter trial.

    Args:
        tmp_path: Per-test temporary directory for the node result cache.
        request: Pytest request carrying optional search parametrization.
    """
    is_search_trial = getattr(request, "param", None) == "search"
    image_backend_call_records = []
    workflow_dispatch_records = []

    def run_image_backend(
        executable_file_path,
        source_batch_pixels,
        **backend_keyword_options,
    ):
        """Record each native computation and scale its original input.

        Args:
            executable_file_path: Configured backend executable path.
            source_batch_pixels: Floating-point BHWC source array.
            backend_keyword_options: Source key, cancellation callback, and parameter IDs.

        Returns:
            Scaled array in the same layout.
        """
        execution_cancellation_callback = backend_keyword_options["cancel"]
        is_linked_channels = backend_keyword_options["linked"]
        source_node_reference = backend_keyword_options["source_key"]
        execution_cancellation_callback()
        if is_search_trial:
            shadows_clipping_value = backend_keyword_options["shadowsclip"]
            target_background_value = backend_keyword_options["targetbg"]
            image_backend_call_records.append((source_node_reference, shadows_clipping_value, target_background_value, is_linked_channels))
            return source_batch_pixels * (target_background_value * 10)
        parameter_gain_multiplier = backend_keyword_options["gain"]
        image_backend_call_records.append((source_node_reference, parameter_gain_multiplier, is_linked_channels))
        return source_batch_pixels * parameter_gain_multiplier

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
        return WorkflowCallResult(
            is_call_successful=True,
            result_payload_mapping={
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

    with open_native_trial_environment(
        tmp_path, run_image_backend, is_search_trial=is_search_trial, minimum_gain_value=0
    ) as native_trial_environment:
        published_trial_reference = native_trial_environment.current_image_reference
        application_runtime_stub = StubRecordObject(
            is_image_demo_enabled=True,
            is_cache_available=True,
            is_stopping_requests=False,
            canvas_result_cache=native_trial_environment.canvas_cache_service,
            application_runtime_context=StubRecordObject(is_trusted_local_host=True),
            workflow_router_service=StubRecordObject(dispatch_workflow_request=resolve_preview_source),
            software_registry_service=native_trial_environment.software_control_service,
        )
        yield (
            application_runtime_stub,
            image_backend_call_records,
            workflow_dispatch_records,
            native_trial_environment.parent_result_reference,
            published_trial_reference,
            lambda: publish_native_record(native_trial_environment.node_result_store, 1, "1", native_trial_environment.source_pixel_values),
        )


def build_preview_catalog(application_runtime_stub):
    """Build a preview catalog for the synthetic application runtime."""
    return PublicOperationCatalog(
        {"node_preview": "Preview"},
        build_domain_operations(application_runtime_stub),
    )


def decode_comparison_grid(comparison_tool_reply):
    """Decode the image content attached to a public MCP comparison response.

    Args:
        comparison_tool_reply: Public tool result with structured metadata and a PNG.
    """
    encoded_grid_image = next(
        content_part_record.data for content_part_record in comparison_tool_reply.content if content_part_record.type == "image"
    )
    return imagecodecs.png_decode(base64.b64decode(encoded_grid_image))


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
                    expected_generation=published_trial_reference.result_publication_generation,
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
                decoded_grid_image = decode_comparison_grid(comparison_tool_reply)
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
            assert list(rendered_tile_records) == [f"#{candidate_label_index}" for candidate_label_index in range(1, 31)]

    asyncio.run(verify_ranked_parameter_search())
    assert len(image_backend_call_records) == 32
    assert all(backend_call_record[0] == parent_trial_reference for backend_call_record in image_backend_call_records)
    assert (
        application_runtime_stub.canvas_result_cache.node_result_store.resolve_image_trial_record(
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
            decoded_grid_image = decode_comparison_grid(comparison_tool_reply)
            assert len(comparison_result_payload["panels"]) == 6
            for rendered_panel_record, expected_pixel_value in zip(
                comparison_result_payload["panels"],
                [26, 51, 77, 102, 77, 51],
                strict=True,
            ):
                panel_left_pixel, panel_top_pixel = rendered_panel_record["position"]
                assert numpy.all(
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
    assert application_runtime_stub.canvas_result_cache.node_result_store.resolve_image_trial_record(
        published_trial_reference
    ).selected_parameter_values == {"gain": 2.0, "linked": True}


@pytest.mark.parametrize(
    "invalid_variant_payload",
    [{"gain": True}, {"gain": -1}, {"gain": 6}, {"linked": 1}, {"other": 1}],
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
    assert invalid_variant_result["data"]["field"] == next(iter(invalid_variant_payload))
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


def test_frame_comparison_is_discoverable_without_demo():
    application_runtime_stub = StubRecordObject(is_image_demo_enabled=False, workflow_router_service=object())
    assert "compare_parameters" in {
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
    resolve_original_request = application_runtime_stub.workflow_router_service.dispatch_workflow_request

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
            return WorkflowCallResult(
                is_call_successful=False,
                failure_message_text="PREVIEW_STALE",
            )
        return resolve_original_request(
            public_operation_name,
            workflow_request_payload,
        )

    application_runtime_stub.workflow_router_service.dispatch_workflow_request = dispatch_changed_workflow_request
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

    def raise_parameter_comparison_error(
        node_result_store,
        software_control_service,
        published_image_reference,
        preview_comparison_request,
        application_stopping_predicate,
    ):
        """Raise the configured parameter comparison failure."""
        raise simulated_comparison_failure

    monkeypatch.setattr(
        "astrophoto.mcp.operations.node_preview.compare_node_parameters",
        raise_parameter_comparison_error,
    )
    parameter_comparison_result = build_preview_catalog(preview_application_record).invoke_declared_operation(
        "compare_parameters",
        {"canvas_id": 1, "node_id": 2, "variants": [{"gain": 3}]},
    )
    assert parameter_comparison_result["ok"] is False
    assert parameter_comparison_result["error"] == expected_preview_error
    assert "private-value" not in str(parameter_comparison_result)
