"""Real FITS conversion through the import coordinator."""

import os
from io import BytesIO
from pathlib import Path
from threading import Barrier, Event

import imagecodecs
import numpy as np
import pytest
import rawpy
import tifffile
from astropy.io import fits
from sqlalchemy import select
from tests.support.image_samples import write_dng, write_png16

from astrophoto.core.config.system import RuntimeMediaSettings
from astrophoto.database.models import ManagedFileRecord
from astrophoto.schemas.media import AppendTarget, HostPathsSource, MediaImportInput, SequenceFrameSource
from astrophoto.services.media import decoding
from astrophoto.services.media.imports.commit import commit
from astrophoto.services.media.imports.preview import preview
from astrophoto.services.media.receipts import import_receipt
from astrophoto.services.media.runner import OperationControl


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


@pytest.mark.parametrize(
    "filename", ["1230.cr2", "4659.cr3", "5227.nef", "1582.arw", "2726.raf", "7317.dng", "1116.x3f", "7795.mrw", "2680.erf"]
)
def test_camera_raw_import(filename, make_media):
    if not (directory := os.getenv("ASTROPHOTO_RAW_SAMPLES")):
        pytest.skip("Camera samples are opt-in")
    source = Path(directory) / filename
    if not source.is_file():
        pytest.skip("Optional CC0 camera sample missing (see docs/testing.md)")
    with rawpy.imread(str(source)) as camera:
        expected = camera.raw_image_visible.copy()
    facts = decoding.probe(source, "image").facts
    if filename == "1116.x3f":
        assert expected.ndim == 3
        with pytest.raises(decoding.MediaDecodeError, match="raw_layout_unsupported"):
            decoding.convert_to_fits(source, facts=facts, max_decoded_bytes=expected.nbytes)
        return
    assert expected.shape == (facts.height, facts.width)
    media, runner = make_media()
    receipt = submit(media, runner, MediaImportInput(media_type="image", source=paths(source)))
    assert receipt.status == "completed", receipt
    asset = media.assets.get(receipt.created[0].asset_id)
    output = media.files.resolve_asset_directory("image", asset.name) / source.with_suffix(".fits").name
    np.testing.assert_array_equal(fits.getdata(output), expected)


def test_synthetic_dng(tmp_path, make_media):
    source = tmp_path / "sensor.dng"
    pixels = write_dng(source)
    uploaded = tmp_path / "upload"
    uploaded.write_bytes(source.read_bytes())
    assert decoding.probe(uploaded, "image", original_name="sensor.dng").source_format == "dng"
    media, runner = make_media()
    receipt = submit(media, runner, MediaImportInput(media_type="image", source=paths(source)))
    assert receipt.status == "completed", receipt
    result = media.files.resolve_asset_directory("image", media.assets.get(receipt.created[0].asset_id).name) / "sensor.fits"
    np.testing.assert_array_equal(fits.getdata(result), pixels)


def test_fits_nonstandard_scaling_and_blank_keep_raw_samples(tmp_path, make_media):
    source = tmp_path / "scaled.fit"
    pixels = np.array([-32768, -2, 0, 1, 42, 32767], dtype=np.int16).reshape(2, 3)
    hdu = fits.PrimaryHDU(pixels)
    hdu.header["BSCALE"] = 0.5
    hdu.header["BZERO"] = 100.0
    hdu.header["BLANK"] = 0
    hdu.writeto(source)
    media, runner = make_media()

    receipt = submit(media, runner, MediaImportInput(media_type="image", source=paths(source)))

    assert receipt.status == "completed", receipt
    with media.database.open_read_session() as db:
        stored = db.scalars(select(ManagedFileRecord)).one()
        assert (stored.managed_file_format, stored.managed_file_bit_depth, stored.managed_file_sample_type) == ("fits", 16, "int16")
        stored_filename = stored.managed_file_stored_filename
    asset = media.assets.get(receipt.created[0].asset_id)
    result = media.files.resolve_asset_directory("image", asset.name) / stored_filename
    with fits.open(result) as hdus:
        assert np.array_equal(hdus[0].data, pixels)
        assert not {"BSCALE", "BZERO", "BLANK"} & set(hdus[0].header)


def test_tiff_float16_is_stored_as_float32(tmp_path, make_media):
    source = tmp_path / "float16.tif"
    pixels = np.array(
        [0.0, np.finfo(np.float16).smallest_subnormal, 1.5, 65504.0, np.inf, -np.inf, np.nan],
        dtype=np.float16,
    ).reshape(1, 7)
    tifffile.imwrite(source, pixels, photometric="minisblack")
    media, runner = make_media()

    receipt = submit(media, runner, MediaImportInput(media_type="image", source=paths(source)))

    assert receipt.status == "completed", receipt
    with media.database.open_read_session() as db:
        stored = db.scalars(select(ManagedFileRecord)).one()
        assert (stored.managed_file_format, stored.managed_file_bit_depth, stored.managed_file_sample_type) == ("fits", 32, "float32")
        stored_filename = stored.managed_file_stored_filename
    asset = media.assets.get(receipt.created[0].asset_id)
    result = media.files.resolve_asset_directory("image", asset.name) / stored_filename
    with fits.open(result) as hdus:
        actual = hdus[0].data
        assert actual.dtype.name == "float32"
        np.testing.assert_array_equal(actual, pixels.astype(np.float32))


def test_tiff_palette_is_stored_as_uint16_rgb(tmp_path, make_media):
    source = tmp_path / "palette.tif"
    indices = np.array([[0, 1], [2, 3]], dtype=np.uint8)
    colormap = np.zeros((3, 256), dtype=np.uint16)
    for index, value in enumerate((0x1234, 0x1235, 0x1236, 0x1237)):
        colormap[:, index] = [value, value + 0x100, value + 0x200]
    tifffile.imwrite(source, indices, photometric="palette", colormap=colormap)
    media, runner = make_media()

    receipt = submit(media, runner, MediaImportInput(media_type="image", source=paths(source)))

    assert receipt.status == "completed", receipt
    with media.database.open_read_session() as db:
        stored = db.scalars(select(ManagedFileRecord)).one()
        assert (stored.image_channel_count, stored.managed_file_bit_depth, stored.managed_file_sample_type) == (3, 16, "uint16")
        stored_filename = stored.managed_file_stored_filename
    asset = media.assets.get(receipt.created[0].asset_id)
    result = media.files.resolve_asset_directory("image", asset.name) / stored_filename
    with fits.open(result) as hdus:
        np.testing.assert_array_equal(hdus[0].data, colormap[:, indices])


def test_16_bit_rgb_png_is_stored_as_uint16(tmp_path, make_media):
    source = tmp_path / "rgb16.png"
    pixels = np.array(
        [[[0x1234, 0x2345, 0x3456], [0x1235, 0x2346, 0x3457]]],
        dtype=np.uint16,
    )

    write_png16(source, 2, pixels)
    media, runner = make_media()

    receipt = submit(media, runner, MediaImportInput(media_type="image", source=paths(source)))

    assert receipt.status == "completed", receipt
    with media.database.open_read_session() as db:
        stored = db.scalars(select(ManagedFileRecord)).one()
        assert (stored.image_channel_count, stored.managed_file_bit_depth, stored.managed_file_sample_type) == (3, 16, "uint16")
        stored_filename = stored.managed_file_stored_filename
    asset = media.assets.get(receipt.created[0].asset_id)
    result = media.files.resolve_asset_directory("image", asset.name) / stored_filename
    with fits.open(result) as hdus:
        np.testing.assert_array_equal(hdus[0].data, np.moveaxis(pixels, -1, 0))


def inputs(tmp_path):
    files = []
    for i in range(4):
        path = tmp_path / f"{i}.fit"
        fits.writeto(path, np.full((5, 7), i, dtype="uint16"), header=fits.Header({"OBJECT": "strip"}))
        files.append(path)
    return files


def test_apng_concurrency_respects_frame_budget(tmp_path, make_media, monkeypatch):
    frames = np.random.default_rng(42).integers(0, 65536, (16, 8, 8, 3), dtype=np.uint16)
    files = [tmp_path / f"{i}.png" for i in range(4)]
    for path in files:
        path.write_bytes(imagecodecs.apng_encode(frames))
    settings = RuntimeMediaSettings(conversion_workers=4, conversion_memory_bytes=2 * 4 * frames[0].nbytes)
    media, runner = make_media(settings)
    decode = imagecodecs.apng_decode
    pair = Barrier(2, timeout=5)
    mappings = []

    def observe(data, *, index):
        mappings.append(data)
        pair.wait()
        assert sum(not mapping.closed for mapping in mappings) <= 2
        return decode(data, index=index)

    monkeypatch.setattr(imagecodecs, "apng_decode", observe)
    receipt = submit(media, runner, MediaImportInput(media_type="image", source=paths(*files)))
    assert receipt.created_count == len(files)
    assert len(mappings) == len(files) and all(mapping.closed for mapping in mappings)


def test_budget_limits_single_and_combined_images(tmp_path, make_media, monkeypatch):
    from threading import current_thread

    files = inputs(tmp_path)
    data = MediaImportInput(media_type="sequence", source=paths(*files))
    # A 5x7 uint16 image is 70 bytes. Four buffers per image permit exactly one slot here.
    small, _ = make_media(RuntimeMediaSettings(conversion_memory_bytes=279))
    assert not preview(small, data).allowed
    media, runner = make_media(RuntimeMediaSettings(conversion_workers=4, conversion_memory_bytes=280))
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
    media, runner = make_media(RuntimeMediaSettings(conversion_workers=2))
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
    with media.database.open_read_session() as db:
        members = [
            (f.managed_file_id, f.managed_file_stored_filename)
            for f in db.scalars(select(ManagedFileRecord).order_by(ManagedFileRecord.managed_file_position))
        ]
    assert len(members) == 4
    directory = media.files.resolve_asset_directory("sequence", item.name)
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
    assert len(list(media.files.library_storage_root.rglob("*.fits"))) == receipt.created_count


@pytest.mark.parametrize("dtype", ["uint8", "int8", "int16", "uint16", "int32", "uint32", "int64", "uint64", "float32", "float64"])
def test_clean_fits_copy_preserves_exact_bytes_and_uses_fits_suffix(make_media, tmp_path, monkeypatch, dtype):
    media, runner = make_media()
    path = tmp_path / "clean.fit"
    data = np.arange(15, dtype=dtype).reshape(3, 5)
    fits.writeto(path, data)
    assert decoding.probe(path, "image").can_copy_fits
    monkeypatch.setattr(decoding, "convert_to_fits", lambda *args, **kwargs: pytest.fail("Clean FITS was encoded"))
    result = submit(media, runner, MediaImportInput(media_type="image", source=paths(path)))
    assert result.status == "completed"
    product = media.files.resolve_asset_directory("image", "clean") / "clean.fits"
    assert product.read_bytes() == path.read_bytes() and not product.samefile(path)
    with media.database.open_read_session() as session:
        assert session.scalar(select(ManagedFileRecord)).managed_file_conversion["conversion_method"] == "copy"


@pytest.mark.parametrize("field,value", [("OBJECT", "remove"), ("BLANK", 1), ("BSCALE", 2), ("BZERO", 7), ("BAYERPAT", "RGGB")])
def test_fits_with_nonstructural_cards_or_scaling_requires_conversion(tmp_path, field, value):
    path = tmp_path / "metadata.fit"
    hdu = fits.PrimaryHDU(np.ones((3, 7), dtype=np.int16))
    hdu.header[field] = value
    hdu.writeto(path)
    assert not decoding.probe(path, "image").can_copy_fits


def test_clean_fits_replacement_is_rejected_without_publishing(make_media, tmp_path):
    media, runner = make_media()
    path = tmp_path / "clean.fit"
    fits.writeto(path, np.zeros((3, 7), dtype=np.uint16))
    plan = preview(media, MediaImportInput(media_type="image", source=paths(path)))
    assert plan.items[0].action == "copy"
    op = commit(media, plan.preview_id, "replace-before-copy").operation_id
    other = tmp_path / "replacement.fit"
    fits.writeto(other, np.ones((3, 7), dtype=np.uint16))
    other.replace(path)
    runner.jobs[op](OperationControl(Event(), Event()))
    assert import_receipt(media, op).failed_count == 1
    assert not list(media.files.library_storage_root.rglob("*.fits"))


def test_reselect_clean_fits_keeps_normalized_filename(make_media, tmp_path):
    media, _ = make_media()
    path = tmp_path / "frame.fit"
    fits.writeto(path, np.ones((3, 7), dtype=np.uint16))
    first = preview(media, MediaImportInput(media_type="image", source=paths(path)))
    selection = {"kind": "plan", "preview_id": first.preview_id, "indices": [0]}
    second = preview(media, MediaImportInput(media_type="image", source=selection))
    assert first.items[0].stored_filename == second.items[0].stored_filename == "frame.fits"
    assert second.items[0].action == "copy"


def test_extension_hdu_is_not_copied(tmp_path):
    path = tmp_path / "extra.fits"
    fits.HDUList([fits.PrimaryHDU(np.zeros((2, 2), dtype=np.uint16)), fits.ImageHDU()]).writeto(path)
    assert not decoding.probe(path, "image").can_copy_fits


def test_custom_structural_comment_requires_reencoding(make_media, tmp_path):
    media, runner = make_media()
    source = tmp_path / "private.fit"
    hdu = fits.PrimaryHDU(np.ones((3, 7), dtype=np.int16))
    hdu.header.comments["SIMPLE"] = "personal metadata"
    hdu.writeto(source)
    assert not decoding.probe(source, "image").can_copy_fits
    result = submit(media, runner, MediaImportInput(media_type="image", source=paths(source)))
    assert result.created_count == 1
    assert b"personal metadata" not in (media.files.resolve_asset_directory("image", "private") / "private.fits").read_bytes()
