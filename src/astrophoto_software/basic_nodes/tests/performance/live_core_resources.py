"""Opt-in native prompt regression on a temporary canvas of the daily development host."""

import json
import time
from pathlib import Path
from urllib.request import Request, urlopen

import numpy
from astropy.io import fits

_HOST_REQUEST_TIMEOUT_SECONDS = 15
_MAX_HISTORY_POLL_ATTEMPTS = 180
_HISTORY_POLL_INTERVAL_SECONDS = 0.1


def test_native_core_node_ports_and_trial(tmp_path):
    """Verify resource ports, submit preview and formal prompts, then close the test canvas.

    Args:
        tmp_path: Pytest temporary directory used for source and staged FITS files.
    """
    development_data_root = (
        Path(__file__).resolve().parents[5]
        / ".artifact/dev-home/.astrophoto"
    )
    host_base_url = "http://127.0.0.1:8188"
    api_path_prefix = "/astrophoto/v1"
    http_request_headers = {
        "Sec-Fetch-Site": "same-origin",
        "X-AstroPhoto-Local": "1",
        "Content-Type": "application/json",
    }

    def open_host_http_request(endpoint_url_path, json_request_body=None):
        """Open one request to the local development host.

        Args:
            endpoint_url_path: Host URL path appended to the base URL.
            json_request_body: Optional JSON-serializable request body.

        Returns:
            Open urllib response object used as a context manager.
        """
        encoded_request_body = (
            json.dumps(json_request_body).encode()
            if json_request_body is not None
            else None
        )
        return urlopen(
            Request(
                host_base_url + endpoint_url_path,
                data=encoded_request_body,
                headers=http_request_headers,
            ),
            timeout=_HOST_REQUEST_TIMEOUT_SECONDS,
        )

    def invoke_host_endpoint(endpoint_url_path, json_request_body=None):
        """Invoke the development host endpoint and decode its JSON response.

        Args:
            endpoint_url_path: Host URL path appended to the base URL.
            json_request_body: Optional JSON-serializable request body.

        Returns:
            Decoded JSON response value, or None for an empty response.
        """
        with open_host_http_request(
            endpoint_url_path, json_request_body
        ) as host_http_response:
            return json.loads(
                host_http_response.read() or "null"
            )

    host_status_payload = invoke_host_endpoint(api_path_prefix + "/status")
    expected_instance_identifier = json.loads(
        (development_data_root / "database/identity.json").read_text(
            encoding="utf-8"
        )
    )["instance_id"]
    assert (
        expected_instance_identifier
        == host_status_payload["storage"]["instance_id"]
    )
    http_request_headers.update(
        {
            "X-AstroPhoto-Runtime-ID": host_status_payload["runtime_id"],
            "X-AstroPhoto-Instance-ID": expected_instance_identifier,
        }
    )
    native_resource_node_types = [
        "AstroPhotoFileSource",
        "AstroPhotoFolderSource",
        "AstroPhotoAggregate",
        "AstroPhotoExtractFile",
        "AstroPhotoExtractFiles",
        "AstroPhotoCollectResult",
        "AstroPhotoCollectFolder",
    ]
    node_object_information_by_type = {
        resource_node_type_name: invoke_host_endpoint(
            "/object_info/" + resource_node_type_name
        )[resource_node_type_name]
        for resource_node_type_name in native_resource_node_types
    }
    assert [
        node_object_information_by_type[resource_node_type_name]["output"]
        for resource_node_type_name in native_resource_node_types
    ] == [
        ["IMAGE_PATH"],
        ["FOLDER_PATH"],
        ["FOLDER_PATH"],
        ["IMAGE_PATH"],
        ["FOLDER_PATH"],
        [],
        [],
    ]
    frame_sequence_directory = tmp_path / "sequence"
    frame_sequence_directory.mkdir()
    fits.writeto(
        frame_sequence_directory / "A.fit",
        numpy.full((8, 8), 2, dtype=numpy.int16),
    )
    fits.writeto(
        tmp_path / "A.fit",
        numpy.full((8, 8), 1, dtype=numpy.int16),
    )
    canvas_display_name = "Core Native Contract"
    canvas_cache_directory = (
        development_data_root / "cache" / canvas_display_name
    )
    assert (
        canvas_display_name
        not in invoke_host_endpoint(api_path_prefix + "/cache")["canvases"]
        and not canvas_cache_directory.exists()
    )
    canvas_scope_identifier = invoke_host_endpoint(
        api_path_prefix + "/cache/sync",
        {
            "canvas": canvas_display_name,
            "nodes": [
                {
                    "id": str(node_position_index),
                    "type": resource_node_type_name,
                    "name": resource_node_type_name,
                }
                for (
                    node_position_index,
                    resource_node_type_name,
                ) in enumerate(native_resource_node_types, 1)
            ],
        },
    )["canvas_id"]
    preview_target_node_id = "astrophoto_preview_target"

    def submit_resource_prompt(is_trial_execution):
        """Submit a resource workflow on the temporary canvas.

        Args:
            is_trial_execution: Whether to submit an isolated preview target.

        Returns:
            Prompt outputs returned by the host history endpoint.

        Raises:
            AssertionError: The prompt does not complete within the polling limit.
        """
        hidden_execution_values = {
            "astrophoto_canvas_id": canvas_scope_identifier,
            "astrophoto_preview": is_trial_execution,
        }
        prompt_node_graph = {
            "1": {
                "class_type": native_resource_node_types[0],
                "inputs": {
                    **hidden_execution_values,
                    "source": str(tmp_path / "A.fit"),
                },
            },
            "2": {
                "class_type": native_resource_node_types[1],
                "inputs": {
                    **hidden_execution_values,
                    "source": str(frame_sequence_directory),
                },
            },
            "3": {
                "class_type": native_resource_node_types[2],
                "inputs": {
                    **hidden_execution_values,
                    "files.file0": ["1", 0],
                    "folders.folder0": ["2", 0],
                },
            },
            "5": {
                "class_type": native_resource_node_types[4],
                "inputs": {
                    **hidden_execution_values,
                    "folder_path": ["3", 0],
                    "selection": '["A_2.fit"]',
                },
            },
        }
        if is_trial_execution:
            prompt_node_graph[preview_target_node_id] = {
                "class_type": "AstroPhotoPreviewTarget",
                "inputs": {
                    "image": ["5", 0],
                    "canvas_id": canvas_scope_identifier,
                },
            }
        submitted_prompt_identifier = invoke_host_endpoint(
            "/prompt",
            {
                "prompt": prompt_node_graph,
                "partial_execution_targets": [
                    preview_target_node_id if is_trial_execution else "5"
                ],
            },
        )["prompt_id"]
        for _ in range(_MAX_HISTORY_POLL_ATTEMPTS):
            prompt_history_item = invoke_host_endpoint(
                "/history/" + submitted_prompt_identifier
            ).get(submitted_prompt_identifier)
            if prompt_history_item:
                assert (
                    prompt_history_item["status"]["status_str"]
                    == "success"
                ), prompt_history_item["status"]
                return prompt_history_item["outputs"]
            time.sleep(_HISTORY_POLL_INTERVAL_SECONDS)
        raise AssertionError("The native Core prompt did not finish")

    try:
        preview_prompt_outputs = submit_resource_prompt(True)
        preview_execution_result = preview_prompt_outputs["5"][
            "astrophoto_result"
        ][0]
        assert (
            preview_execution_result["generation"]
            == preview_prompt_outputs[preview_target_node_id][
                "generation"
            ][0]
            and preview_execution_result["kind"] == "preview"
        )
        assert not list(canvas_cache_directory.rglob("*.fit"))
        node_member_reference = {
            "canvas_id": canvas_scope_identifier,
            "node_id": "5",
            "generation": preview_execution_result["generation"],
            "port": "folder_path.0",
        }
        assert invoke_host_endpoint(
            api_path_prefix + "/nodes/members", node_member_reference
        )["names"] == ["A_2.fit"]
        with open_host_http_request(
            api_path_prefix + "/nodes/render",
            {
                "source": node_member_reference,
                "mode": "none",
                "linked": True,
            },
        ) as render_http_response:
            assert (
                render_http_response.headers.get_content_type()
                == "application/octet-stream"
            )
            assert (
                render_http_response.headers["X-AstroPhoto-Width"]
                == render_http_response.headers["X-AstroPhoto-Height"]
                == "8"
            )
            assert render_http_response.headers["X-AstroPhoto-Channels"] == "1"
            assert render_http_response.headers["X-AstroPhoto-Pixel-Format"] == "uint16le"
            assert len(render_http_response.read()) == 8 * 8 * 2
        formal_prompt_outputs = submit_resource_prompt(False)
        assert formal_prompt_outputs["5"]["astrophoto_result"][0]["kind"] == "output"
        published_result_paths = list(
            (
                canvas_cache_directory
                / "AstroPhotoExtractFiles #5"
                / "output"
            ).glob("*/A_2.fit")
        )
        assert len(published_result_paths) == 1
        assert fits.getdata(published_result_paths[0])[0, 0] == 2
    finally:
        invoke_host_endpoint(
            api_path_prefix + "/cache/close",
            {"canvas": canvas_display_name},
        )
        assert not canvas_cache_directory.exists()
