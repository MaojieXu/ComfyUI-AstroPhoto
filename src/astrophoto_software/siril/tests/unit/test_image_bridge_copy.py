"""Check image-bridge input reuse, TIFF output mapping lifetime, and type rejection."""

import gc
import json
import runpy
import sys
from pathlib import Path
from unittest.mock import Mock, call

import numpy
import pytest
import tifffile

from astrophoto_software.siril.adapter import image_bridge
from astrophoto_software.siril.adapter.image_bridge import (
    SirilImageExchangeAdapter,
    _map_tiff_output,
)


@pytest.fixture(params=[1, 3], ids=["gray", "rgb"])
def source_bhwc_pixels(request) -> numpy.ndarray:
    """Build a non-square Float32 batch with distinct samples for every channel.

    Args:
        request: Pytest parameter selecting the gray or RGB layout.

    Returns:
        Single image in host batch, row, column and channel order.
    """
    image_channel_count = request.param
    return numpy.arange(5 * 7 * image_channel_count, dtype=numpy.float32).reshape(1, 5, 7, image_channel_count)


def test_reuse_by_publication(tmp_path, source_bhwc_pixels, monkeypatch):
    """Reuse cached XISF input until the publication key changes or the worker closes."""
    xisf_input_file_path = tmp_path / "input.xisf"
    image_exchange_adapter = SirilImageExchangeAdapter()
    source_generation_key = (1, "source", 1, "image")
    assert not image_exchange_adapter._prepare_xisf_image_input(
        xisf_input_file_path, source_bhwc_pixels, source_generation_key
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
    next_source_pixels = source_bhwc_pixels + 10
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
        xisf_input_file_path, source_bhwc_pixels, None
    )


def test_mapping_outlives_session(tmp_path, source_bhwc_pixels):
    """Keep mapped TIFF output arrays independent after the session directory is removed."""
    session_directory_path = tmp_path / "session"
    session_directory_path.mkdir()
    mapped_output_batches = []
    for generated_output_index in range(2):
        result_tiff_file_path = (
            session_directory_path / f"result{generated_output_index}.tif"
        )
        tifffile.imwrite(
            result_tiff_file_path,
            (source_bhwc_pixels + generated_output_index).squeeze(),
            photometric="rgb" if source_bhwc_pixels.shape[-1] == 3 else "minisblack",
        )
        mapped_output_batches.append(
            _map_tiff_output(result_tiff_file_path, source_bhwc_pixels.shape)
        )
    session_directory_path.rmdir()
    numpy.testing.assert_array_equal(mapped_output_batches[0], source_bhwc_pixels)
    numpy.testing.assert_array_equal(mapped_output_batches[1], source_bhwc_pixels + 1)
    mapped_output_batches[1].fill(-3)
    retained_image_pixels = mapped_output_batches[0][0]
    mapped_output_batches.clear()
    numpy.testing.assert_array_equal(retained_image_pixels, source_bhwc_pixels[0])
    del retained_image_pixels
    gc.collect()
    assert list(tmp_path.iterdir()) == []


def test_map_tiff_output_rejects_integer_pixels(tmp_path):
    """Reject integer sample TIFF images when Float32 output mapping is required."""
    integer_tiff_file_path = tmp_path / "bad.tif"
    tifffile.imwrite(integer_tiff_file_path, numpy.zeros((5, 7), numpy.uint16))
    with pytest.raises(ValueError):
        _map_tiff_output(integer_tiff_file_path, (1, 5, 7, 1))


def test_bridge_forwards_ordered_worker_request_without_launching_siril(tmp_path, monkeypatch):
    """Exercise both ends of the default gray image request with a recording CLI."""
    monkeypatch.setitem(sys.modules, "sirilpy", Mock())
    worker_script_path = Path(image_bridge.__file__).with_name("image_worker.py")
    run_worker_request = runpy.run_path(str(worker_script_path))["run_worker_request"]
    siril_interface_mock = Mock()
    siril_executable_path = tmp_path / "siril-cli.exe"
    siril_executable_path.touch()
    worker_workspace_path = tmp_path / "session"
    worker_workspace_path.mkdir()
    expected_result_pixels = numpy.full((5, 7), 0.25, dtype=numpy.float32)
    worker_pipe_mock = Mock()
    worker_session_mock = Mock(workspace_directory_path=worker_workspace_path)
    image_exchange_adapter = SirilImageExchangeAdapter()
    monkeypatch.setattr(image_exchange_adapter, "_start_worker_process", Mock(side_effect=pytest.fail.Exception("Unexpected CLI launch")))
    image_exchange_adapter.siril_pipe_session = worker_session_mock
    image_exchange_adapter.worker_exchange_pipe = worker_pipe_mock
    image_exchange_adapter.worker_request_sequence = 0
    image_exchange_adapter.worker_process_identity = [123, "python", "prefix", "sirilpy"]

    def build_worker_response(response_limit_bytes: int) -> bytes:
        """Drive the worker command builder from the serialized parent request.

        Args:
            response_limit_bytes: Maximum response size passed to the pipe.

        Returns:
            Encoded request number and stage timestamps from the worker.
        """
        (serialized_request_bytes,) = worker_pipe_mock.send_bytes.call_args.args
        request_stage_times_ns = run_worker_request(siril_interface_mock, 1, json.loads(serialized_request_bytes))
        assert len(request_stage_times_ns) == 4
        tifffile.imwrite(worker_workspace_path / "result1.tif", expected_result_pixels)
        encoded_response_bytes = json.dumps([1, request_stage_times_ns]).encode()
        assert len(encoded_response_bytes) <= response_limit_bytes
        return encoded_response_bytes

    worker_pipe_mock.recv_bytes.side_effect = build_worker_response
    try:
        mapped_result_pixels = image_exchange_adapter.run_siril_autostretch_exchange(
            siril_executable_path,
            numpy.zeros((1, 5, 7, 1), dtype=numpy.float32),
            shadows_clipping_value=-2.8,
            target_background_value=0.25,
            is_linked_channels=True,
            operation_cancellation_callback=lambda: None,
        )
    finally:
        image_exchange_adapter.close_image_exchange_worker()
    assert siril_interface_mock.cmd.call_args_list == [
        call("load", "input.xisf"),
        call("autostretch", "-linked", "-2.8", "0.25"),
        call("savetif32", "result1"),
    ]
    worker_pipe_mock.close.assert_called_once_with()
    worker_session_mock.close_pipe_resources.assert_called_once_with()
    numpy.testing.assert_array_equal(mapped_result_pixels, expected_result_pixels[None, :, :, None])
