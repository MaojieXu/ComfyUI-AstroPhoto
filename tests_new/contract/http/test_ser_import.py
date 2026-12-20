import asyncio
import struct
from uuid import uuid4

from tests_new.support.equipment import http_app, request


def test_uploaded_video_preview_uses_ser_action_without_requiring_a_path(tmp_path):
    async def exercise():
        from astrophoto_new.api.router import BASE

        async with http_app(tmp_path / "library") as (http, headers):
            headers["Sec-Fetch-Site"] = "same-origin"
            key = str(uuid4())
            data = struct.pack("<14s7I120sQQ", b"LUCAM-RECORDER", 0, 8, 0, 2, 2, 8, 2, b"", 0, 0) + bytes(8)
            async with http.put(f"{BASE}/asset-uploads/{key}", headers=headers, data=data) as response:
                assert response.status == 201
                assert (await response.json())["upload_id"] == key
            source = {"kind": "uploads", "items": [{"upload_id": key, "name": "moon.SER"}]}
            plan = await request(http, headers, "POST", "/asset-imports/preview", json={"media_type": "video", "source": source})
            assert plan["allowed"]
            (item,) = plan["items"]
            assert item["action"] == "to_ser" and item["internal_format"] == "ser"
            assert item["pixel_representation"] == "mono" and item["estimated_output_bytes"] == len(data)

    asyncio.run(exercise())
