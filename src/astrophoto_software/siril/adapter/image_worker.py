"""Fixed Siril-side worker. Executed exclusively by Siril's pyscript command."""

import json
import os
import sys
from multiprocessing.connection import Listener
from time import perf_counter_ns

import sirilpy

REQUEST_PAYLOAD_MAX_BYTES = 1024
SHADOWS_CLIPPING_MINIMUM_VALUE = -10
SHADOWS_CLIPPING_MAXIMUM_VALUE = 10
NORMALIZED_BACKGROUND_MINIMUM_VALUE = 0
NORMALIZED_BACKGROUND_MAXIMUM_VALUE = 1


def run_worker_request(
    connected_siril_interface, worker_request_sequence, image_request_parameters
):
    """Run one ordered load, optional stretch, and TIFF save request in Siril.

    Args:
        connected_siril_interface: Connected Siril Python interface owned by this worker.
        worker_request_sequence: Parent-assigned sequence number expected in the request payload.
        image_request_parameters: Sequence number, clipping value, target background, and link flag.

    Returns:
        Nanosecond timestamps recorded before and after each Siril command stage.

    Raises:
        ValueError: The request sequence or stretch parameters violate the worker protocol.
    """
    (
        request_sequence_number,
        shadows_clipping_value,
        target_background_value,
        is_linked_channels,
    ) = image_request_parameters
    if request_sequence_number != worker_request_sequence:
        raise ValueError("Invalid job")
    if (
        type(is_linked_channels) is not bool
        or not SHADOWS_CLIPPING_MINIMUM_VALUE
        <= shadows_clipping_value
        <= SHADOWS_CLIPPING_MAXIMUM_VALUE
        or (
            target_background_value is not None
            and not NORMALIZED_BACKGROUND_MINIMUM_VALUE
            <= target_background_value
            <= NORMALIZED_BACKGROUND_MAXIMUM_VALUE
        )
    ):
        raise ValueError("Invalid stretch parameters")
    stage_timestamps_ns = [perf_counter_ns()]
    connected_siril_interface.cmd("load", "input.xisf")
    stage_timestamps_ns.append(perf_counter_ns())
    if target_background_value is not None:
        stretch_option_tokens = ["-linked"] if is_linked_channels else []
        connected_siril_interface.cmd(
            "autostretch",
            *stretch_option_tokens,
            repr(shadows_clipping_value),
            repr(target_background_value),
        )
    stage_timestamps_ns.append(perf_counter_ns())
    connected_siril_interface.cmd("savetif32", f"result{worker_request_sequence}")
    stage_timestamps_ns.append(perf_counter_ns())
    return stage_timestamps_ns


def run_worker_server():
    """Serve ordered requests from the bridge for this Siril process."""
    worker_auth_token = sys.argv[1]
    worker_shared_key = bytes.fromhex(os.environ.pop("ASTROPHOTO_WORKER_KEY"))
    connected_siril_interface = sirilpy.SirilInterface()
    connected_siril_interface.connect()
    try:
        if not connected_siril_interface.is_image_loaded():
            raise RuntimeError("Missing initial image")
        with (
            Listener(
                r"\\.\pipe\astro-" + worker_auth_token, authkey=worker_shared_key
            ) as worker_connection_listener,
            worker_connection_listener.accept() as authenticated_worker_pipe,
        ):
            authenticated_worker_pipe.send_bytes(
                json.dumps(
                    [os.getpid(), sys.executable, sys.base_prefix, sirilpy.__file__]
                ).encode()
            )
            worker_request_sequence = 0
            while True:
                image_request_parameters = json.loads(
                    authenticated_worker_pipe.recv_bytes(REQUEST_PAYLOAD_MAX_BYTES)
                )
                worker_request_sequence += 1
                try:
                    stage_timestamps_ns = run_worker_request(
                        connected_siril_interface,
                        worker_request_sequence,
                        image_request_parameters,
                    )
                except Exception as request_processing_error:
                    authenticated_worker_pipe.send_bytes(
                        json.dumps(
                            [
                                worker_request_sequence,
                                type(request_processing_error).__name__,
                            ]
                        ).encode()
                    )
                    raise
                authenticated_worker_pipe.send_bytes(
                    json.dumps(
                        [worker_request_sequence, stage_timestamps_ns]
                    ).encode()
                )
    finally:
        connected_siril_interface.disconnect()


if __name__ == "__main__":
    run_worker_server()
