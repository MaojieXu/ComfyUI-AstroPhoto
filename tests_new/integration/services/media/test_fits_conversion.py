"""Real FITS conversion through the import coordinator."""

from io import BytesIO
from threading import Event

import numpy as np
import pytest
import tifffile
from astropy.io import fits
from sqlalchemy import select

from astrophoto_new.core.config.media import MediaSettings
from astrophoto_new.database.models import ManagedFile
from astrophoto_new.schemas.media import AppendTarget, HostPathsSource, MediaImportInput, SequenceFrameSource
from astrophoto_new.services.media import decoding
from astrophoto_new.services.media.imports.commit import commit
from astrophoto_new.services.media.imports.preview import preview
from astrophoto_new.services.media.receipts import import_receipt
from astrophoto_new.services.media.runner import OperationControl


def submit(media, runner, request, *, control=None, key="first"):
    plan = preview(media, request)
    assert plan.allowed, plan.blockers
    op = commit(media, plan.preview_id, key)
    runner.jobs[op.operation_id](control or OperationControl(Event(), Event()))
    return import_receipt(media, op.operation_id)


def paths(*files):
    return HostPathsSource(kind="host_paths", paths=[str(f) for f in files])


@pytest.mark.parametrize("dtype", ["uint8", "int8", "int16", "uint16", "int32", "uint32", "int64", "uint64", "float32", "float64"])
def test_fits_precision_and_metadata(tmp_path, dtype):
    src = tmp_path / "图像.fit"
    data = np.arange(15, dtype=dtype).reshape(3, 5)
    if dtype.startswith("float"):
        data[0, :4] = [np.nan, np.inf, -np.inf, 0.123456789123]
    else:
        data[0, :2] = [np.iinfo(dtype).min, np.iinfo(dtype).max]
    fits.writeto(src, data, header=fits.Header({"OBJECT": "source", "BAYERPAT": "RGGB", "EXPTIME": 120}))
    before = src.read_bytes()
    facts = decoding.probe(src, "image").facts
    result, raw = decoding.convert_to_fits(src, facts=facts, max_decoded_bytes=4096)
    with fits.open(BytesIO(raw)) as hdus:
        assert len(hdus) == 1
        assert not {"OBJECT", "BAYERPAT", "EXPTIME", "APORIG", "APPIX", "COMMENT"} & set(hdus[0].header)
        assert hdus[0].data.dtype.name == dtype
        np.testing.assert_array_equal(hdus[0].data, data)
    assert src.read_bytes() == before


def test_real_dng(tmp_path, make_media):
    source = tmp_path / "sensor.dng"
    pixels = np.random.default_rng(42).integers(0, 16384, (256, 384), dtype=np.uint16)
    tifffile.imwrite(
        source,
        pixels,
        photometric=32803,
        metadata=None,
        extratags=[
            (50706, "B", 4, (1, 4, 0, 0), False),
            (50707, "B", 4, (1, 1, 0, 0), False),
            (50708, "s", 0, "Test camera", False),
            (33421, "H", 2, (2, 2), False),
            (33422, "B", 4, (0, 1, 1, 2), False),
            (50717, "I", 1, 16383, False),
            (50721, "2i", 9, tuple(x for v in (1, 0, 0, 0, 1, 0, 0, 0, 1) for x in (v, 1)), False),
            (50778, "H", 1, 21, False),
        ],
    )
    uploaded = tmp_path / "upload"
    uploaded.write_bytes(source.read_bytes())
    assert decoding.probe(uploaded, "image", original_name="sensor.dng").source_format == "dng"
    media, runner = make_media()
    receipt = submit(media, runner, MediaImportInput(media_type="image", source=paths(source)))
    assert receipt.status == "completed", receipt
    result = media.files.asset_directory("image", media.assets.get(receipt.created[0].asset_id).name) / "sensor.fits"
    np.testing.assert_array_equal(fits.getdata(result), pixels)


def inputs(tmp_path):
    files = []
    for i in range(4):
        path = tmp_path / f"{i}.fit"
        fits.writeto(path, np.full((5, 7), i, dtype="uint16"))
        files.append(path)
    return files


def test_budget_limits_single_and_combined_images(tmp_path, make_media, monkeypatch):
    from threading import current_thread

    files = inputs(tmp_path)
    data = MediaImportInput(media_type="sequence", source=paths(*files))
    # A 5x7 uint16 image is 70 bytes. Four buffers per image permit exactly one slot here.
    small, _ = make_media(MediaSettings(conversion_memory_bytes=279))
    assert not preview(small, data).allowed
    media, runner = make_media(MediaSettings(conversion_workers=4, conversion_memory_bytes=280))
    caller = current_thread()
    original = decoding.convert_to_fits

    def convert(*args, **kwargs):
        assert current_thread() is caller
        return original(*args, **kwargs)

    monkeypatch.setattr(decoding, "convert_to_fits", convert)
    assert submit(media, runner, data).status == "completed"


@pytest.mark.parametrize("extension", ["Thumbnail", "SCI"])
def test_primary_image_only_with_pixinsight_style_extensions(tmp_path, extension):
    path = tmp_path / "multiple.fits"
    pixels = np.arange(24, dtype=np.float32).reshape(4, 6)
    primary = fits.PrimaryHDU(pixels, header=fits.Header({"CREATOR": "PixInsight"}))
    thumbnail = fits.ImageHDU(np.zeros((3, 2, 3), np.uint8), name=extension)
    fits.HDUList([primary, thumbnail, fits.BinTableHDU()]).writeto(path, checksum=True)
    original = path.read_bytes()
    plan = decoding.probe(path, "image")
    assert plan.supported and not plan.warnings
    _, payload = decoding.convert_to_fits(path, facts=plan.facts, max_decoded_bytes=pixels.nbytes)
    with fits.open(BytesIO(payload)) as hdus:
        assert len(hdus) == 1
        np.testing.assert_array_equal(hdus[0].data, pixels)
    assert path.read_bytes() == original


@pytest.mark.filterwarnings("error")
def test_stale_checksum_and_broken_extension_do_not_trigger_verification(tmp_path):
    path = tmp_path / "stale.fits"
    pixels = np.arange(15, dtype=np.uint8).reshape(3, 5)
    fits.writeto(path, pixels, checksum=True)
    raw = bytearray(path.read_bytes())
    raw[2880] = pixels[0, 0] = 42
    path.write_bytes(raw + b"XTENSION" + bytes(2872))
    plan = decoding.probe(path, "image")
    assert plan.supported
    _, payload = decoding.convert_to_fits(path, facts=plan.facts, max_decoded_bytes=pixels.nbytes)
    np.testing.assert_array_equal(fits.getdata(BytesIO(payload)), pixels)


def test_empty_primary_is_not_replaced_by_extension(tmp_path):
    path = tmp_path / "empty.fits"
    fits.HDUList([fits.PrimaryHDU(), fits.ImageHDU(np.ones((4, 6), np.uint8))]).writeto(path)
    assert decoding.probe(path, "image").blockers == ("fits_primary_image_missing",)


@pytest.mark.parametrize("suffix", ["bmp", "webp"])
def test_lossless_simple_raster(tmp_path, suffix):
    from PIL import Image

    source = tmp_path / f"stars.{suffix}"
    data = np.arange(60, dtype=np.uint8).reshape(4, 5, 3)
    Image.fromarray(data).save(source, lossless=True)
    plan = decoding.probe(source, "image")
    assert plan.supported
    _, out = decoding.convert_to_fits(source, facts=plan.facts, max_decoded_bytes=1000)
    np.testing.assert_array_equal(fits.getdata(BytesIO(out)), np.moveaxis(data, -1, 0))


def test_out_of_order_append_and_copy(tmp_path, make_media, monkeypatch):
    media, runner = make_media(MediaSettings(conversion_workers=2))
    sources = inputs(tmp_path)
    original = decoding.convert_to_fits
    later = Event()

    def convert(path, **kwargs):
        if path == sources[0]:
            assert later.wait(5)
        result = original(path, **kwargs)
        if path == sources[1]:
            later.set()
        return result

    monkeypatch.setattr(decoding, "convert_to_fits", convert)
    receipt = submit(media, runner, MediaImportInput(media_type="sequence", source=paths(*sources[:2]), name="Frames"))
    assert receipt.status == "completed"
    item = media.assets.get(receipt.created[0].asset_id)
    appended = submit(
        media,
        runner,
        MediaImportInput(
            media_type="sequence", source=paths(*sources[2:]), append_to=AppendTarget(asset_id=item.id, expected_version=item.row_version)
        ),
        key="more",
    )
    assert appended.status == "completed"
    with media.database.read() as db:
        members = [(f.id, f.stored_filename) for f in db.scalars(select(ManagedFile).order_by(ManagedFile.position))]
    assert len(members) == 4
    directory = media.files.asset_directory("sequence", item.name)
    for i, (_, filename) in enumerate(members):
        assert np.all(fits.getdata(directory / filename) == i)
    updated = media.assets.get(item.id)
    monkeypatch.setattr(decoding, "convert_to_fits", lambda *a, **k: pytest.fail("Unexpected conversion"))
    copy = submit(
        media,
        runner,
        MediaImportInput(
            media_type="image",
            source=SequenceFrameSource(
                kind="sequence_frame", asset_id=item.id, expected_version=updated.row_version, file_id=members[0][0]
            ),
        ),
        key="copy",
    )
    assert copy.status == "completed"


@pytest.mark.parametrize(
    "cancel,kind,expected", [(True, "sequence", "cancelled"), (False, "sequence", "failed"), (False, "image", "partial")]
)
def test_interruption(tmp_path, make_media, monkeypatch, cancel, kind, expected):
    media, runner = make_media()
    files = inputs(tmp_path)
    control = OperationControl(Event(), Event())
    original = decoding.convert_to_fits

    def fail(path, **kwargs):
        if path == files[0]:
            if cancel:
                control.cancel_requested.set()
            else:
                raise ValueError("Conversion interrupted")
        return original(path, **kwargs)

    monkeypatch.setattr(decoding, "convert_to_fits", fail)
    receipt = submit(media, runner, MediaImportInput(media_type=kind, source=paths(*files)), control=control)
    assert receipt.status == expected
    assert receipt.created_count == (3 if kind == "image" else 0)
    assert len(list(media.files.root.rglob("*.fits"))) == receipt.created_count
