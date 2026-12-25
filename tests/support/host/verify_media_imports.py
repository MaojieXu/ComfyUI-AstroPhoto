"""Opt-in real ComfyUI verification for image import formats and storage."""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import struct
import time
from pathlib import Path
from uuid import uuid4

import httpx
import imagecodecs
import numpy
import tifffile
from astropy.io import fits
from tests.support.host.environment import END_TO_END_ARTIFACT_ROOT, REPOSITORY_ROOT_PATH, prepare_isolated_host_fixture
from tests.support.host.verify_isolation import (
    HTTP_API_PREFIX,
    LOCAL_AUTHENTICATION_HEADERS,
    build_http_endpoint_url,
    build_target_headers,
    open_isolated_host,
    read_database_identity,
    resolve_port_owner_process,
)
from tests.support.image_samples import write_camera_raw_dng, write_palette_alpha_tiff, write_partial_apng, write_sixteen_bit_png


def create_sample_files(declared_samples_work_path: Path, samples_run_id: str) -> list[dict[str, object]]:
    """Create deterministic sample media files for isolated import verification.

    Args:
        declared_samples_work_path: Directory receiving generated sample media files.
        samples_run_id: Unique run identifier embedded in generated asset names.

    Returns:
        Metadata records for generated samples in manifest order.
    """
    declared_samples_work_path.mkdir(parents=True, exist_ok=True)
    sample_metadata_records: list[dict[str, object]] = []

    def add_sample_record(
        declared_slug_record: str,
        artifact_file_name: str,
        declared_pixel_array: numpy.ndarray,
        declared_source_format: str,
        declared_channels_record: int,
        declared_bit_depth: int,
        declared_sample_type: str,
        source_bit_depth: int,
        *,
        declared_forbidden_record: tuple[str, ...] = (),
        declared_warnings_record: tuple[str, ...] = (),
    ) -> None:
        """Record one generated sample and its expected decoded metadata.

        Args:
            declared_slug_record: Stable scenario key stored in the sample manifest.
            artifact_file_name: Filename written beneath the sample work directory.
            declared_pixel_array: Expected decoded pixel array for the generated file.
            declared_source_format: Expected source format code reported by import preview.
            declared_channels_record: Expected channel count reported by conversion metadata.
            declared_bit_depth: Expected output bit depth reported by conversion metadata.
            declared_sample_type: Expected output sample type reported by conversion metadata.
            source_bit_depth: Expected original source bit depth reported by import preview.
            declared_forbidden_record: Header keywords forbidden in the converted FITS output.
            declared_warnings_record: Expected import warning codes for the generated sample.
        """
        artifact_file_path = declared_samples_work_path / artifact_file_name
        sample_metadata_records.append(
            {
                "slug": declared_slug_record,
                "asset_name": f"ImportQA-{samples_run_id}-{declared_slug_record}",
                "path": artifact_file_path,
                "sha256": hashlib.sha256(artifact_file_path.read_bytes()).hexdigest(),
                "pixels": declared_pixel_array,
                "source_format": declared_source_format,
                "channels": declared_channels_record,
                "bit_depth": declared_bit_depth,
                "sample_type": declared_sample_type,
                "source_bit_depth": source_bit_depth,
                "forbidden": declared_forbidden_record,
                "warnings": declared_warnings_record,
            }
        )

    artifact_file_path = declared_samples_work_path / "fits-scaled.fit"
    samples_raw_array = numpy.array([-32768, -2, -1, 0, 1, 42, 32767], dtype=numpy.int16).reshape(1, 7)
    samples_hdu_record = fits.PrimaryHDU(samples_raw_array)
    samples_hdu_record.header["BSCALE"] = 0.5
    samples_hdu_record.header["BZERO"] = 100.0
    samples_hdu_record.header["BLANK"] = 0
    samples_hdu_record.writeto(artifact_file_path)
    add_sample_record("fits-scaled", artifact_file_path.name, samples_raw_array, "fits", 1, 16, "int16", 16, declared_forbidden_record=("BSCALE", "BZERO", "BLANK"))

    artifact_file_path = declared_samples_work_path / "fits-unsigned.fit"
    samples_raw_array = numpy.array([[0, 1, 32768, 65535]], dtype=numpy.uint16)
    samples_hdu_record = fits.PrimaryHDU(samples_raw_array)
    samples_hdu_record.header["BLANK"] = 0
    samples_hdu_record.writeto(artifact_file_path)
    add_sample_record("fits-unsigned", artifact_file_path.name, samples_raw_array, "fits", 1, 16, "uint16", 16, declared_forbidden_record=("BLANK",))

    artifact_file_path = declared_samples_work_path / "tiff-float16.tif"
    recorded_measurement_values = numpy.array(
        [0.0, -0.0, numpy.finfo(numpy.float16).smallest_subnormal, 1.5, 65504.0, numpy.inf, -numpy.inf, numpy.nan],
        dtype=numpy.float16,
    ).reshape(2, 4)
    tifffile.imwrite(artifact_file_path, recorded_measurement_values, photometric="minisblack")
    add_sample_record("tiff-float16", artifact_file_path.name, recorded_measurement_values.astype(numpy.float32), "tiff", 1, 32, "float32", 16)

    artifact_file_path = declared_samples_work_path / "tiff-palette-rgb.tif"
    samples_indices_array = numpy.array([[0, 1], [2, 3]], dtype=numpy.uint8)
    samples_colormap_array = numpy.zeros((3, 256), dtype=numpy.uint16)
    for item_position_index, recorded_measurement_value in enumerate((0x1234, 0x1235, 0x1236, 0x1237)):
        samples_colormap_array[:, item_position_index] = [recorded_measurement_value, recorded_measurement_value + 0x100, recorded_measurement_value + 0x200]
    tifffile.imwrite(artifact_file_path, samples_indices_array, photometric="palette", colormap=samples_colormap_array)
    add_sample_record("tiff-palette-rgb", artifact_file_path.name, samples_colormap_array[:, samples_indices_array], "tiff", 3, 16, "uint16", 8)

    artifact_file_path = declared_samples_work_path / "tiff-palette-rgba.tif"
    samples_indices_array, samples_alpha_array = write_palette_alpha_tiff(artifact_file_path, samples_colormap_array)
    samples_rgba_planes = numpy.concatenate((samples_colormap_array[:, samples_indices_array], samples_alpha_array.astype(numpy.uint16)[None, ...]))
    add_sample_record("tiff-palette-rgba", artifact_file_path.name, samples_rgba_planes, "tiff", 4, 16, "uint16", 8)

    samples_rgb_array = numpy.array([[[0x1234, 0x2345, 0x3456], [0x1235, 0x2346, 0x3457]]], dtype=numpy.uint16)
    artifact_file_path = declared_samples_work_path / "png16-rgb.png"
    write_sixteen_bit_png(artifact_file_path, 2, samples_rgb_array)
    add_sample_record("png16-rgb", artifact_file_path.name, numpy.moveaxis(samples_rgb_array, -1, 0), "png", 3, 16, "uint16", 16)

    samples_la_array = numpy.array([[[0x1234, 0x8000], [0x1235, 0x8001]]], dtype=numpy.uint16)
    artifact_file_path = declared_samples_work_path / "png16-la.png"
    write_sixteen_bit_png(artifact_file_path, 4, samples_la_array)
    add_sample_record("png16-la", artifact_file_path.name, numpy.moveaxis(samples_la_array, -1, 0), "png", 2, 16, "uint16", 16)

    samples_rgba_array = numpy.array([[[0x1234, 0x2345, 0x3456, 0x1000], [0x1235, 0x2346, 0x3457, 0x2000]]], dtype=numpy.uint16)
    artifact_file_path = declared_samples_work_path / "png16-rgba.png"
    write_sixteen_bit_png(artifact_file_path, 6, samples_rgba_array)
    add_sample_record("png16-rgba", artifact_file_path.name, numpy.moveaxis(samples_rgba_array, -1, 0), "png", 4, 16, "uint16", 16)

    artifact_file_path = declared_samples_work_path / "png16-rgb-trns.png"
    write_sixteen_bit_png(artifact_file_path, 2, samples_rgb_array, struct.pack(">HHH", 0x1234, 0x2345, 0x3456))
    samples_alpha_array = numpy.array([[[0, 65535]]], dtype=numpy.uint16)
    add_sample_record("png16-rgb-trns", artifact_file_path.name, numpy.concatenate((numpy.moveaxis(samples_rgb_array, -1, 0), samples_alpha_array), axis=0), "png", 4, 16, "uint16", 16)

    samples_frames_array = numpy.array(
        [
            [[[0x1234, 0x2345, 0x3456], [0x1235, 0x2346, 0x3457]]],
            [[[0x1236, 0x2347, 0x3458], [0x1237, 0x2348, 0x3459]]],
        ],
        dtype=numpy.uint16,
    )
    artifact_file_path = declared_samples_work_path / "png16-apng.png"
    artifact_file_path.write_bytes(imagecodecs.apng_encode(samples_frames_array, delay=100))
    add_sample_record("png16-apng", artifact_file_path.name, numpy.moveaxis(samples_frames_array[0], -1, 0), "png", 3, 16, "uint16", 16, declared_warnings_record=("first_frame_only",))

    artifact_file_path = declared_samples_work_path / "png16-partial.png"
    write_partial_apng(artifact_file_path)
    samples_partial_array = numpy.array([[[0, 0, 0, 0], [1, 257, 65535, 65535]]], dtype=numpy.uint16)
    add_sample_record("png16-partial", artifact_file_path.name, numpy.moveaxis(samples_partial_array, -1, 0), "png", 4, 16, "uint16", 16, declared_warnings_record=("first_frame_only",))

    artifact_file_path = declared_samples_work_path / "synthetic.dng"
    add_sample_record("dng", artifact_file_path.name, write_camera_raw_dng(artifact_file_path), "dng", 1, 16, "uint16", 16)
    return sample_metadata_records


async def parse_http_json_response(http_client_session: httpx.AsyncClient, declared_json_method: str, declared_json_url: str, expected_outcome_measurement_measurements: set[int], **declared_json_kwargs) -> dict:
    """Send one HTTP request and decode a JSON response.

    Args:
        http_client_session: Async HTTP client sending the request.
        declared_json_method: HTTP method required by the verification step.
        declared_json_url: Absolute URL requested from the isolated host.
        expected_outcome_measurement_measurements: Accepted HTTP status codes.
        declared_json_kwargs: Request options forwarded to the HTTP client.

    Returns:
        Decoded JSON body, or an empty mapping for an empty response.
    """
    http_response_payload = await http_client_session.request(declared_json_method, declared_json_url, **declared_json_kwargs)
    if http_response_payload.status_code not in expected_outcome_measurement_measurements:
        raise AssertionError(f"{declared_json_method} {declared_json_url}: {http_response_payload.status_code} {http_response_payload.text[:1000]}")
    return http_response_payload.json() if http_response_payload.content else {}


async def wait_for_import_completion(http_client_session: httpx.AsyncClient, base_reference_record: str, wait_import_operation_id: int) -> dict:
    """Poll one import operation until it reaches a terminal status.

    Args:
        http_client_session: Async HTTP client polling the import receipt.
        base_reference_record: Base HTTP API URL for the isolated host.
        wait_import_operation_id: Durable import operation identifier to poll.

    Returns:
        Terminal import receipt payload.
    """
    wait_import_deadline = time.monotonic() + 120
    while True:
        wait_import_receipt = await parse_http_json_response(http_client_session, "GET", f"{base_reference_record}/asset-imports/{wait_import_operation_id}?limit=10", {200})
        if wait_import_receipt["status"] not in ("queued", "running"):
            return wait_import_receipt
        if time.monotonic() > wait_import_deadline:
            raise TimeoutError(f"import operation {wait_import_operation_id} did not finish")
        await asyncio.sleep(0.05)


async def wait_for_operation_completion(http_client_session: httpx.AsyncClient, base_reference_record: str, wait_operation_id: int) -> dict:
    """Poll one storage operation until it reaches a terminal status.

    Args:
        http_client_session: Async HTTP client polling the operation detail.
        base_reference_record: Base HTTP API URL for the isolated host.
        wait_operation_id: Durable storage operation identifier to poll.

    Returns:
        Terminal storage operation detail payload.
    """
    wait_operation_deadline = time.monotonic() + 120
    while True:
        wait_operation_detail = await parse_http_json_response(http_client_session, "GET", f"{base_reference_record}/storage/operations/{wait_operation_id}", {200})
        if wait_operation_detail["status"] not in ("queued", "running"):
            return wait_operation_detail
        if time.monotonic() > wait_operation_deadline:
            raise TimeoutError(f"storage operation {wait_operation_id} did not finish")
        await asyncio.sleep(0.05)


async def verify_media_capabilities(http_client_session: httpx.AsyncClient, base_reference_record: str, declared_capabilities_headers: dict[str, str]) -> list[str]:
    """Verify supported and unsupported media conversion capabilities.

    Args:
        http_client_session: Async HTTP client querying capability endpoints.
        base_reference_record: Base HTTP API URL for the isolated host.
        declared_capabilities_headers: Authorized request headers for capability queries.

    Returns:
        Expanded RAW format codes accepted as conditional imports.
    """
    serialized_payload_data = await parse_http_json_response(http_client_session, "GET", f"{base_reference_record}/media/capabilities", {200}, headers=declared_capabilities_headers)
    recorded_item_values_mapping = {(recorded_entry_measurement["source_format"], recorded_entry_measurement["media_type"]): recorded_entry_measurement for recorded_entry_measurement in serialized_payload_data["items"]}
    for descriptive_name_text in ("heic", "heif", "avif"):
        assert recorded_item_values_mapping[(descriptive_name_text, "image")]["import"] == "unsupported", recorded_item_values_mapping[(descriptive_name_text, "image")]
    capabilities_expanded_record = ("3fr", "ari", "erf", "kdc", "mrw", "x3f", "raw")
    for descriptive_name_text in capabilities_expanded_record:
        assert recorded_item_values_mapping[(descriptive_name_text, "image")]["import"] == "conditional", recorded_item_values_mapping[(descriptive_name_text, "image")]
    return list(capabilities_expanded_record)


async def delete_asset_records(http_client_session: httpx.AsyncClient, base_reference_record: str, declared_asset_headers: dict[str, str], serialized_payload_data: dict, registry_entry_record: dict) -> None:
    """Delete one created asset and verify its managed directory removal.

    Args:
        http_client_session: Async HTTP client performing deletion.
        base_reference_record: Base HTTP API URL for the isolated host.
        declared_asset_headers: Authorized headers for deletion and impact requests.
        serialized_payload_data: Host activation metadata containing the storage root.
        registry_entry_record: Imported asset metadata to delete.
    """
    asset_id_record = int(registry_entry_record["asset_id"])
    asset_impact_record = await parse_http_json_response(http_client_session, "GET", f"{base_reference_record}/assets/{asset_id_record}/deletion-impact", {200}, headers=declared_asset_headers)
    assert asset_impact_record["allowed"], asset_impact_record
    asset_receipt_record = await parse_http_json_response(
        http_client_session,
        "DELETE",
        f"{base_reference_record}/assets/{asset_id_record}",
        {200},
        headers=declared_asset_headers,
        json={
            "expected_version": asset_impact_record["row_version"],
            "confirmation": asset_impact_record["confirmation"],
            "idempotency_key": f"qa-delete-{registry_entry_record['asset_name']}",
        },
    )
    asset_detail_record = await wait_for_operation_completion(http_client_session, base_reference_record, int(asset_receipt_record["operation_id"]))
    assert asset_detail_record["status"] == "completed" and asset_detail_record["cleanup_pending"] is False, asset_detail_record
    assert (asset_detail_record.get("result") or {}).get("deleted") is True, asset_detail_record
    managed_directory_path = Path(serialized_payload_data["root"]) / "storage" / "images" / registry_entry_record["asset_name"]
    if managed_directory_path.exists():
        raise AssertionError(f"asset directory remains after delete: {managed_directory_path}")


async def verify_isolated_imports(benchmark_run_path: Path, serialized_payload_data: dict, benchmark_report_payload: dict) -> None:
    """Verify isolated import conversion, negative cases, and cleanup.

    Args:
        benchmark_run_path: Isolated artifact directory hosting import samples.
        serialized_payload_data: Activation metadata for the isolated host.
        benchmark_report_payload: Shared report mapping receiving verification evidence.
    """
    base_reference_record, isolated_headers_record = build_http_endpoint_url(serialized_payload_data), {**build_target_headers(serialized_payload_data), "Sec-Fetch-Site": "same-origin"}
    isolated_created_assets: list[dict] = []
    raised_error_value: BaseException | None = None
    async with httpx.AsyncClient(trust_env=False, timeout=60, headers=isolated_headers_record) as http_client_session:
        try:
            operation_status_value = await parse_http_json_response(http_client_session, "GET", f"{base_reference_record}/status", {200}, headers=isolated_headers_record)
            assert operation_status_value["status"] == "ready" and operation_status_value["mcp"]["status"] == "running"
            assert operation_status_value["runtime_id"] == serialized_payload_data["runtime"] and operation_status_value["storage"]["instance_id"] == serialized_payload_data["instance"]
            assert operation_status_value["capabilities"]["asset_import"]["available"] and operation_status_value["capabilities"]["tasks"]["available"]
            benchmark_report_payload["formats"] = await verify_media_capabilities(http_client_session, base_reference_record, isolated_headers_record)
            operation_result_records = []
            isolated_samples_record = create_sample_files(benchmark_run_path / "sources", benchmark_run_path.name)
            for isolated_sample_record in isolated_samples_record:
                artifact_file_path = isolated_sample_record["path"]
                isolated_asset_name = str(isolated_sample_record["asset_name"])
                isolated_preview_record = await parse_http_json_response(
                    http_client_session,
                    "POST",
                    f"{base_reference_record}/asset-imports/preview",
                    {200},
                    headers=isolated_headers_record,
                    json={"media_type": "image", "name": isolated_asset_name, "source": {"kind": "host_paths", "paths": [str(artifact_file_path)]}},
                )
                recorded_entry_measurement = isolated_preview_record["items"][0] if isolated_preview_record.get("items") else {}
                assert isolated_preview_record["state"] == "ready" and isolated_preview_record["allowed"] is True, isolated_preview_record
                assert recorded_entry_measurement["source_format"] == isolated_sample_record["source_format"], recorded_entry_measurement
                assert recorded_entry_measurement["source_bit_depth"] == isolated_sample_record["source_bit_depth"], recorded_entry_measurement
                assert tuple(recorded_entry_measurement["warnings"]) == isolated_sample_record["warnings"], recorded_entry_measurement
                assert recorded_entry_measurement["action"] == "to_fits", recorded_entry_measurement
                isolated_accepted_record = await parse_http_json_response(
                    http_client_session,
                    "POST",
                    f"{base_reference_record}/asset-imports",
                    {202},
                    headers=isolated_headers_record,
                    json={"preview_id": isolated_preview_record["preview_id"], "idempotency_key": f"qa-{benchmark_run_path.name}-{isolated_sample_record['slug']}"},
                )
                isolated_receipt_record = await wait_for_import_completion(http_client_session, base_reference_record, int(isolated_accepted_record["operation_id"]))
                assert isolated_receipt_record["status"] == "completed", isolated_receipt_record
                assert isolated_receipt_record["created_count"] == 1 and isolated_receipt_record["failed_count"] == 0, isolated_receipt_record
                isolated_asset_id = int(isolated_receipt_record["created"][0]["asset_id"])
                isolated_created_assets.append({"asset_id": isolated_asset_id, "asset_name": isolated_asset_name})
                isolated_detail_record = await parse_http_json_response(http_client_session, "GET", f"{base_reference_record}/assets/{isolated_asset_id}", {200}, headers=isolated_headers_record)
                assert isolated_detail_record["name"] == isolated_asset_name and isolated_detail_record["media_type"] == "image", isolated_detail_record
                managed_file_records = await parse_http_json_response(
                    http_client_session,
                    "GET",
                    f"{base_reference_record}/assets/{isolated_asset_id}/files?expected_version={isolated_detail_record['row_version']}",
                    {200},
                    headers=isolated_headers_record,
                )
                assert managed_file_records["total"] == 1 and len(managed_file_records["items"]) == 1, managed_file_records
                isolated_stored_record = managed_file_records["items"][0]
                run_metadata_mapping = isolated_stored_record["media_properties"]
                isolated_conversion_record = isolated_stored_record["conversion"]
                assert isolated_stored_record["file_format"] == "fits", isolated_stored_record
                assert isolated_conversion_record["source_format"] == isolated_sample_record["source_format"], isolated_conversion_record
                assert isolated_conversion_record["conversion_method"] == "to_fits", isolated_conversion_record
                assert run_metadata_mapping["channels"] == isolated_sample_record["channels"], run_metadata_mapping
                assert run_metadata_mapping["bit_depth"] == isolated_sample_record["bit_depth"], run_metadata_mapping
                assert run_metadata_mapping["sample_type"] == isolated_sample_record["sample_type"], run_metadata_mapping
                artifact_output_path = Path(serialized_payload_data["root"]) / "storage" / "images" / isolated_asset_name / isolated_stored_record["stored_filename"]
                assert artifact_output_path.is_file(), artifact_output_path
                assert artifact_output_path.stat().st_size == recorded_entry_measurement["estimated_output_bytes"] == isolated_stored_record["size_bytes"]
                assert hashlib.sha256(artifact_file_path.read_bytes()).hexdigest() == isolated_sample_record["sha256"]
                with fits.open(artifact_output_path, memmap=False) as isolated_hdus_record:
                    assert len(isolated_hdus_record) == 1 and "COMMENT" not in isolated_hdus_record[0].header
                    assert not set(isolated_sample_record["forbidden"]) & set(isolated_hdus_record[0].header)
                    numpy.testing.assert_array_equal(isolated_hdus_record[0].data, isolated_sample_record["pixels"])
                operation_result_records.append(
                    {
                        "slug": isolated_sample_record["slug"],
                        "bytes": artifact_output_path.stat().st_size,
                        "channels": run_metadata_mapping["channels"],
                        "bit_depth": run_metadata_mapping["bit_depth"],
                        "sample_type": run_metadata_mapping["sample_type"],
                    }
                )

            isolated_fake_raw_path = benchmark_run_path / "sources" / "fake.x3f"
            isolated_fake_raw_path.write_bytes(b"not a decodable raw")
            isolated_raw_plan = await parse_http_json_response(
                http_client_session,
                "POST",
                f"{base_reference_record}/asset-imports/preview",
                {200},
                headers=isolated_headers_record,
                json={"media_type": "image", "source": {"kind": "host_paths", "paths": [str(isolated_fake_raw_path)]}},
            )
            assert isolated_raw_plan["allowed"] is False and "raw_not_supported" in isolated_raw_plan["items"][0]["blockers"], isolated_raw_plan
            await parse_http_json_response(http_client_session, "DELETE", f"{base_reference_record}/asset-imports/preview/{isolated_raw_plan['preview_id']}", {204}, headers=isolated_headers_record)
            isolated_fake_heic_path = benchmark_run_path / "sources" / "fake.heic"
            isolated_fake_heic_path.write_bytes(b"not a supported heic")
            isolated_heic_plan = await parse_http_json_response(
                http_client_session,
                "POST",
                f"{base_reference_record}/asset-imports/preview",
                {200},
                headers=isolated_headers_record,
                json={"media_type": "image", "source": {"kind": "host_paths", "paths": [str(isolated_fake_heic_path)]}},
            )
            assert isolated_heic_plan["allowed"] is False and "heif_decoder_not_installed" in isolated_heic_plan["items"][0]["blockers"], isolated_heic_plan
            await parse_http_json_response(http_client_session, "DELETE", f"{base_reference_record}/asset-imports/preview/{isolated_heic_plan['preview_id']}", {204}, headers=isolated_headers_record)
            benchmark_report_payload.update(
                validated=operation_result_records,
                negative={"x3f": "raw_not_supported", "heic": "heif_decoder_not_installed"},
            )
        except BaseException as handled_exception_value:
            raised_error_value = handled_exception_value
        finally:
            isolated_cleanup_errors = []
            for registry_entry_record in reversed(isolated_created_assets):
                try:
                    await delete_asset_records(http_client_session, base_reference_record, isolated_headers_record, serialized_payload_data, registry_entry_record)
                except Exception as handled_exception_value:
                    isolated_cleanup_errors.append(f"{registry_entry_record['asset_name']}: {handled_exception_value}")
            if isolated_cleanup_errors:
                raise RuntimeError("cleanup failed: " + "; ".join(isolated_cleanup_errors)) from raised_error_value
        if raised_error_value is not None:
            raise raised_error_value
        for isolated_sample_record in isolated_samples_record:
            assert hashlib.sha256(isolated_sample_record["path"].read_bytes()).hexdigest() == isolated_sample_record["sha256"], isolated_sample_record["slug"]
        benchmark_report_payload["cleanup"] = "all test assets deleted, sources unchanged"


async def verify_production_imports(http_client_session: httpx.AsyncClient, benchmark_report_payload: dict) -> None:
    """Verify production import capabilities remain read-only.

    Args:
        http_client_session: Async HTTP client querying the production host.
        benchmark_report_payload: Shared report mapping receiving production evidence.
    """
    production_ports_record = (8188, 8765)
    production_pid_record = resolve_port_owner_process(production_ports_record)
    production_identity_record = read_database_identity(REPOSITORY_ROOT_PATH / ".artifact/dev-home/.astrophoto", is_declared_database_formal=True)
    base_reference_record = f"http://127.0.0.1:8188{HTTP_API_PREFIX}"
    operation_status_value = (await http_client_session.get(base_reference_record + "/status", headers=LOCAL_AUTHENTICATION_HEADERS)).raise_for_status().json()
    assert operation_status_value["status"] == "ready" and operation_status_value["mcp"]["status"] == "running"
    assert operation_status_value["storage"] == {"status": "ready", "instance_id": production_identity_record}
    production_headers_record = {
        **LOCAL_AUTHENTICATION_HEADERS,
        "Sec-Fetch-Site": "same-origin",
        "X-AstroPhoto-Runtime-ID": operation_status_value["runtime_id"],
        "X-AstroPhoto-Instance-ID": production_identity_record,
    }
    production_details_record = (await http_client_session.get(base_reference_record + "/mcp", headers=production_headers_record)).raise_for_status().json()
    assert production_details_record["url"] == "http://127.0.0.1:8765/mcp"
    assert operation_status_value["capabilities"]["asset_import"]["available"] and operation_status_value["capabilities"]["tasks"]["available"]
    benchmark_report_payload.update(
        pid=production_pid_record,
        runtime=operation_status_value["runtime_id"],
        instance=production_identity_record,
        formats=await verify_media_capabilities(http_client_session, base_reference_record, production_headers_record),
        writes="disabled in production mode",
    )
    assert resolve_port_owner_process(production_ports_record) == production_pid_record


async def verify_media_import_modes(benchmark_run_path: Path, benchmark_mode_name: str, benchmark_report_payload: dict) -> None:
    """Dispatch isolated or production media import verification.

    Args:
        benchmark_run_path: Isolated artifact directory hosting the scenario.
        benchmark_mode_name: Scenario selecting isolated or production verification.
        benchmark_report_payload: Shared report mapping receiving verification evidence.
    """
    if benchmark_mode_name == "production":
        async with httpx.AsyncClient(trust_env=False, timeout=30) as http_client_session:
            await verify_production_imports(http_client_session, benchmark_report_payload)
        return
    prepared_host_fixture = prepare_isolated_host_fixture(benchmark_run_path, "media-imports")
    with open_isolated_host(benchmark_run_path, "media-imports", prepared_host_fixture, benchmark_report_payload) as serialized_payload_data:
        await verify_isolated_imports(benchmark_run_path, serialized_payload_data, benchmark_report_payload)


if __name__ == "__main__":
    command_argument_parser = argparse.ArgumentParser()
    command_argument_parser.add_argument("mode", choices=("isolated", "production"))
    benchmark_mode_name = command_argument_parser.parse_args().mode
    if not __debug__:
        raise RuntimeError("Acceptance requires assertions")
    benchmark_run_record = END_TO_END_ARTIFACT_ROOT / f"media-imports-{benchmark_mode_name}-{uuid4().hex[:10]}"
    benchmark_run_record.mkdir(parents=True)
    print(benchmark_run_record, flush=True)
    benchmark_report_payload = {"passed": False}
    try:
        asyncio.run(verify_media_import_modes(benchmark_run_record, benchmark_mode_name, benchmark_report_payload))
        benchmark_report_payload["passed"] = True
    finally:
        (benchmark_run_record / "result.json").write_text(json.dumps(benchmark_report_payload, indent=2), encoding="utf-8")
        print(benchmark_report_payload)
