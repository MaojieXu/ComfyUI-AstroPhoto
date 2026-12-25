"""Check uploaded SER video preview selection through the HTTP route."""

import asyncio
import struct
from uuid import uuid4

from tests.support.http import open_http_test_application, send_http_test_request

from astrophoto.api.router import HTTP_API_BASE_PATH


def test_uploaded_video_preview_uses_ser_action_without_host_path(tmp_path):
    """Preview an uploaded SER video without requiring a host filesystem path."""

    async def verify_ser_upload_preview():
        """Upload one minimal SER file and inspect its import preview action."""
        async with open_http_test_application(tmp_path / "library") as (
            http_test_client,
            authorized_request_headers,
        ):
            authorized_request_headers["Sec-Fetch-Site"] = "same-origin"
            browser_upload_identifier = str(uuid4())
            ser_payload_bytes = struct.pack(
                "<14s7I120sQQ",
                b"LUCAM-RECORDER",
                0,
                8,
                0,
                2,
                2,
                8,
                2,
                b"",
                0,
                0,
            ) + bytes(8)
            async with http_test_client.put(
                f"{HTTP_API_BASE_PATH}/asset-uploads/{browser_upload_identifier}",
                headers=authorized_request_headers,
                data=ser_payload_bytes,
            ) as upload_http_response:
                assert upload_http_response.status == 201
                assert (await upload_http_response.json())["upload_id"] == browser_upload_identifier
            upload_source_mapping = {
                "kind": "uploads",
                "items": [
                    {
                        "upload_id": browser_upload_identifier,
                        "name": "moon.SER",
                    }
                ],
            }
            import_preview_payload = {
                "media_type": "video",
                "source": upload_source_mapping,
            }
            preview_plan_response = await send_http_test_request(
                http_test_client,
                authorized_request_headers,
                "POST",
                "/asset-imports/preview",
                json=import_preview_payload,
            )
            assert preview_plan_response["allowed"]
            (preview_plan_item,) = preview_plan_response["items"]
            assert preview_plan_item["action"] == "to_ser"
            assert preview_plan_item["internal_format"] == "ser"
            assert preview_plan_item["pixel_representation"] == "mono"
            assert preview_plan_item["estimated_output_bytes"] == len(ser_payload_bytes)

    asyncio.run(verify_ser_upload_preview())
