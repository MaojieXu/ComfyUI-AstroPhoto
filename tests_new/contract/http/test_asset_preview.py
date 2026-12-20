import asyncio
from io import BytesIO

import numpy as np
import pytest
from astropy.io import fits
from PIL import Image
from tests_new.integration.services.media.helpers import create_asset_file
from tests_new.support.equipment import INSTANCE, LOCAL, RUNTIME, application
from tests_new.support.http import client_for

from astrophoto_new.api.registry import build_routes
from astrophoto_new.api.router import BASE
from astrophoto_new.core.config.preview import PreviewSettings
from astrophoto_new.database.models import ManagedFile
from astrophoto_new.services.assets import preview
from astrophoto_new.services.media.preview import render_preview
from astrophoto_new.storage.media.reading import inspect


@pytest.mark.parametrize("channels", [1, 2, 3, 4])
def test_display_preserves_faint_detail_and_channel_order(tmp_path, channels):
    plane = np.tile(np.arange(1024, dtype=np.uint16) // 16 + 30000, (400, 1))
    data = plane if channels == 1 else np.stack([plane + i * 16 for i in range(channels)])
    path = tmp_path / "input.fits"
    fits.writeto(path, data)
    with path.open("rb") as stream:
        jpeg = render_preview(stream, PreviewSettings())
    image = Image.open(BytesIO(jpeg))
    assert image.size == (512, 200)
    assert image.mode == ("RGB" if channels >= 3 else "L")
    assert np.asarray(image)[30, -10].mean() > np.asarray(image)[30, 10].mean() + 60
    if channels >= 3:
        r, g, b = image.getpixel((190, 30))
        assert r < g < b


def test_constant_and_nonfinite(tmp_path):
    path = tmp_path / "float.fits"
    data = np.full((20, 30), np.nan, dtype=np.float32)
    fits.writeto(path, data)
    with path.open("rb") as stream, pytest.raises(ValueError, match="finite"):
        render_preview(stream, PreviewSettings())
    data[:10] = 7
    fits.writeto(path, data, overwrite=True)
    with path.open("rb") as stream:
        assert Image.open(BytesIO(render_preview(stream, PreviewSettings()))).getextrema() == (0, 0)


def test_preview_identity_cache_and_http_contract(tmp_path, monkeypatch):
    calls = []

    def track(*args):
        calls.append(1)
        return render_preview(*args)

    monkeypatch.setattr(preview, "render_preview", track)

    async def exercise():
        async with application(tmp_path) as app, client_for(*build_routes(app), runtime=app.runtime) as http:
            with app.storage.acquire() as binding:
                service = binding.services.preview
                db, files = service.database, service.files
                aid, fid, version = create_asset_file(db, files)
                path = files.asset_directory("image", "Source") / "source.fit"
                fits.writeto(path, np.arange(4096, dtype=np.uint16).reshape(64, 64), overwrite=True)
                identity = inspect(files, files.asset_relative_key("image", "Source", "source.fit"))
                with db.write() as tx:
                    row = tx.session.get(ManagedFile, fid)
                    row.registered_fingerprint = identity.as_json()
                    row.size_bytes = identity.size_bytes
                headers = {**LOCAL, "Sec-Fetch-Site": "same-origin", RUNTIME: app.runtime.runtime_id, INSTANCE: app.storage.instance_id}
                base = f"{BASE}/assets/{aid}/preview"
                url = base + f"?expected_version={version}"

                async def read():
                    async with http.get(url, headers=headers) as res:
                        assert res.status == 200, await res.text()
                        assert res.content_type == "image/jpeg" and res.headers["X-Request-ID"]
                        return await res.read()

                first, second = await asyncio.gather(read(), read())
                assert first == second and len(calls) == 1
                assert inspect(files, files.asset_relative_key("image", "Source", "source.fit")) == identity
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
