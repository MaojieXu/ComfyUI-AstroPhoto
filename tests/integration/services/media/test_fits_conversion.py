"""Real FITS conversion through the import coordinator."""

import os
from io import BytesIO
from pathlib import Path
from threading import Barrier, Event

import imagecodecs
import numpy
import pytest
import rawpy
import tifffile
from astropy.io import fits
from sqlalchemy import select
from tests.support.image_samples import write_camera_raw_dng, write_sixteen_bit_png

from astrophoto.core.config.system import RuntimeMediaSettings
from astrophoto.database.models import ManagedFileRecord
from astrophoto.schemas.media import HostPathsSource, MediaImportInput, SequenceAppendTarget, SequenceFrameSource
from astrophoto.services.media import decoding
from astrophoto.services.media.imports.commit import commit_import_plan
from astrophoto.services.media.imports.preview import build_import_preview
from astrophoto.services.media.receipts import read_import_receipt
from astrophoto.services.media.runner import MediaOperationControlState


def submit_import_media(
    media_runtime_service,
    media_operation_runner,
    media_import_request,
    *,
    operation_control_state=None,
    storage_relative_key="first",
):
    """Commit, execute and read the import receipt for one request.

    Args:
        media_runtime_service: Active media service used for planning and commit.
        media_operation_runner: Runner executing the committed operation.
        media_import_request: Import request admitted by the preview planner.
        operation_control_state: Optional cancellation state for the operation.
        storage_relative_key: Storage-relative key passed to commit.
    """
    import_preview_plan = build_import_preview(media_runtime_service, media_import_request)
    assert import_preview_plan.is_import_allowed, import_preview_plan.import_plan_blocker_messages
    media_operation_record = commit_import_plan(
        media_runtime_service, import_preview_plan.import_preview_identifier, storage_relative_key
    )
    media_operation_runner.media_jobs_by_id[media_operation_record.media_operation_identifier](
        operation_control_state or MediaOperationControlState(Event(), Event())
    )
    return read_import_receipt(media_runtime_service, media_operation_record.media_operation_identifier)


def build_host_paths(*source_file_paths):
    """Wrap candidate source paths in a host-path import source.

    Args:
        source_file_paths: Candidate source file paths to wrap.
    """
    return HostPathsSource(
        kind="host_paths",
        paths=[str(source_file_path) for source_file_path in source_file_paths],
    )


@pytest.mark.parametrize(
    "sample_dtype_name", ["uint8", "int8", "int16", "uint16", "int32", "uint32", "int64", "uint64", "float32", "float64"]
)
def test_fits_precision_and_metadata(tmp_path, sample_dtype_name):
    source_file_path = tmp_path / "图像.fit"
    source_pixel_array = numpy.arange(15, dtype=sample_dtype_name).reshape(3, 5)
    if sample_dtype_name.startswith("float"):
        source_pixel_array[0, :4] = [numpy.nan, numpy.inf, -numpy.inf, 0.123456789123]
    else:
        source_pixel_array[0, :2] = [
            numpy.iinfo(sample_dtype_name).min,
            numpy.iinfo(sample_dtype_name).max,
        ]
    fits.writeto(
        source_file_path,
        source_pixel_array,
        header=fits.Header({"OBJECT": "source", "BAYERPAT": "RGGB", "EXPTIME": 120}),
    )
    original_file_bytes = source_file_path.read_bytes()
    media_probe_facts = decoding.probe_media_input(
        source_file_path,
        "image",
    ).media_probe_facts
    media_conversion_result, converted_payload_bytes = decoding.convert_to_fits(
        source_file_path,
        media_probe_facts=media_probe_facts,
        max_decoded_bytes=4096,
    )
    with fits.open(BytesIO(converted_payload_bytes)) as fits_hdu_list:
        assert len(fits_hdu_list) == 1
        assert not {
            "OBJECT",
            "BAYERPAT",
            "EXPTIME",
            "APORIG",
            "APPIX",
            "COMMENT",
        } & set(fits_hdu_list[0].header)
        assert fits_hdu_list[0].data.dtype.name == sample_dtype_name
        numpy.testing.assert_array_equal(fits_hdu_list[0].data, source_pixel_array)
    assert source_file_path.read_bytes() == original_file_bytes
    assert media_conversion_result.media_probe_facts.media_file_size_bytes == len(converted_payload_bytes)


@pytest.mark.parametrize(
    "sample_dtype_name,expected_value_array",
    [
        (
            "uint64",
            [
                0,
                1,
                1 << 53,
                (1 << 53) + 1,
                (1 << 63) - 1,
                1 << 63,
                (1 << 63) + 1,
                (1 << 64) - 1,
            ],
        ),
        (
            "int64",
            [
                -(1 << 63),
                -(1 << 53) - 1,
                -(1 << 53),
                -1,
                0,
                (1 << 53),
                (1 << 53) + 1,
                (1 << 63) - 1,
            ],
        ),
    ],
)
def test_fits_64_bit_samples_preserve_values_beyond_float_exact_range(
    tmp_path, media_runtime_factory, sample_dtype_name, expected_value_array
):
    source_file_path = tmp_path / "wide.fit"
    source_pixel_array = numpy.asarray(expected_value_array, dtype=sample_dtype_name).reshape(2, 4)
    fits.writeto(source_file_path, source_pixel_array)
    media_probe_facts = decoding.probe_media_input(source_file_path, "image").media_probe_facts
    media_conversion_result, converted_payload_bytes = decoding.convert_to_fits(
        source_file_path,
        media_probe_facts=media_probe_facts,
        max_decoded_bytes=source_pixel_array.nbytes,
    )
    assert media_conversion_result.media_probe_facts.sample_data_type == sample_dtype_name
    assert media_conversion_result.media_probe_facts.sample_bit_depth == 64
    with fits.open(BytesIO(converted_payload_bytes)) as fits_hdu_list:
        assert fits_hdu_list[0].data.dtype.name == sample_dtype_name
        numpy.testing.assert_array_equal(fits_hdu_list[0].data, source_pixel_array)

    media_runtime_service, media_operation_runner = media_runtime_factory()
    media_operation_receipt = submit_import_media(
        media_runtime_service,
        media_operation_runner,
        MediaImportInput(
            media_type="image",
            source=build_host_paths(source_file_path),
        ),
    )
    assert media_operation_receipt.operation_status_kind == "completed", media_operation_receipt
    with media_runtime_service.database_transaction_manager.open_read_session() as database_read_session:
        managed_file_record = database_read_session.scalars(select(ManagedFileRecord)).one()
        assert (
            managed_file_record.managed_file_bit_depth,
            managed_file_record.managed_file_sample_type,
        ) == (64, sample_dtype_name)
        stored_file_name = managed_file_record.managed_file_stored_filename
    media_asset_record = media_runtime_service.asset_record_service.read_asset_detail(
        media_operation_receipt.created_unit_results[0].created_asset_identifier
    )
    stored_product_path = (
        media_runtime_service.managed_media_paths.resolve_asset_directory(
            "image",
            media_asset_record.asset_display_name,
        )
        / stored_file_name
    )
    with fits.open(stored_product_path) as fits_hdu_list:
        assert fits_hdu_list[0].data.dtype.name == sample_dtype_name
        numpy.testing.assert_array_equal(fits_hdu_list[0].data, source_pixel_array)


@pytest.mark.parametrize(
    "source_file_name", ["1230.cr2", "4659.cr3", "5227.nef", "1582.arw", "2726.raf", "7317.dng", "1116.x3f", "7795.mrw", "2680.erf"]
)
def test_camera_raw_import(source_file_name, media_runtime_factory):
    if not (test_directory_path := os.getenv("ASTROPHOTO_RAW_SAMPLES")):
        pytest.skip("Camera samples are opt-in")
    source_file_path = Path(test_directory_path) / source_file_name
    if not source_file_path.is_file():
        pytest.skip("Optional CC0 camera sample missing (see docs/testing.md)")
    with rawpy.imread(str(source_file_path)) as camera_raw_reader:
        expected_pixel_array = camera_raw_reader.raw_image_visible.copy()
    media_probe_facts = decoding.probe_media_input(source_file_path, "image").media_probe_facts
    if source_file_name == "1116.x3f":
        assert expected_pixel_array.ndim == 3
        with pytest.raises(decoding.MediaDecodeError, match="raw_layout_unsupported"):
            decoding.convert_to_fits(source_file_path, media_probe_facts=media_probe_facts, max_decoded_bytes=expected_pixel_array.nbytes)
        return
    assert expected_pixel_array.shape == (media_probe_facts.image_height_pixels, media_probe_facts.image_width_pixels)
    media_runtime_service, media_operation_runner = media_runtime_factory()
    media_operation_receipt = submit_import_media(
        media_runtime_service, media_operation_runner, MediaImportInput(media_type="image", source=build_host_paths(source_file_path))
    )
    assert media_operation_receipt.operation_status_kind == "completed", media_operation_receipt
    media_asset_record = media_runtime_service.asset_record_service.read_asset_detail(
        media_operation_receipt.created_unit_results[0].created_asset_identifier
    )
    stored_product_path = (
        media_runtime_service.managed_media_paths.resolve_asset_directory(
            "image",
            media_asset_record.asset_display_name,
        )
        / source_file_path.with_suffix(".fits").name
    )
    numpy.testing.assert_array_equal(fits.getdata(stored_product_path), expected_pixel_array)


def test_synthetic_dng_import_preserves_pixels(tmp_path, media_runtime_factory):
    source_file_path = tmp_path / "sensor.dng"
    source_pixel_array = write_camera_raw_dng(source_file_path)
    uploaded_file_path = tmp_path / "upload"
    uploaded_file_path.write_bytes(source_file_path.read_bytes())
    assert decoding.probe_media_input(uploaded_file_path, "image", original_file_name="sensor.dng").source_file_format == "dng"
    media_runtime_service, media_operation_runner = media_runtime_factory()
    media_operation_receipt = submit_import_media(
        media_runtime_service, media_operation_runner, MediaImportInput(media_type="image", source=build_host_paths(source_file_path))
    )
    assert media_operation_receipt.operation_status_kind == "completed", media_operation_receipt
    stored_product_path = (
        media_runtime_service.managed_media_paths.resolve_asset_directory(
            "image",
            media_runtime_service.asset_record_service.read_asset_detail(
                media_operation_receipt.created_unit_results[0].created_asset_identifier
            ).asset_display_name,
        )
        / "sensor.fits"
    )
    numpy.testing.assert_array_equal(fits.getdata(stored_product_path), source_pixel_array)


def test_fits_and_raw_conversion_from_binary_stream_leaves_caller_handle_open(tmp_path):
    source_fits_path = tmp_path / "streamed.fit"
    source_fits_pixel_array = numpy.arange(12, dtype=numpy.uint16).reshape(3, 4)
    fits.writeto(
        source_fits_path,
        source_fits_pixel_array,
        header=fits.Header({"OBJECT": "remove"}),
    )
    fits_media_probe_facts = decoding.probe_media_input(
        source_fits_path,
        "image",
    ).media_probe_facts
    assert fits_media_probe_facts is not None
    with source_fits_path.open("rb") as source_stream_handle:
        media_conversion_result, converted_payload_bytes = decoding.convert_to_fits(
            source_stream_handle,
            media_probe_facts=fits_media_probe_facts,
            max_decoded_bytes=4096,
        )
        assert not source_stream_handle.closed
        source_stream_handle.seek(0)
        assert source_stream_handle.read() == source_fits_path.read_bytes()
    assert media_conversion_result.media_probe_facts.media_file_size_bytes == len(converted_payload_bytes)
    with fits.open(BytesIO(converted_payload_bytes)) as fits_hdu_list:
        numpy.testing.assert_array_equal(
            fits_hdu_list[0].data,
            source_fits_pixel_array,
        )
        assert "OBJECT" not in fits_hdu_list[0].header

    source_raw_path = tmp_path / "streamed.dng"
    source_raw_pixel_array = write_camera_raw_dng(source_raw_path)
    raw_media_probe_facts = decoding.probe_media_input(
        source_raw_path,
        "image",
    ).media_probe_facts
    assert raw_media_probe_facts is not None
    with source_raw_path.open("rb") as source_stream_handle:
        _, converted_raw_payload_bytes = decoding.convert_to_fits(
            source_stream_handle,
            media_probe_facts=raw_media_probe_facts,
            max_decoded_bytes=source_raw_pixel_array.nbytes,
        )
        assert not source_stream_handle.closed
        source_stream_handle.seek(0)
        assert source_stream_handle.read() == source_raw_path.read_bytes()
    numpy.testing.assert_array_equal(
        fits.getdata(BytesIO(converted_raw_payload_bytes)),
        source_raw_pixel_array,
    )


def test_fits_nonstandard_scaling_and_blank_keep_raw_samples(tmp_path, media_runtime_factory):
    source_file_path = tmp_path / "scaled.fit"
    source_pixel_array = numpy.array([-32768, -2, 0, 1, 42, 32767], dtype=numpy.int16).reshape(2, 3)
    fits_hdu_record = fits.PrimaryHDU(source_pixel_array)
    fits_hdu_record.header["BSCALE"] = 0.5
    fits_hdu_record.header["BZERO"] = 100.0
    fits_hdu_record.header["BLANK"] = 0
    fits_hdu_record.writeto(source_file_path)
    media_runtime_service, media_operation_runner = media_runtime_factory()

    media_operation_receipt = submit_import_media(
        media_runtime_service, media_operation_runner, MediaImportInput(media_type="image", source=build_host_paths(source_file_path))
    )

    assert media_operation_receipt.operation_status_kind == "completed", media_operation_receipt
    with media_runtime_service.database_transaction_manager.open_read_session() as database_read_session:
        managed_file_record = database_read_session.scalars(select(ManagedFileRecord)).one()
        assert (
            managed_file_record.managed_file_format,
            managed_file_record.managed_file_bit_depth,
            managed_file_record.managed_file_sample_type,
        ) == ("fits", 16, "int16")
        stored_file_name = managed_file_record.managed_file_stored_filename
    media_asset_record = media_runtime_service.asset_record_service.read_asset_detail(
        media_operation_receipt.created_unit_results[0].created_asset_identifier
    )
    stored_product_path = (
        media_runtime_service.managed_media_paths.resolve_asset_directory(
            "image", media_asset_record.asset_display_name
        )
        / stored_file_name
    )
    with fits.open(stored_product_path) as fits_hdu_list:
        assert numpy.array_equal(fits_hdu_list[0].data, source_pixel_array)
        assert not {"BSCALE", "BZERO", "BLANK"} & set(fits_hdu_list[0].header)


def test_tiff_float16_is_stored_as_float32(tmp_path, media_runtime_factory):
    source_file_path = tmp_path / "float16.tif"
    source_pixel_array = numpy.array(
        [0.0, numpy.finfo(numpy.float16).smallest_subnormal, 1.5, 65504.0, numpy.inf, -numpy.inf, numpy.nan],
        dtype=numpy.float16,
    ).reshape(1, 7)
    tifffile.imwrite(source_file_path, source_pixel_array, photometric="minisblack")
    media_runtime_service, media_operation_runner = media_runtime_factory()

    media_operation_receipt = submit_import_media(
        media_runtime_service, media_operation_runner, MediaImportInput(media_type="image", source=build_host_paths(source_file_path))
    )

    assert media_operation_receipt.operation_status_kind == "completed", media_operation_receipt
    with media_runtime_service.database_transaction_manager.open_read_session() as database_read_session:
        managed_file_record = database_read_session.scalars(select(ManagedFileRecord)).one()
        assert (
            managed_file_record.managed_file_format,
            managed_file_record.managed_file_bit_depth,
            managed_file_record.managed_file_sample_type,
        ) == ("fits", 32, "float32")
        stored_file_name = managed_file_record.managed_file_stored_filename
    media_asset_record = media_runtime_service.asset_record_service.read_asset_detail(
        media_operation_receipt.created_unit_results[0].created_asset_identifier
    )
    stored_product_path = (
        media_runtime_service.managed_media_paths.resolve_asset_directory(
            "image", media_asset_record.asset_display_name
        )
        / stored_file_name
    )
    with fits.open(stored_product_path) as fits_hdu_list:
        actual_pixel_array = fits_hdu_list[0].data
        assert actual_pixel_array.dtype.name == "float32"
        numpy.testing.assert_array_equal(actual_pixel_array, source_pixel_array.astype(numpy.float32))


def test_tiff_palette_is_stored_as_uint16_rgb(tmp_path, media_runtime_factory):
    source_file_path = tmp_path / "palette.tif"
    pixel_index_grid = numpy.array([[0, 1], [2, 3]], dtype=numpy.uint8)
    palette_color_map = numpy.zeros((3, 256), dtype=numpy.uint16)
    for palette_entry_index, header_card_value in enumerate((0x1234, 0x1235, 0x1236, 0x1237)):
        palette_color_map[:, palette_entry_index] = [
            header_card_value,
            header_card_value + 0x100,
            header_card_value + 0x200,
        ]
    tifffile.imwrite(source_file_path, pixel_index_grid, photometric="palette", colormap=palette_color_map)
    media_runtime_service, media_operation_runner = media_runtime_factory()

    media_operation_receipt = submit_import_media(
        media_runtime_service, media_operation_runner, MediaImportInput(media_type="image", source=build_host_paths(source_file_path))
    )

    assert media_operation_receipt.operation_status_kind == "completed", media_operation_receipt
    with media_runtime_service.database_transaction_manager.open_read_session() as database_read_session:
        managed_file_record = database_read_session.scalars(select(ManagedFileRecord)).one()
        assert (
            managed_file_record.image_channel_count,
            managed_file_record.managed_file_bit_depth,
            managed_file_record.managed_file_sample_type,
        ) == (3, 16, "uint16")
        stored_file_name = managed_file_record.managed_file_stored_filename
    media_asset_record = media_runtime_service.asset_record_service.read_asset_detail(
        media_operation_receipt.created_unit_results[0].created_asset_identifier
    )
    stored_product_path = (
        media_runtime_service.managed_media_paths.resolve_asset_directory(
            "image", media_asset_record.asset_display_name
        )
        / stored_file_name
    )
    with fits.open(stored_product_path) as fits_hdu_list:
        numpy.testing.assert_array_equal(fits_hdu_list[0].data, palette_color_map[:, pixel_index_grid])


def test_16_bit_rgb_png_is_stored_as_uint16(tmp_path, media_runtime_factory):
    source_file_path = tmp_path / "rgb16.png"
    source_pixel_array = numpy.array(
        [[[0x1234, 0x2345, 0x3456], [0x1235, 0x2346, 0x3457]]],
        dtype=numpy.uint16,
    )

    write_sixteen_bit_png(source_file_path, 2, source_pixel_array)
    media_runtime_service, media_operation_runner = media_runtime_factory()

    media_operation_receipt = submit_import_media(
        media_runtime_service, media_operation_runner, MediaImportInput(media_type="image", source=build_host_paths(source_file_path))
    )

    assert media_operation_receipt.operation_status_kind == "completed", media_operation_receipt
    with media_runtime_service.database_transaction_manager.open_read_session() as database_read_session:
        managed_file_record = database_read_session.scalars(select(ManagedFileRecord)).one()
        assert (
            managed_file_record.image_channel_count,
            managed_file_record.managed_file_bit_depth,
            managed_file_record.managed_file_sample_type,
        ) == (3, 16, "uint16")
        stored_file_name = managed_file_record.managed_file_stored_filename
    media_asset_record = media_runtime_service.asset_record_service.read_asset_detail(
        media_operation_receipt.created_unit_results[0].created_asset_identifier
    )
    stored_product_path = (
        media_runtime_service.managed_media_paths.resolve_asset_directory(
            "image", media_asset_record.asset_display_name
        )
        / stored_file_name
    )
    with fits.open(stored_product_path) as fits_hdu_list:
        numpy.testing.assert_array_equal(fits_hdu_list[0].data, numpy.moveaxis(source_pixel_array, -1, 0))


def create_fits_input_paths(test_directory_path):
    """Create four small FITS inputs for sequence and budget scenarios.

    Args:
        test_directory_path: Temporary directory receiving the FITS files.
    """
    source_file_paths = []
    for input_frame_index in range(4):
        media_file_path = test_directory_path / f"{input_frame_index}.fit"
        fits.writeto(
            media_file_path,
            numpy.full((5, 7), input_frame_index, dtype="uint16"),
            header=fits.Header({"OBJECT": "strip"}),
        )
        source_file_paths.append(media_file_path)
    return source_file_paths


def test_apng_concurrency_respects_frame_budget(tmp_path, media_runtime_factory, monkeypatch):
    video_frame_arrays = numpy.random.default_rng(42).integers(0, 65536, (16, 8, 8, 3), dtype=numpy.uint16)
    source_file_paths = [tmp_path / f"{i}.png" for i in range(4)]
    for media_file_path in source_file_paths:
        media_file_path.write_bytes(imagecodecs.apng_encode(video_frame_arrays))
    media_runtime_settings = RuntimeMediaSettings(conversion_workers=4, conversion_memory_bytes=2 * 4 * video_frame_arrays[0].nbytes)
    media_runtime_service, media_operation_runner = media_runtime_factory(media_runtime_settings)
    decode_animation_frame = imagecodecs.apng_decode
    frame_conversion_barrier = Barrier(2, timeout=5)
    mapped_file_handles = []

    def record_mapped_animation_frame(mapped_apng_bytes, **animation_frame_options):
        """Record active mmap handles and decode one animation frame.

        Args:
            mapped_apng_bytes: Read-only mmap containing encoded APNG bytes.
            animation_frame_options: Keyword arguments forwarded to imagecodecs.
        """
        mapped_file_handles.append(mapped_apng_bytes)
        frame_conversion_barrier.wait()
        assert sum(not file_mapping_handle.closed for file_mapping_handle in mapped_file_handles) <= 2
        return decode_animation_frame(
            mapped_apng_bytes,
            **animation_frame_options,
        )

    monkeypatch.setattr(
        imagecodecs,
        "apng_decode",
        record_mapped_animation_frame,
    )
    media_operation_receipt = submit_import_media(
        media_runtime_service, media_operation_runner, MediaImportInput(media_type="image", source=build_host_paths(*source_file_paths))
    )
    assert media_operation_receipt.created_asset_count == len(source_file_paths)
    assert len(mapped_file_handles) == len(source_file_paths) and all(
        file_mapping_handle.closed for file_mapping_handle in mapped_file_handles
    )


def test_budget_limits_single_and_combined_images(tmp_path, media_runtime_factory, monkeypatch):
    from threading import current_thread

    source_file_paths = create_fits_input_paths(tmp_path)
    media_import_request = MediaImportInput(
        media_type="sequence",
        source=build_host_paths(*source_file_paths),
    )
    # A 5x7 uint16 image is 70 bytes. Four buffers per image permit exactly one slot here.
    limited_media_runtime, _ = media_runtime_factory(RuntimeMediaSettings(conversion_memory_bytes=279))
    assert not build_import_preview(limited_media_runtime, media_import_request).is_import_allowed
    media_runtime_service, media_operation_runner = media_runtime_factory(
        RuntimeMediaSettings(
            conversion_workers=4,
            conversion_memory_bytes=280,
        )
    )
    conversion_caller_thread = current_thread()
    original_convert_to_fits = decoding.convert_to_fits

    def convert_on_caller_thread(
        *operation_call_arguments,
        **conversion_keyword_options,
    ):
        """Assert conversion runs on the caller thread before delegating.

        Args:
            operation_call_arguments: Positional arguments forwarded to convert_to_fits.
            conversion_keyword_options: Keyword options forwarded to convert_to_fits.
        """
        assert current_thread() is conversion_caller_thread
        return original_convert_to_fits(
            *operation_call_arguments,
            **conversion_keyword_options,
        )

    monkeypatch.setattr(
        decoding,
        "convert_to_fits",
        convert_on_caller_thread,
    )
    assert (
        submit_import_media(
            media_runtime_service,
            media_operation_runner,
            media_import_request,
        ).operation_status_kind
        == "completed"
    )


@pytest.mark.parametrize("fits_extension_name", ["Thumbnail", "SCI"])
def test_primary_image_only_with_pixinsight_style_extensions(tmp_path, fits_extension_name):
    media_file_path = tmp_path / "multiple.fits"
    source_pixel_array = numpy.arange(24, dtype=numpy.float32).reshape(4, 6)
    primary_fits_hdu = fits.PrimaryHDU(source_pixel_array, header=fits.Header({"CREATOR": "PixInsight"}))
    thumbnail_fits_hdu = fits.ImageHDU(numpy.zeros((3, 2, 3), numpy.uint8), name=fits_extension_name)
    fits.HDUList([primary_fits_hdu, thumbnail_fits_hdu, fits.BinTableHDU()]).writeto(media_file_path, checksum=True)
    original_file_bytes = media_file_path.read_bytes()
    import_preview_plan = decoding.probe_media_input(media_file_path, "image")
    assert import_preview_plan.is_media_supported and not import_preview_plan.probe_warning_codes
    _, converted_payload_bytes = decoding.convert_to_fits(
        media_file_path, media_probe_facts=import_preview_plan.media_probe_facts, max_decoded_bytes=source_pixel_array.nbytes
    )
    with fits.open(BytesIO(converted_payload_bytes)) as fits_hdu_list:
        assert len(fits_hdu_list) == 1
        numpy.testing.assert_array_equal(fits_hdu_list[0].data, source_pixel_array)
    assert media_file_path.read_bytes() == original_file_bytes


@pytest.mark.filterwarnings("error")
def test_stale_checksum_and_broken_extension_do_not_trigger_verification(tmp_path):
    media_file_path = tmp_path / "stale.fits"
    source_pixel_array = numpy.arange(15, dtype=numpy.uint8).reshape(3, 5)
    fits.writeto(media_file_path, source_pixel_array, checksum=True)
    raw_media_bytes = bytearray(media_file_path.read_bytes())
    raw_media_bytes[2880] = source_pixel_array[0, 0] = 42
    media_file_path.write_bytes(raw_media_bytes + b"XTENSION" + bytes(2872))
    import_preview_plan = decoding.probe_media_input(media_file_path, "image")
    assert import_preview_plan.is_media_supported
    _, converted_payload_bytes = decoding.convert_to_fits(
        media_file_path, media_probe_facts=import_preview_plan.media_probe_facts, max_decoded_bytes=source_pixel_array.nbytes
    )
    numpy.testing.assert_array_equal(fits.getdata(BytesIO(converted_payload_bytes)), source_pixel_array)


def test_empty_primary_is_not_replaced_by_extension(tmp_path):
    media_file_path = tmp_path / "empty.fits"
    fits.HDUList([fits.PrimaryHDU(), fits.ImageHDU(numpy.ones((4, 6), numpy.uint8))]).writeto(media_file_path)
    assert decoding.probe_media_input(media_file_path, "image").probe_blocker_codes == ("fits_primary_image_missing",)


@pytest.mark.parametrize("media_filename_suffix", ["bmp", "webp"])
def test_lossless_simple_raster(tmp_path, media_filename_suffix):
    from PIL import Image

    source_file_path = tmp_path / f"stars.{media_filename_suffix}"
    source_pixel_array = numpy.arange(60, dtype=numpy.uint8).reshape(4, 5, 3)
    Image.fromarray(source_pixel_array).save(source_file_path, lossless=True)
    import_preview_plan = decoding.probe_media_input(source_file_path, "image")
    assert import_preview_plan.is_media_supported
    _, converted_payload_bytes = decoding.convert_to_fits(
        source_file_path,
        media_probe_facts=import_preview_plan.media_probe_facts,
        max_decoded_bytes=1000,
    )
    numpy.testing.assert_array_equal(
        fits.getdata(BytesIO(converted_payload_bytes)),
        numpy.moveaxis(source_pixel_array, -1, 0),
    )


def test_out_of_order_append_and_copy(tmp_path, media_runtime_factory, monkeypatch):
    media_runtime_service, media_operation_runner = media_runtime_factory(RuntimeMediaSettings(conversion_workers=2))
    source_file_paths = create_fits_input_paths(tmp_path)
    original_convert_to_fits = decoding.convert_to_fits
    second_conversion_event = Event()

    def wait_for_conversion_order(media_input_source, **conversion_keyword_options):
        """Force the first conversion to wait until the second starts.

        Args:
            media_input_source: Path or verified stream passed to convert_to_fits.
            conversion_keyword_options: Keyword options forwarded to convert_to_fits.
        """
        media_file_path = media_input_source if isinstance(media_input_source, Path) else Path(media_input_source.name)
        if media_file_path == source_file_paths[0]:
            assert second_conversion_event.wait(5)
        media_conversion_result = original_convert_to_fits(
            media_input_source,
            **conversion_keyword_options,
        )
        if media_file_path == source_file_paths[1]:
            second_conversion_event.set()
        return media_conversion_result

    monkeypatch.setattr(
        decoding,
        "convert_to_fits",
        wait_for_conversion_order,
    )
    media_operation_receipt = submit_import_media(
        media_runtime_service,
        media_operation_runner,
        MediaImportInput(
            media_type="sequence",
            source=build_host_paths(*source_file_paths[:2]),
            name="Frames",
        ),
    )
    assert media_operation_receipt.operation_status_kind == "completed"
    media_item_record = media_runtime_service.asset_record_service.read_asset_detail(
        media_operation_receipt.created_unit_results[0].created_asset_identifier
    )
    appended_import_receipt = submit_import_media(
        media_runtime_service,
        media_operation_runner,
        MediaImportInput(
            media_type="sequence",
            source=build_host_paths(*source_file_paths[2:]),
            append_to=SequenceAppendTarget(
                asset_id=media_item_record.asset_record_identifier,
                expected_version=media_item_record.asset_row_version,
            ),
        ),
        storage_relative_key="more",
    )
    assert appended_import_receipt.operation_status_kind == "completed"
    with media_runtime_service.database_transaction_manager.open_read_session() as database_read_session:
        managed_file_members = [
            (
                managed_file_record.managed_file_id,
                managed_file_record.managed_file_stored_filename,
            )
            for managed_file_record in database_read_session.scalars(
                select(ManagedFileRecord).order_by(ManagedFileRecord.managed_file_position)
            )
        ]
    assert len(managed_file_members) == 4
    test_directory_path = media_runtime_service.managed_media_paths.resolve_asset_directory(
        "sequence",
        media_item_record.asset_display_name,
    )
    for stored_frame_index, (_, source_file_name) in enumerate(managed_file_members):
        assert numpy.all(fits.getdata(test_directory_path / source_file_name) == stored_frame_index)
    updated_asset_record = media_runtime_service.asset_record_service.read_asset_detail(
        media_item_record.asset_record_identifier
    )
    monkeypatch.setattr(
        decoding,
        "convert_to_fits",
        lambda *operation_call_arguments, **conversion_keyword_options: pytest.fail("Unexpected conversion"),
    )
    copied_fits_import_receipt = submit_import_media(
        media_runtime_service,
        media_operation_runner,
        MediaImportInput(
            media_type="image",
            source=SequenceFrameSource(
                kind="sequence_frame",
                asset_id=media_item_record.asset_record_identifier,
                expected_version=updated_asset_record.asset_row_version,
                file_id=managed_file_members[0][0],
            ),
        ),
        storage_relative_key="copy",
    )
    assert copied_fits_import_receipt.operation_status_kind == "completed"


@pytest.mark.parametrize(
    "should_cancel_operation,media_format_kind,expected_import_status",
    [
        (True, "sequence", "cancelled"),
        (False, "sequence", "failed"),
        (False, "image", "partial"),
    ],
)
def test_import_interruption_preserves_partial_commits(
    tmp_path,
    media_runtime_factory,
    monkeypatch,
    should_cancel_operation,
    media_format_kind,
    expected_import_status,
):
    media_runtime_service, media_operation_runner = media_runtime_factory()
    source_file_paths = create_fits_input_paths(tmp_path)
    operation_control_state = MediaOperationControlState(Event(), Event())
    original_convert_to_fits = decoding.convert_to_fits

    def wrap_media_conversion(media_input_source, **conversion_keyword_options):
        """Inject cancellation or failure on the first conversion call.

        Args:
            media_input_source: Path or verified stream passed to convert_to_fits.
            conversion_keyword_options: Keyword options forwarded to convert_to_fits.
        """
        media_file_path = media_input_source if isinstance(media_input_source, Path) else Path(media_input_source.name)
        if media_file_path == source_file_paths[0]:
            if should_cancel_operation:
                operation_control_state.operation_cancel_event.set()
            else:
                raise ValueError("Conversion interrupted")
        return original_convert_to_fits(
            media_input_source,
            **conversion_keyword_options,
        )

    monkeypatch.setattr(
        decoding,
        "convert_to_fits",
        wrap_media_conversion,
    )
    media_operation_receipt = submit_import_media(
        media_runtime_service,
        media_operation_runner,
        MediaImportInput(
            media_type=media_format_kind,
            source=build_host_paths(*source_file_paths),
        ),
        operation_control_state=operation_control_state,
    )
    assert media_operation_receipt.operation_status_kind == expected_import_status
    assert media_operation_receipt.created_asset_count == (3 if media_format_kind == "image" else 0)
    assert (
        len(list(media_runtime_service.managed_media_paths.library_storage_root.rglob("*.fits")))
        == media_operation_receipt.created_asset_count
    )


@pytest.mark.parametrize(
    "sample_dtype_name", ["uint8", "int8", "int16", "uint16", "int32", "uint32", "int64", "uint64", "float32", "float64"]
)
def test_clean_fits_copy_preserves_exact_bytes_and_uses_fits_suffix(media_runtime_factory, tmp_path, monkeypatch, sample_dtype_name):
    media_runtime_service, media_operation_runner = media_runtime_factory()
    media_file_path = tmp_path / "clean.fit"
    source_pixel_array = numpy.arange(15, dtype=sample_dtype_name).reshape(3, 5)
    fits.writeto(media_file_path, source_pixel_array)
    assert decoding.probe_media_input(media_file_path, "image").can_copy_fits
    monkeypatch.setattr(
        decoding,
        "convert_to_fits",
        lambda *operation_call_arguments, **conversion_keyword_options: pytest.fail("Clean FITS was encoded"),
    )
    media_operation_receipt = submit_import_media(
        media_runtime_service,
        media_operation_runner,
        MediaImportInput(
            media_type="image",
            source=build_host_paths(media_file_path),
        ),
    )
    assert media_operation_receipt.operation_status_kind == "completed"
    stored_product_path = media_runtime_service.managed_media_paths.resolve_asset_directory("image", "clean") / "clean.fits"
    assert stored_product_path.read_bytes() == media_file_path.read_bytes() and not stored_product_path.samefile(media_file_path)
    with media_runtime_service.database_transaction_manager.open_read_session() as database_read_session:
        assert database_read_session.scalar(select(ManagedFileRecord)).managed_file_conversion["conversion_method"] == "copy"


@pytest.mark.parametrize(
    "header_card_field,header_card_value", [("OBJECT", "remove"), ("BLANK", 1), ("BSCALE", 2), ("BZERO", 7), ("BAYERPAT", "RGGB")]
)
def test_fits_with_nonstructural_cards_or_scaling_requires_conversion(tmp_path, header_card_field, header_card_value):
    media_file_path = tmp_path / "metadata.fit"
    fits_hdu_record = fits.PrimaryHDU(numpy.ones((3, 7), dtype=numpy.int16))
    fits_hdu_record.header[header_card_field] = header_card_value
    fits_hdu_record.writeto(media_file_path)
    assert not decoding.probe_media_input(media_file_path, "image").can_copy_fits


def test_clean_fits_replacement_is_rejected_without_publishing(media_runtime_factory, tmp_path):
    media_runtime_service, media_operation_runner = media_runtime_factory()
    media_file_path = tmp_path / "clean.fit"
    fits.writeto(media_file_path, numpy.zeros((3, 7), dtype=numpy.uint16))
    import_preview_plan = build_import_preview(
        media_runtime_service, MediaImportInput(media_type="image", source=build_host_paths(media_file_path))
    )
    assert import_preview_plan.import_plan_item_records[0].planned_action_kind == "copy"
    media_operation_record = commit_import_plan(
        media_runtime_service, import_preview_plan.import_preview_identifier, "replace-before-copy"
    ).media_operation_identifier
    replacement_file_path = tmp_path / "replacement.fit"
    fits.writeto(replacement_file_path, numpy.ones((3, 7), dtype=numpy.uint16))
    replacement_file_path.replace(media_file_path)
    media_operation_runner.media_jobs_by_id[media_operation_record](MediaOperationControlState(Event(), Event()))
    assert read_import_receipt(media_runtime_service, media_operation_record).failed_unit_count == 1
    assert not list(media_runtime_service.managed_media_paths.library_storage_root.rglob("*.fits"))


def test_reselect_clean_fits_keeps_normalized_filename(media_runtime_factory, tmp_path):
    media_runtime_service, _ = media_runtime_factory()
    media_file_path = tmp_path / "frame.fit"
    fits.writeto(media_file_path, numpy.ones((3, 7), dtype=numpy.uint16))
    first_preview_frame = build_import_preview(
        media_runtime_service, MediaImportInput(media_type="image", source=build_host_paths(media_file_path))
    )
    preview_selection_request = {
        "kind": "plan",
        "preview_id": first_preview_frame.import_preview_identifier,
        "indices": [0],
    }
    second_preview_frame = build_import_preview(
        media_runtime_service, MediaImportInput(media_type="image", source=preview_selection_request)
    )
    assert (
        first_preview_frame.import_plan_item_records[0].stored_file_name
        == second_preview_frame.import_plan_item_records[0].stored_file_name
        == "frame.fits"
    )
    assert second_preview_frame.import_plan_item_records[0].planned_action_kind == "copy"


def test_extension_hdu_is_not_copied(tmp_path):
    media_file_path = tmp_path / "extra.fits"
    fits.HDUList([fits.PrimaryHDU(numpy.zeros((2, 2), dtype=numpy.uint16)), fits.ImageHDU()]).writeto(media_file_path)
    assert not decoding.probe_media_input(media_file_path, "image").can_copy_fits


def test_custom_structural_comment_requires_reencoding(media_runtime_factory, tmp_path):
    media_runtime_service, media_operation_runner = media_runtime_factory()
    source_file_path = tmp_path / "private.fit"
    fits_hdu_record = fits.PrimaryHDU(numpy.ones((3, 7), dtype=numpy.int16))
    fits_hdu_record.header.comments["SIMPLE"] = "personal metadata"
    fits_hdu_record.writeto(source_file_path)
    assert not decoding.probe_media_input(source_file_path, "image").can_copy_fits
    media_operation_receipt = submit_import_media(
        media_runtime_service,
        media_operation_runner,
        MediaImportInput(
            media_type="image",
            source=build_host_paths(source_file_path),
        ),
    )
    assert media_operation_receipt.created_asset_count == 1
    assert (
        b"personal metadata"
        not in (media_runtime_service.managed_media_paths.resolve_asset_directory("image", "private") / "private.fits").read_bytes()
    )
