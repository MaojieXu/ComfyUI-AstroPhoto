import asyncio

import pytest
from tests_new.integration.services.media.helpers import create_two_frame_sequence

from astrophoto_new.core.config.preview import PreviewSettings
from astrophoto_new.core.errors import AstroPhotoError
from astrophoto_new.services.assets import preview


def test_frame_selection_eviction_and_cancel(make_media, monkeypatch):
    media, _ = make_media()
    aid, first, second, version, path = create_two_frame_sequence(media.database, media)
    service = preview.AssetPreviewService(media.database, media.files, PreviewSettings(cache_bytes=14))
    calls = []

    def decode(stream, settings):
        calls.append(stream.name)
        return stream.read()

    monkeypatch.setattr(preview, "render_preview", decode)

    async def exercise():
        with pytest.raises(asyncio.CancelledError):
            await service.preview(aid, version, connected=lambda: False)
        assert not calls
        assert await service.preview(aid, version) == b"FITS-CONTENT"
        assert await service.preview(aid, version, first) == b"FITS-CONTENT"
        assert len(calls) == 1
        assert await service.preview(aid, version, second) == b"SECOND-FRAME"
        assert await service.preview(aid, version, first) == b"FITS-CONTENT"
        assert len(calls) == 3
        path.write_bytes(b"changed")
        with pytest.raises(AstroPhotoError) as exc:
            await service.preview(aid, version, second)
        assert exc.value.code == "ASSET_FILE_UNAVAILABLE"
        assert len(calls) == 3

    asyncio.run(exercise())
