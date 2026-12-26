"""Exercise asset rules without a database or host."""

import asyncio
import json
from io import BytesIO

import pytest
from pydantic import ValidationError
from tests.support.application import (
    INSTANCE_IDENTIFIER_HEADER,
    LOCAL_AUTHENTICATION_HEADERS,
    RUNTIME_IDENTIFIER_HEADER,
    open_test_application,
)
from tests.support.http import build_route_test_application, create_route_test_client, open_validation_http_client, send_http_test_request

from astrophoto.api.registry import ROUTE_GROUP_FACTORIES, build_http_routes
from astrophoto.api.routes.asset_queries import (
    AssetFilesQueryModel,
    AssetListQueryModel,
)
from astrophoto.api.routes.assets import build_asset_routes


def test_asset_http_query_parses_wire_values_into_shared_models():
    """Parse HTTP wire query strings into the shared Asset query constraints."""
    parsed_query_model = AssetListQueryModel.model_validate(
        {
            "media_type": "sequence,image",
            "frame_type": "light,dark_flat",
            "calibration_state": "uncalibrated,undeclared",
            "exposure_s": "0.05",
            "gain": "0",
            "temperature_c": "-10",
            "bin": "2",
            "camera_id": "12",
            "filter_id": "3,4",
            "limit": "25",
            "q": "NGC 7000",
        }
    )

    assert (
        parsed_query_model.exposure_duration_seconds,
        parsed_query_model.sensor_gain_value,
        parsed_query_model.sensor_temperature_celsius,
        parsed_query_model.pixel_binning_factor,
    ) == (0.05, 0, -10, 2)
    assert parsed_query_model.media_type_values == ["sequence", "image"]
    assert parsed_query_model.frame_type_values == ["light", "dark_flat"]
    assert parsed_query_model.calibration_state_values == [
        "uncalibrated",
        "undeclared",
    ]
    assert parsed_query_model.camera_profile_identifier == 12
    assert parsed_query_model.filter_profile_identifiers == [3, 4]
    assert parsed_query_model.maximum_item_count == 25
    assert parsed_query_model.search_query_text == "NGC 7000"


@pytest.mark.parametrize(
    "wire_query_mapping",
    [
        {"limit": "1.5"},
        {"media_type": "sequence,sequence"},
        {"filter_id": "2,2"},
        {"calibration_state": "null"},
        {"unknown": "value"},
    ],
)
def test_asset_http_query_rejects_invalid_or_duplicate_wire_values(
    wire_query_mapping,
):
    """Reject fractional limits, duplicates, unknown fields, and null filters."""
    with pytest.raises(ValidationError):
        AssetListQueryModel.model_validate(wire_query_mapping)


def test_invalid_queries_fail_before_resource_lookup():
    """Reject invalid HTTP query strings before querying any resource."""

    async def verify_invalid_queries_fail_early():
        """Send invalid Asset query forms and check their public location."""
        async with open_validation_http_client() as (http_test_client, authorized_request_headers):
            for invalid_request_path in (
                "/assets/1/files?expected_version=2&after=cursor&start_position=4",
                "/assets/1/references?relation=unknown",
                "/assets/1/provenance?after=",
                "/assets/statistics?filter_id=1,1",
                "/assets?limit=01",
            ):
                validation_error_payload = await send_http_test_request(
                    http_test_client,
                    authorized_request_headers,
                    "GET",
                    invalid_request_path,
                    expected_http_status_code=422,
                )
                assert validation_error_payload["details"]["location"] == "query"

    asyncio.run(verify_invalid_queries_fail_early())


def test_asset_routes_are_registered_only_in_complete_capability_groups():
    """Register Asset routes only within complete declared capability groups."""
    route_definitions_by_group = {
        route_group_name: route_group_factory()
        for route_group_name, route_group_factory in ROUTE_GROUP_FACTORIES.items()
        if route_group_name.startswith("asset") or route_group_name == "assets"
    }
    assert set(route_definitions_by_group) == {
        "assets",
        "asset_statistics",
        "asset_preview",
        "asset_edit",
        "asset_frame_exclusion",
        "asset_relations",
        "asset_import",
        "asset_open_folder",
        "asset_delete",
        "asset_frame_delete",
        "asset_repair",
        "asset_export",
    }
    flattened_route_definitions = [
        http_route_definition
        for route_group_definitions in route_definitions_by_group.values()
        for http_route_definition in route_group_definitions
    ]
    registered_route_keys = [
        (
            http_route_definition.http_method_name,
            http_route_definition.route_path_template,
        )
        for http_route_definition in flattened_route_definitions
    ]
    assert len(registered_route_keys) == len(set(registered_route_keys))
    asset_http_route_definitions = [
        http_route_definition
        for route_group_name in (
            "assets",
            "asset_statistics",
            "asset_edit",
            "asset_frame_exclusion",
            "asset_relations",
        )
        for http_route_definition in route_definitions_by_group[route_group_name]
    ]
    assert {
        (
            http_route_definition.http_method_name,
            http_route_definition.route_path_template,
        )
        for http_route_definition in asset_http_route_definitions
    } == {
        (
            http_route_definition.http_method_name,
            http_route_definition.route_path_template,
        )
        for http_route_definition in build_asset_routes()
    }
    assert {
        (
            http_route_definition.http_method_name,
            http_route_definition.route_path_template,
        )
        for http_route_definition in route_definitions_by_group["assets"]
    } == {
        ("GET", "/assets"),
        ("GET", "/assets/{id}"),
        ("GET", "/assets/{id}/files"),
    }
    assert {
        (
            http_route_definition.http_method_name,
            http_route_definition.route_path_template,
        )
        for http_route_definition in route_definitions_by_group["asset_import"]
    } == {
        ("GET", "/media/capabilities"),
        ("PUT", "/asset-uploads/{id}"),
        ("POST", "/asset-uploads/release"),
        ("POST", "/asset-imports/select"),
        ("POST", "/asset-imports/preview"),
        ("GET", "/asset-imports/preview/{id}"),
        ("DELETE", "/asset-imports/preview/{id}"),
        ("POST", "/asset-imports"),
        ("GET", "/asset-imports/{id}"),
        ("POST", "/asset-imports/{id}/retry"),
        ("POST", "/asset-imports/{id}/cancel"),
    }
    assert {
        (
            http_route_definition.http_method_name,
            http_route_definition.route_path_template,
        )
        for http_route_definition in route_definitions_by_group["asset_export"]
    } == {
        ("POST", "/asset-export-destinations"),
        ("POST", "/assets/{id}/exports"),
        ("GET", "/asset-exports/{id}"),
        ("POST", "/asset-exports/{id}/verify"),
        ("POST", "/asset-exports/{id}/cancel"),
    }


@pytest.mark.parametrize("missing_route_group_name", [None, "assets", "tasks", "asset_import"])
def test_copy_and_append_require_all_shared_routes(
    missing_route_group_name,
):
    """Advertise copy and append only when every shared route group is installed."""
    http_route_definitions = build_http_routes(
        build_route_test_application(),
        selected_group_names=[
            route_group_name for route_group_name in ("assets", "tasks", "asset_import") if route_group_name != missing_route_group_name
        ],
    )
    application_status_result = http_route_definitions[0].route_action_callback(None, None)
    for advertised_capability_name in ("asset_append", "asset_library_copy"):
        assert (advertised_capability_name in application_status_result.runtime_capabilities_by_name) == (missing_route_group_name is None)


def test_file_start_position_accepts_zero_but_version_and_page_size_require_positive_values():
    """Allow a zero file offset while rejecting zero versions and page sizes."""
    parsed_files_query = AssetFilesQueryModel.model_validate({"expected_version": "1", "start_position": "0"})
    assert parsed_files_query.start_file_position == 0
    for (
        validated_field_name,
        invalid_field_value,
    ) in (
        ("start_position", "00"),
        ("start_position", "-1"),
        ("limit", "0"),
        ("expected_version", "0"),
    ):
        with pytest.raises(ValidationError):
            AssetFilesQueryModel.model_validate(
                {
                    "expected_version": "1",
                    **{validated_field_name: invalid_field_value},
                }
            )


def test_only_import_manifest_routes_have_four_mebibyte_budget():
    """Enforce exact four-mebibyte budgets only on import manifest routes."""
    manifest_budgets_by_route_path = {
        http_route_definition.route_path_template: (http_route_definition.maximum_body_byte_count)
        for http_route_definition in ROUTE_GROUP_FACTORIES["asset_import"]()
        if http_route_definition.http_method_name == "POST"
    }
    assert manifest_budgets_by_route_path == {
        "/asset-uploads/release": 4 * 1024**2,
        "/asset-imports/preview": 4 * 1024**2,
        "/asset-imports/select": 64 * 1024,
        "/asset-imports": 4 * 1024**2,
        "/asset-imports/{id}/retry": 4 * 1024**2,
        "/asset-imports/{id}/cancel": 64 * 1024,
    }


def test_native_import_selection_is_private_and_defers_pixel_validation(tmp_path, monkeypatch):
    """Combine native files and folders privately before a single deferred confirmation."""
    from astrophoto.api.routes import media as media_http_routes

    source_image_directory = tmp_path / "night"
    source_image_directory.mkdir()
    source_image_path = source_image_directory / "picked.fit"
    source_image_path.write_bytes(b"invalid image")
    additional_image_path = source_image_directory / "extra.fit"
    additional_image_path.write_bytes(b"another image")
    ignored_source_path = tmp_path / "ignored.txt"
    ignored_source_path.write_bytes(b"notes")
    native_dialog_results = iter(
        (
            {"status": "cancelled", "path": None},
            {"status": "selected", "path": (str(source_image_path), str(ignored_source_path))},
            {"status": "selected", "path": str(source_image_directory)},
        )
    )
    monkeypatch.setattr(media_http_routes, "select_host_source_path", lambda *_: next(native_dialog_results))

    async def verify_picker_contract():
        """Ensure the native source path never leaves the server."""
        async with open_test_application(tmp_path / "data") as bound_application_instance:
            authorized_request_headers = {
                **LOCAL_AUTHENTICATION_HEADERS,
                "Sec-Fetch-Site": "same-origin",
                RUNTIME_IDENTIFIER_HEADER: bound_application_instance.application_runtime_context.application_runtime_identifier,
                INSTANCE_IDENTIFIER_HEADER: bound_application_instance.library_storage_manager.library_instance_identifier,
            }
            async with create_route_test_client(
                *build_http_routes(bound_application_instance, selected_group_names=["asset_import"]),
                application_runtime_context=bound_application_instance.application_runtime_context,
            ) as http_test_client:
                native_picker_request = {"kind": "files", "media_type": "sequence", "language": "zh"}
                cancelled_picker_response = await send_http_test_request(
                    http_test_client,
                    authorized_request_headers,
                    "POST",
                    "/asset-imports/select",
                    json=native_picker_request,
                )
                assert cancelled_picker_response["status"] == "cancelled"
                selected_picker_response = await send_http_test_request(
                    http_test_client,
                    authorized_request_headers,
                    "POST",
                    "/asset-imports/select",
                    json=native_picker_request,
                )
                assert selected_picker_response["label"] == source_image_path.name
                assert tmp_path.parent.name not in str(selected_picker_response)
                selected_import_plan = selected_picker_response["plan"]
                assert selected_import_plan["allowed"] and selected_import_plan["ignored_names"] == ["ignored.txt"]
                combined_picker_response = await send_http_test_request(
                    http_test_client,
                    authorized_request_headers,
                    "POST",
                    "/asset-imports/select",
                    json={**native_picker_request, "kind": "folder", "preview_id": selected_import_plan["preview_id"]},
                )
                assert tmp_path.parent.name not in str(combined_picker_response)
                combined_import_plan = combined_picker_response["plan"]
                assert combined_import_plan["allowed"]
                assert combined_import_plan["ignored_names"] == ["ignored.txt", "picked.fit"]
                assert combined_import_plan["ignored_count"] == 2
                assert combined_import_plan["selected_bytes"] == source_image_path.stat().st_size + additional_image_path.stat().st_size
                assert [
                    (selected_source_file["source_index"], selected_source_file["name"])
                    for selected_source_file in combined_import_plan["items"]
                ] == [(0, "picked.fit"), (1, "extra.fit")]
                import_preview_id = combined_import_plan["preview_id"]
                assert import_preview_id != selected_import_plan["preview_id"]
                accepted_import_response = await send_http_test_request(
                    http_test_client,
                    authorized_request_headers,
                    "POST",
                    "/asset-imports",
                    expected_http_status_code=202,
                    json={
                        "preview_id": import_preview_id,
                        "idempotency_key": "native-selection",
                        "selection": {
                            "media_type": "sequence",
                            "name": "Orion",
                            "order": "explicit",
                            "source": {"kind": "plan", "preview_id": import_preview_id, "indices": [0, 1]},
                        },
                    },
                )
                assert accepted_import_response["operation_id"] > 0

    asyncio.run(verify_picker_contract())


def test_large_preview_can_be_revoked_only_on_the_bound_instance(tmp_path):
    """Allow only the bound instance to revoke a large import preview."""

    async def verify_large_preview_revocation_bound():
        """Verify that only the original instance can revoke a preview."""
        host_path_source_payload = {
            "kind": "host_paths",
            "paths": [str(tmp_path / "missing.fit")],
        }
        padded_preview_payload_bytes = (
            json.dumps(
                {
                    "media_type": "image",
                    "source": host_path_source_payload,
                }
            )
            .encode()
            .ljust(4 * 1024**2)
        )
        async with open_test_application(tmp_path / "data") as bound_application_instance:
            authorized_request_headers = {
                **LOCAL_AUTHENTICATION_HEADERS,
                "Sec-Fetch-Site": "same-origin",
                RUNTIME_IDENTIFIER_HEADER: bound_application_instance.application_runtime_context.application_runtime_identifier,
                INSTANCE_IDENTIFIER_HEADER: bound_application_instance.library_storage_manager.library_instance_identifier,
            }
            asset_import_routes = build_http_routes(
                bound_application_instance,
                selected_group_names=["asset_import"],
            )
            async with create_route_test_client(
                *asset_import_routes,
                application_runtime_context=bound_application_instance.application_runtime_context,
                maximum_request_body_bytes=8 * 1024**2,
            ) as http_test_client:
                preview_collection_path = "/asset-imports/preview"
                json_request_headers = {
                    **authorized_request_headers,
                    "Content-Type": "application/json",
                }
                preview_plan_response = await send_http_test_request(
                    http_test_client,
                    json_request_headers,
                    "POST",
                    preview_collection_path,
                    data=BytesIO(padded_preview_payload_bytes),
                )
                oversized_error_response = await send_http_test_request(
                    http_test_client,
                    json_request_headers,
                    "POST",
                    preview_collection_path,
                    expected_http_status_code=422,
                    data=BytesIO(padded_preview_payload_bytes + b" "),
                )
                assert oversized_error_response["details"]["validation_type"] == "body_too_large"
                preview_item_path = preview_collection_path + "/" + preview_plan_response["preview_id"]
                await send_http_test_request(
                    http_test_client,
                    {
                        **authorized_request_headers,
                        INSTANCE_IDENTIFIER_HEADER: "other",
                    },
                    "DELETE",
                    preview_item_path,
                    expected_http_status_code=409,
                )
                await send_http_test_request(
                    http_test_client,
                    authorized_request_headers,
                    "DELETE",
                    preview_item_path,
                    expected_http_status_code=422,
                    json={},
                )
                await send_http_test_request(
                    http_test_client,
                    authorized_request_headers,
                    "GET",
                    preview_item_path,
                )
                await send_http_test_request(
                    http_test_client,
                    authorized_request_headers,
                    "DELETE",
                    preview_item_path,
                    expected_http_status_code=204,
                )
                await send_http_test_request(
                    http_test_client,
                    authorized_request_headers,
                    "GET",
                    preview_item_path,
                    expected_http_status_code=404,
                )
                await send_http_test_request(
                    http_test_client,
                    authorized_request_headers,
                    "DELETE",
                    preview_item_path,
                    expected_http_status_code=204,
                )

    asyncio.run(verify_large_preview_revocation_bound())


def test_real_upload_preserves_name_and_rechecks_selection(tmp_path):
    """Preserve upload names and recheck extension warnings when editing a plan."""
    import io
    from uuid import uuid4

    import numpy
    from astropy.io import fits

    async def verify_upload_preview_name_recheck():
        """Upload two files, recheck a preview selection, and release both uploads."""
        fits_memory_stream = io.BytesIO()
        fits.PrimaryHDU(numpy.arange(12, dtype=numpy.uint16).reshape(3, 4)).writeto(fits_memory_stream)
        async with open_test_application(tmp_path / "data") as bound_application_instance:
            authorized_request_headers = {
                **LOCAL_AUTHENTICATION_HEADERS,
                "Sec-Fetch-Site": "same-origin",
                RUNTIME_IDENTIFIER_HEADER: bound_application_instance.application_runtime_context.application_runtime_identifier,
                INSTANCE_IDENTIFIER_HEADER: bound_application_instance.library_storage_manager.library_instance_identifier,
            }
            async with create_route_test_client(
                *build_http_routes(bound_application_instance),
                application_runtime_context=bound_application_instance.application_runtime_context,
            ) as http_test_client:
                uploaded_source_items = []
                for source_filename_text in ["correct.fit", "wrong.png"]:
                    browser_upload_identifier = str(uuid4())
                    upload_http_response = await http_test_client.put(
                        "/astrophoto/v1/asset-uploads/" + browser_upload_identifier,
                        headers={
                            **authorized_request_headers,
                            "Content-Type": "application/octet-stream",
                        },
                        data=fits_memory_stream.getvalue(),
                    )
                    assert upload_http_response.status == 201, await upload_http_response.text()
                    await upload_http_response.read()
                    uploaded_source_items.append(
                        {
                            "upload_id": browser_upload_identifier,
                            "name": source_filename_text,
                        }
                    )
                preview_collection_path = "/asset-imports/preview"
                preview_plan_response = await send_http_test_request(
                    http_test_client,
                    authorized_request_headers,
                    "POST",
                    preview_collection_path,
                    json={
                        "media_type": "sequence",
                        "source": {
                            "kind": "uploads",
                            "items": uploaded_source_items,
                        },
                    },
                )
                assert "extension_content_mismatch" not in preview_plan_response["items"][0]["warnings"]
                assert "extension_content_mismatch" in preview_plan_response["items"][1]["warnings"]
                assert preview_plan_response["items"][0]["asset_name"] == "未命名序列"
                adjusted_plan_response = await send_http_test_request(
                    http_test_client,
                    authorized_request_headers,
                    "POST",
                    preview_collection_path,
                    json={
                        "media_type": "sequence",
                        "source": {
                            "kind": "plan",
                            "preview_id": preview_plan_response["preview_id"],
                            "indices": [0],
                        },
                    },
                )
                assert adjusted_plan_response["allowed"]
                assert "extension_content_mismatch" not in adjusted_plan_response["warnings"]
                await send_http_test_request(
                    http_test_client,
                    authorized_request_headers,
                    "DELETE",
                    preview_collection_path + "/" + adjusted_plan_response["preview_id"],
                    expected_http_status_code=204,
                )
                upload_release_payload = {
                    "upload_ids": [uploaded_source_item["upload_id"] for uploaded_source_item in uploaded_source_items]
                }
                for _ in range(2):
                    await send_http_test_request(
                        http_test_client,
                        authorized_request_headers,
                        "POST",
                        "/asset-uploads/release",
                        expected_http_status_code=204,
                        json=upload_release_payload,
                    )
                assert not list(tmp_path.rglob("*.upload"))

    asyncio.run(verify_upload_preview_name_recheck())


def test_http_retry_lookup_keeps_original_operation_and_rejects_foreign_paths(tmp_path, monkeypatch):
    """Keep one operation ID through retry and reject foreign preview paths."""
    import numpy
    from astropy.io import fits

    from astrophoto.storage.media import publication

    async def verify_retry_and_lookup_contract():
        """Retry one failed import unit and verify lookup retains the operation."""
        source_fits_path = tmp_path / "light.fit"
        fits.PrimaryHDU(numpy.arange(6, dtype=numpy.uint16).reshape(2, 3)).writeto(source_fits_path)
        application_data_root = tmp_path / "data"
        async with open_test_application(application_data_root) as bound_application_instance:
            authorized_request_headers = {
                **LOCAL_AUTHENTICATION_HEADERS,
                "Sec-Fetch-Site": "same-origin",
                RUNTIME_IDENTIFIER_HEADER: bound_application_instance.application_runtime_context.application_runtime_identifier,
                INSTANCE_IDENTIFIER_HEADER: bound_application_instance.library_storage_manager.library_instance_identifier,
            }
            async with create_route_test_client(
                *build_http_routes(bound_application_instance),
                application_runtime_context=bound_application_instance.application_runtime_context,
            ) as http_test_client:

                async def wait_for_operation_status(media_operation_identifier, terminal_status_name):
                    """Poll one operation receipt until it reaches the terminal status.

                    Args:
                        media_operation_identifier: Durable media operation identifier to poll.
                        terminal_status_name: Expected terminal status name.

                    Returns:
                        Final operation receipt read from the HTTP route.
                    """
                    async with asyncio.timeout(10):
                        while True:
                            operation_receipt_payload = await send_http_test_request(
                                http_test_client,
                                authorized_request_headers,
                                "GET",
                                f"/asset-imports/{media_operation_identifier}",
                            )
                            if operation_receipt_payload["status"] not in (
                                "queued",
                                "running",
                            ):
                                assert operation_receipt_payload["status"] == terminal_status_name
                                return operation_receipt_payload
                            await asyncio.sleep(0.02)

                preview_collection_path = "/asset-imports/preview"
                await send_http_test_request(
                    http_test_client,
                    authorized_request_headers,
                    "POST",
                    preview_collection_path,
                    422,
                    json={
                        "media_type": "image",
                        "source": {
                            "kind": "host_directory",
                            "directory": str(application_data_root),
                        },
                    },
                )
                preview_plan_response = await send_http_test_request(
                    http_test_client,
                    authorized_request_headers,
                    "POST",
                    preview_collection_path,
                    json={
                        "media_type": "image",
                        "source": {
                            "kind": "host_paths",
                            "paths": [str(source_fits_path)],
                        },
                    },
                )

                def raise_publication_failure(
                    *publication_call_arguments,
                    **publication_keyword_arguments,
                ):
                    """Raise one simulated publication failure for the first import.

                    Args:
                        *publication_call_arguments: Positional arguments from publication.
                        **publication_keyword_arguments: Keyword arguments from publication.
                    """
                    raise OSError("interrupted")

                with monkeypatch.context() as local_monkeypatch_context:
                    local_monkeypatch_context.setattr(
                        publication,
                        "publish_asset_stage",
                        raise_publication_failure,
                    )
                    first_import_response = await send_http_test_request(
                        http_test_client,
                        authorized_request_headers,
                        "POST",
                        "/asset-imports",
                        202,
                        json={
                            "preview_id": preview_plan_response["preview_id"],
                            "idempotency_key": "first",
                        },
                    )
                    import_operation_identifier = first_import_response["operation_id"]
                    assert (await wait_for_operation_status(import_operation_identifier, "failed"))["retryable_units"] == [0]
                retry_import_response = await send_http_test_request(
                    http_test_client,
                    authorized_request_headers,
                    "POST",
                    f"/asset-imports/{import_operation_identifier}/retry",
                    202,
                    json={
                        "unit_indices": [0],
                        "idempotency_key": "retry",
                    },
                )
                assert retry_import_response["operation_id"] == import_operation_identifier
                final_receipt_response = await wait_for_operation_status(import_operation_identifier, "completed")
                assert final_receipt_response["created_count"] == 1
                lookup_operation_response = await send_http_test_request(
                    http_test_client,
                    authorized_request_headers,
                    "POST",
                    "/storage/operations/lookup",
                    json={
                        "original_operation_id": import_operation_identifier,
                        "kind": "import",
                        "idempotency_key": "retry",
                    },
                )
                assert (
                    lookup_operation_response["operation_id"] == import_operation_identifier
                    and lookup_operation_response["retryable_units"] == []
                )
                assert "request_metadata" not in lookup_operation_response["result"]

    asyncio.run(verify_retry_and_lookup_contract())
