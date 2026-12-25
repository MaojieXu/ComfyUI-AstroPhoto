"""Check image-bridge input reuse, TIFF output mapping lifetime, and type rejection."""

import gc

import numpy
import pytest
import tifffile

from astrophoto_software.siril.adapter.image_bridge import (
    SirilImageExchangeAdapter,
    _map_tiff_output,
)


@pytest.mark.parametrize("channel_plane_count", [1, 3])
def test_reuse_by_publication(tmp_path, channel_plane_count, monkeypatch):
    """Reuse cached XISF input until the publication key changes or the worker closes."""
    xisf_input_file_path = tmp_path / "input.xisf"
    image_exchange_adapter = SirilImageExchangeAdapter()
    source_tensor_pixels = numpy.arange(
        35 * channel_plane_count, dtype=numpy.float32
    ).reshape(1, 5, 7, channel_plane_count)
    source_generation_key = (1, "source", 1, "image")
    assert not image_exchange_adapter._prepare_xisf_image_input(
        xisf_input_file_path, source_tensor_pixels, source_generation_key
    )
    with monkeypatch.context() as patch_context_manager:

        def raise_forbidden_file_access(
            *ignored_positional_arguments, **ignored_keyword_arguments
        ):
            """Fail when cached pixel preparation touches the input file."""
            pytest.fail("Cache hit must not access input file or pixel data")

        patch_context_manager.setattr(
            type(xisf_input_file_path), "open", raise_forbidden_file_access
        )
        patch_context_manager.setattr(
            type(xisf_input_file_path), "stat", raise_forbidden_file_access
        )
        assert image_exchange_adapter._prepare_xisf_image_input(
            xisf_input_file_path, None, source_generation_key
        )
    next_source_pixels = source_tensor_pixels + 10
    updated_generation_key = (1, "source", 2, "image")
    assert not image_exchange_adapter._prepare_xisf_image_input(
        xisf_input_file_path, next_source_pixels, updated_generation_key
    )
    numpy.testing.assert_array_equal(
        numpy.fromfile(xisf_input_file_path, dtype="<f4", offset=4096),
        next_source_pixels[0].transpose(2, 0, 1).ravel(),
    )
    image_exchange_adapter.close_image_exchange_worker()
    assert not image_exchange_adapter._prepare_xisf_image_input(
        xisf_input_file_path, next_source_pixels, updated_generation_key
    )
    assert not image_exchange_adapter._prepare_xisf_image_input(
        xisf_input_file_path, next_source_pixels, None
    )
    assert not image_exchange_adapter._prepare_xisf_image_input(
        xisf_input_file_path, source_tensor_pixels, None
    )


@pytest.mark.parametrize("channel_plane_count", [1, 3])
def test_mapping_outlives_session(tmp_path, channel_plane_count):
    """Keep mapped TIFF output arrays independent after the session directory is removed."""
    session_directory_path = tmp_path / "session"
    session_directory_path.mkdir()
    source_tensor_pixels = numpy.arange(
        35 * channel_plane_count, dtype=numpy.float32
    ).reshape(1, 5, 7, channel_plane_count)
    mapped_output_arrays = []
    for generated_output_index in range(2):
        result_tiff_file_path = (
            session_directory_path / f"result{generated_output_index}.tif"
        )
        tifffile.imwrite(
            result_tiff_file_path,
            (source_tensor_pixels + generated_output_index).squeeze(),
            photometric="rgb" if channel_plane_count == 3 else "minisblack",
        )
        mapped_output_arrays.append(
            _map_tiff_output(result_tiff_file_path, source_tensor_pixels.shape)
        )
    session_directory_path.rmdir()
    numpy.testing.assert_array_equal(
        mapped_output_arrays[0], source_tensor_pixels
    )
    mapped_output_arrays[1].fill(-3)
    retained_first_output = mapped_output_arrays[0][0]
    mapped_output_arrays.clear()
    numpy.testing.assert_array_equal(
        retained_first_output, source_tensor_pixels[0]
    )
    del retained_first_output
    gc.collect()
    assert list(tmp_path.iterdir()) == []


def test_map_tiff_output_rejects_integer_pixels(tmp_path):
    """Reject integer sample TIFF images when Float32 output mapping is required."""
    integer_tiff_file_path = tmp_path / "bad.tif"
    tifffile.imwrite(integer_tiff_file_path, numpy.zeros((5, 7), numpy.uint16))
    with pytest.raises(ValueError):
        _map_tiff_output(integer_tiff_file_path, (1, 5, 7, 1))
