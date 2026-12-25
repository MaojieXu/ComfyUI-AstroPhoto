"""Exercise a real grayscale primary HDU through one live CLI session."""

import json
import sys
import tempfile
from pathlib import Path

import numpy
from astropy.io import fits

from astrophoto_software.siril.adapter.driver import SirilCommandDriver
from astrophoto_software.siril.adapter.image_bridge import SirilImageExchangeAdapter


def run_image_exchange_benchmark():
    """Measure live Siril exchange calls, cancellation recovery, and reference output."""
    source_image_pixels = fits.getdata(Path(sys.argv[1]), ext=0).astype(
        numpy.float32
    )[None, ..., None]
    original_source_pixels = source_image_pixels.copy()
    first_stretched_pixels = None
    image_exchange_adapter = SirilImageExchangeAdapter()
    try:
        for target_background_value in (None, 0.25, 0.35, 0.25):
            stretched_result_pixels = (
                image_exchange_adapter.run_siril_autostretch_exchange(
                    Path(sys.argv[2]),
                    source_image_pixels,
                    shadows_clipping_value=-2.8,
                    target_background_value=target_background_value,
                    is_linked_channels=True,
                    operation_cancellation_callback=lambda: None,
                    operation_timeout_seconds=25,
                )
            )
            exchange_trace_events = (
                image_exchange_adapter.execution_trace_events
            )
            print(
                json.dumps(
                    dict(
                        exchange_trace_events,
                        bg=target_background_value,
                        elapsed_ms=(
                            exchange_trace_events["end"]
                            - exchange_trace_events["start"]
                        )
                        / 1e6,
                        shape=stretched_result_pixels.shape,
                        median=float(numpy.median(stretched_result_pixels)),
                    )
                ),
                flush=True,
            )
            numpy.testing.assert_array_equal(
                source_image_pixels, original_source_pixels
            )
            if target_background_value is None:
                numpy.testing.assert_array_equal(
                    stretched_result_pixels, source_image_pixels
                )
                worker_host_pid = exchange_trace_events["pid"]
            else:
                assert exchange_trace_events["pid"] == worker_host_pid
                assert not numpy.array_equal(
                    stretched_result_pixels, source_image_pixels
                )
                if first_stretched_pixels is None:
                    first_stretched_pixels = stretched_result_pixels
                elif target_background_value == 0.35:
                    assert not numpy.array_equal(
                        stretched_result_pixels, first_stretched_pixels
                    )
                else:
                    numpy.testing.assert_array_equal(
                        stretched_result_pixels, first_stretched_pixels
                    )

        def raise_interrupting_cancellation():
            """Raise cancellation once the request reaches sequence five."""
            if (
                "send" in image_exchange_adapter.execution_trace_events
                and image_exchange_adapter.worker_request_sequence == 5
            ):
                raise InterruptedError

        try:
            image_exchange_adapter.run_siril_autostretch_exchange(
                Path(sys.argv[2]),
                source_image_pixels,
                shadows_clipping_value=-2.8,
                target_background_value=0.35,
                is_linked_channels=True,
                operation_cancellation_callback=raise_interrupting_cancellation,
            )
        except InterruptedError:
            assert image_exchange_adapter.siril_pipe_session is None
        else:
            raise AssertionError("Expected cancellation")
        retry_result_pixels = (
            image_exchange_adapter.run_siril_autostretch_exchange(
            Path(sys.argv[2]),
            source_image_pixels,
            shadows_clipping_value=-2.8,
            target_background_value=0.25,
            is_linked_channels=True,
            operation_cancellation_callback=lambda: None,
            )
        )
        numpy.testing.assert_array_equal(
            first_stretched_pixels, retry_result_pixels
        )
        print(
            "recovered",
            worker_host_pid,
            image_exchange_adapter.execution_trace_events["pid"],
        )
        image_exchange_adapter.close_image_exchange_worker()
        with tempfile.TemporaryDirectory() as temporary_directory_path:
            reference_fits_file_path = (
                Path(temporary_directory_path) / "reference.fit"
            )
            SirilCommandDriver(Path(sys.argv[2])).run_autostretch_operation(
                Path(sys.argv[1]),
                reference_fits_file_path,
                shadows_clipping_value=-2.8,
                target_background_value=0.25,
                is_linked_channels=True,
                operation_cancellation_callback=lambda: None,
            )
            expected_reference_pixels = fits.getdata(
                reference_fits_file_path, ext=0, memmap=False
            )
            print(
                "reference",
                expected_reference_pixels.shape,
                numpy.max(
                    numpy.abs(
                        expected_reference_pixels
                        - first_stretched_pixels[0, :, :, 0]
                    )
                ),
            )
            numpy.testing.assert_allclose(
                expected_reference_pixels,
                first_stretched_pixels[0, :, :, 0],
                atol=1e-6,
                rtol=1e-6,
            )
    except Exception:
        if image_exchange_adapter.siril_pipe_session:
            print(
                list(
                    image_exchange_adapter.siril_pipe_session._response_line_queue.queue
                )[-12:],
                file=sys.stderr,
            )
        raise
    finally:
        image_exchange_adapter.close_image_exchange_worker()


if __name__ == "__main__":
    run_image_exchange_benchmark()
