import asyncio

import numpy as np
import pytest
from astropy.io import fits
from tests.support.application import INSTANCE, LOCAL, RUNTIME, application
from tests.support.http import client_for
from tests.support.media import create_asset_file

from astrophoto.api.registry import build_routes
from astrophoto.api.router import BASE
from astrophoto.core.config.preferences import RuntimePreviewSettings
from astrophoto.database.models import ManagedFileRecord
from astrophoto.services.assets import preview
from astrophoto.services.media.preview import render_asset_preview
from astrophoto.storage.media.reading import read_managed_file_identity


@pytest.mark.parametrize(("channels", "expected_channels"), [(1, 1), (2, 1), (3, 3), (4, 3)])
def test_display_preserves_faint_detail_and_channel_order(tmp_path, channels, expected_channels):
    plane = np.tile(np.arange(1024, dtype=np.uint16) // 16 + 30000, (400, 1))
    data = plane if channels == 1 else np.stack([plane + i * 16 for i in range(channels)])
    path = tmp_path / "input.fits"
    fits.writeto(path, data)
    with path.open("rb") as stream:
        frame = render_asset_preview(stream, RuntimePreviewSettings())
    assert (frame.image_width_pixels, frame.image_height_pixels, frame.image_channel_count) == (512, 200, expected_channels)
    assert len(frame.packed_pixel_bytes) == frame.image_width_pixels * frame.image_height_pixels * frame.image_channel_count
    image = np.frombuffer(frame.packed_pixel_bytes, dtype=np.uint8).reshape(
        frame.image_height_pixels, frame.image_width_pixels, frame.image_channel_count
    )
    assert image[30, -10].mean() > image[30, 10].mean() + 60
    if channels >= 3:
        r, g, b = image[30, 190]
        assert r < g < b


def test_packed_gray_and_interleaved_rgb(tmp_path):
    gray_path = tmp_path / "gray.fits"
    fits.writeto(gray_path, np.array([[0, 0, 0], [200, 200, 200]], dtype=np.uint16))
    with gray_path.open("rb") as stream:
        gray = render_asset_preview(stream, RuntimePreviewSettings())
    assert (gray.image_width_pixels, gray.image_height_pixels, gray.image_channel_count) == (3, 2, 1)
    assert gray.packed_pixel_bytes == b"\x00\x00\x00\xff\xff\xff"

    rgb_path = tmp_path / "rgb.fits"
    rgb = np.stack([np.full((2, 3), level, dtype=np.uint16) for level in (10, 100, 200)])
    fits.writeto(rgb_path, rgb)
    with rgb_path.open("rb") as stream:
        color = render_asset_preview(stream, RuntimePreviewSettings())
    assert (color.image_width_pixels, color.image_height_pixels, color.image_channel_count) == (3, 2, 3)
    pixel = color.packed_pixel_bytes[:3]
    assert pixel[0] == 0 and 0 < pixel[1] < 255 and pixel[2] == 255
    assert color.packed_pixel_bytes == pixel * 6


def test_constant_and_nonfinite(tmp_path):
    path = tmp_path / "float.fits"
    data = np.full((20, 30), np.nan, dtype=np.float32)
    fits.writeto(path, data)
    with path.open("rb") as stream, pytest.raises(ValueError, match="finite"):
        render_asset_preview(stream, RuntimePreviewSettings())
    data[:10] = 7
    fits.writeto(path, data, overwrite=True)
    with path.open("rb") as stream:
        frame = render_asset_preview(stream, RuntimePreviewSettings())
        assert frame.packed_pixel_bytes == bytes(frame.image_width_pixels * frame.image_height_pixels)


def test_preview_identity_cache_and_http_contract(tmp_path, monkeypatch):
    calls = []

    def track(*args):
        calls.append(1)
        return render_asset_preview(*args)

    monkeypatch.setattr(preview, "render_asset_preview", track)

    async def exercise():
        async with application(tmp_path) as app, client_for(*build_routes(app), runtime=app.runtime) as http:
            with app.storage.acquire_library_service_binding() as binding:
                service = binding.active_library_services.asset_preview_service
                db, files = service.database_transaction_manager, service.managed_media_paths
                aid, fid, version = create_asset_file(db, files)
                path = files.resolve_asset_directory("image", "Source") / "source.fit"
                fits.writeto(path, np.arange(4096, dtype=np.uint16).reshape(64, 64), overwrite=True)
                identity = read_managed_file_identity(files, files.build_asset_relative_key("image", "Source", "source.fit"))
                with db.open_write_transaction() as tx:
                    row = tx.database_write_session.get(ManagedFileRecord, fid)
                    row.managed_file_registered_fingerprint = identity.encode_file_identity()
                    row.managed_file_size_bytes = identity.media_size_bytes
                with path.open("rb") as stream:
                    expected = render_asset_preview(stream, RuntimePreviewSettings())
                headers = {
                    **LOCAL,
                    "Sec-Fetch-Site": "same-origin",
                    RUNTIME: app.runtime.runtime_id,
                    INSTANCE: app.storage.library_instance_identifier,
                }
                base = f"{BASE}/assets/{aid}/preview"
                url = base + f"?expected_version={version}"

                async def read():
                    async with http.get(url, headers=headers) as res:
                        assert res.status == 200, await res.text()
                        assert res.content_type == "application/octet-stream"
                        assert res.headers["X-AstroPhoto-Width"] == "64"
                        assert res.headers["X-AstroPhoto-Height"] == "64"
                        assert res.headers["X-AstroPhoto-Channels"] == "1"
                        assert res.headers["X-Request-ID"]
                        return await res.read()

                first, second = await asyncio.gather(read(), read())
                assert first == second == expected.packed_pixel_bytes and len(calls) == 1
                assert read_managed_file_identity(files, files.build_asset_relative_key("image", "Source", "source.fit")) == identity
                for suffix, code in [
                    ("", 422),
                    ("?expected_version=2", 409),
                    ("?expected_version=1&file_id=999", 404),
                    ("?expected_version=1&size=large", 422),
                ]:
                    async with http.get(base + suffix, headers=headers) as res:
                        assert res.status == code
                path.unlink()
                async with http.get(url, headers=headers) as res:
                    assert res.status == 409
                    assert (await res.json())["error"]["code"] == "ASSET_FILE_UNAVAILABLE"

    asyncio.run(exercise())


def test_asset_preview_http_returns_interleaved_rgb(tmp_path):
    async def exercise():
        async with application(tmp_path) as app, client_for(*build_routes(app), runtime=app.runtime) as http:
            with app.storage.acquire_library_service_binding() as binding:
                service = binding.active_library_services.asset_preview_service
                db, files = service.database_transaction_manager, service.managed_media_paths
                aid, fid, version = create_asset_file(db, files, name="Color")
                path = files.resolve_asset_directory("image", "Color") / "source.fit"
                rgb = np.stack([np.full((2, 3), level, dtype=np.uint16) for level in (10, 100, 200)])
                fits.writeto(path, rgb, overwrite=True)
                identity = read_managed_file_identity(files, files.build_asset_relative_key("image", "Color", "source.fit"))
                with db.open_write_transaction() as tx:
                    row = tx.database_write_session.get(ManagedFileRecord, fid)
                    row.managed_file_registered_fingerprint = identity.encode_file_identity()
                    row.managed_file_size_bytes = identity.media_size_bytes
                headers = {
                    **LOCAL,
                    "Sec-Fetch-Site": "same-origin",
                    RUNTIME: app.runtime.runtime_id,
                    INSTANCE: app.storage.library_instance_identifier,
                }
                async with http.get(f"{BASE}/assets/{aid}/preview?expected_version={version}", headers=headers) as res:
                    assert res.status == 200, await res.text()
                    assert res.content_type == "application/octet-stream"
                    assert res.headers["X-AstroPhoto-Width"] == "3"
                    assert res.headers["X-AstroPhoto-Height"] == "2"
                    assert res.headers["X-AstroPhoto-Channels"] == "3"
                    body = await res.read()
                assert len(body) == 18
                pixel = body[:3]
                assert pixel[0] == 0 and 0 < pixel[1] < 255 and pixel[2] == 255
                assert body == pixel * 6

    asyncio.run(exercise())
