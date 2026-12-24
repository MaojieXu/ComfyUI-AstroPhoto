import asyncio

import pytest
from tests.support.media import create_two_frame_sequence

from astrophoto.core.config.preferences import RuntimePreviewSettings
from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.services.assets import preview
from astrophoto.services.media.pixels import PixelFrame


def _frame(data: bytes) -> PixelFrame:
    return PixelFrame(width=len(data), height=1, channels=1, data=data)


def test_frame_selection_eviction_and_cancel(make_media, monkeypatch):
    media, _ = make_media()
    aid, first, second, version, path = create_two_frame_sequence(media.database, media)
    service = preview.AssetPreviewService(media.database, media.files, RuntimePreviewSettings(preview_cache_capacity_bytes=14))
    calls = []

    def decode(stream, settings):
        calls.append(stream.name)
        return _frame(stream.read())

    monkeypatch.setattr(preview, "render_preview", decode)

    async def exercise():
        with pytest.raises(asyncio.CancelledError):
            await service.preview(aid, version, connected=lambda: False)
        assert not calls
        assert (await service.preview(aid, version)).data == b"FITS-CONTENT"
        assert (await service.preview(aid, version, first)).data == b"FITS-CONTENT"
        assert len(calls) == 1
        assert (await service.preview(aid, version, second)).data == b"SECOND-FRAME"
        assert (await service.preview(aid, version, first)).data == b"FITS-CONTENT"
        assert len(calls) == 3
        path.write_bytes(b"changed")
        with pytest.raises(AstroPhotoError) as exc:
            await service.preview(aid, version, second)
        assert exc.value.code == "ASSET_FILE_UNAVAILABLE"
        assert len(calls) == 3

    asyncio.run(exercise())


def test_oversized_frame_is_skipped_without_evicting_cache(make_media, monkeypatch):
    media, _ = make_media()
    aid, first, second, version, _ = create_two_frame_sequence(media.database, media)
    service = preview.AssetPreviewService(media.database, media.files, RuntimePreviewSettings(preview_cache_capacity_bytes=14))
    calls = []
    oversized = b"OVERSIZED-FRAME"

    def decode(stream, settings):
        calls.append(stream.name)
        data = oversized if str(stream.name).endswith("second.fit") else b"FITS-CONTENT"
        return _frame(data)

    monkeypatch.setattr(preview, "render_preview", decode)

    async def exercise():
        cached = await service.preview(aid, version, first)
        assert cached.data == b"FITS-CONTENT" and len(calls) == 1
        large = await service.preview(aid, version, second)
        assert large.data == oversized and len(calls) == 2
        assert await service.preview(aid, version, first) == cached
        assert len(calls) == 2
        assert await service.preview(aid, version, second) == large
        assert len(calls) == 3

    asyncio.run(exercise())
