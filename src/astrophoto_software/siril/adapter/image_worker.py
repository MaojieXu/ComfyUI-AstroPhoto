"""Fixed Siril-side worker. Executed exclusively by Siril's pyscript command."""

import json
import os
import sys
from multiprocessing.connection import Listener
from time import perf_counter_ns

import sirilpy

REQUEST_PAYLOAD_MAX_BYTES = 128 * 1024


def run_worker_request(
    connected_siril_interface, expected_request_number: int, image_request_parameters: list
) -> list[int]:
    """Run one ordered load, node operations, and FITS save request in Siril.

    Args:
        connected_siril_interface: Connected Siril Python interface owned by this worker.
        expected_request_number: Next number in the worker's ordered exchange.
        image_request_parameters: Sequence number and trusted node command tokens.

    Returns:
        Nanosecond timestamps recorded before and after each Siril command stage.

    Raises:
        ValueError: The request sequence violates the worker protocol.
    """
    request_sequence_number, frame_operation_commands, is_file_operation, exchange_directory_path = image_request_parameters
    if exchange_directory_path and any(unsafe_path_character in exchange_directory_path for unsafe_path_character in ('"', '\n', '\r', '\x00')):
        raise ValueError("Invalid exchange path")
    if request_sequence_number != expected_request_number:
        raise ValueError("Invalid job")
    stage_timestamps_ns = [perf_counter_ns()]
    result_file_name = f"result{expected_request_number}.fit"
    if is_file_operation:
        (file_command_tokens,) = frame_operation_commands
        stage_timestamps_ns.append(perf_counter_ns())
        if exchange_directory_path:
            connected_siril_interface.cmd(file_command_tokens[0],
                *(f'"{exchange_directory_path}/{input_file_name}"' for input_file_name in file_command_tokens[1:]),
                f'"-out={exchange_directory_path}/{result_file_name}"')
        else:
            connected_siril_interface.cmd(*file_command_tokens, f"-out={result_file_name}")
        stage_timestamps_ns.append(perf_counter_ns())
    else:
        connected_siril_interface.cmd("load", f'"{exchange_directory_path}/input.fit"' if exchange_directory_path else "input.fit")
        stage_timestamps_ns.append(perf_counter_ns())
        for frame_command_tokens in frame_operation_commands:
            connected_siril_interface.cmd(*frame_command_tokens)
        stage_timestamps_ns.append(perf_counter_ns())
        connected_siril_interface.cmd("save", f'"{exchange_directory_path}/{result_file_name}"' if exchange_directory_path else result_file_name)
    stage_timestamps_ns.append(perf_counter_ns())
    if not is_file_operation or connected_siril_interface.is_image_loaded():
        connected_siril_interface.cmd("close")
    return stage_timestamps_ns


def run_worker_server() -> None:
    """Serve ordered requests from the bridge for this Siril process."""
    worker_pipe_nonce = sys.argv[1]
    worker_authentication_key = bytes.fromhex(os.environ.pop("ASTROPHOTO_WORKER_KEY"))
    connected_siril_interface = sirilpy.SirilInterface()
    connected_siril_interface.connect()
    try:
        if not connected_siril_interface.is_image_loaded():
            raise RuntimeError("Missing initial image")
        with (
            Listener(
                r"\\.\pipe\astro-" + worker_pipe_nonce, authkey=worker_authentication_key
            ) as worker_connection_listener,
            worker_connection_listener.accept() as authenticated_worker_pipe,
        ):
            authenticated_worker_pipe.send_bytes(
                json.dumps(
                    [os.getpid(), sys.executable, sys.base_prefix, sirilpy.__file__]
                ).encode()
            )
            expected_request_number = 0
            while True:
                image_request_parameters = json.loads(
                    authenticated_worker_pipe.recv_bytes(REQUEST_PAYLOAD_MAX_BYTES)
                )
                expected_request_number += 1
                try:
                    stage_timestamps_ns = run_worker_request(
                        connected_siril_interface,
                        expected_request_number,
                        image_request_parameters,
                    )
                except Exception as request_processing_error:
                    authenticated_worker_pipe.send_bytes(
                        json.dumps(
                            [
                                expected_request_number,
                                type(request_processing_error).__name__,
                            ]
                        ).encode()
                    )
                    raise
                authenticated_worker_pipe.send_bytes(
                    json.dumps(
                        [expected_request_number, stage_timestamps_ns]
                    ).encode()
                )
    finally:
        connected_siril_interface.disconnect()


if __name__ == "__main__":
    run_worker_server()
