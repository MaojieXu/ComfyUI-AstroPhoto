"""Read local RC Astro CLI capabilities using the vendor JSON contract."""

import os
import re
import shutil
import tomllib
from collections.abc import Callable
from functools import cache
from pathlib import Path

from .events import run_program_request

SUPPORTED_PRODUCT_KEYS = ("bxt", "sxt", "nxt")
PROGRAM_FILE_NAME = "rc-astro.exe" if os.name == "nt" else "rc-astro"


def detect_rc_astro_executable() -> Path | None:
    """Locate the PATH or standard installation without scanning user downloads."""
    discovered_program_path = shutil.which(PROGRAM_FILE_NAME)
    if discovered_program_path:
        return Path(discovered_program_path).absolute()
    installation_program_path = Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "RC-Astro" / "CLI" / PROGRAM_FILE_NAME
    return installation_program_path if installation_program_path.is_file() else None


@cache
def _read_host_identifier() -> str:
    """Read the packaged application version from the project manifest."""
    project_manifest_path = Path(__file__).resolve().parents[4] / "pyproject.toml"
    with project_manifest_path.open("rb") as project_manifest_stream:
        return "AstroPhoto-" + tomllib.load(project_manifest_stream)["project"]["version"]


def build_host_arguments(product_discovery_document: dict) -> list[str]:
    """Identify this integration only on supporting schemas.

    Args:
        product_discovery_document: Bare local product summary.
    """
    return ["--host", _read_host_identifier()] if product_discovery_document["schemaVersion"] >= 6 else []


def read_product_catalog(executable_file_path: Path) -> dict:
    """Reject incompatible schemas before interpreting license or device fields.

    Args:
        executable_file_path: Configured local executable.
    """
    product_discovery_document = run_program_request(executable_file_path, (), executable_file_path.parent)
    if (
        type(product_discovery_document.get("schemaVersion")) is not int
        or product_discovery_document["schemaVersion"] < 5
        or not isinstance(product_discovery_document.get("cliVersion"), str)
        or not product_discovery_document["cliVersion"]
        or not isinstance(product_discovery_document.get("devices"), list)
        or not isinstance(product_discovery_document.get("products"), list)
        or not any(
            isinstance(product_status_record, dict) and product_status_record.get("key") in SUPPORTED_PRODUCT_KEYS
            for product_status_record in product_discovery_document["products"]
        )
    ):
        raise ValueError("Incompatible RC Astro CLI schema")
    return product_discovery_document


def resolve_compute_devices(product_discovery_document: dict) -> dict[int, dict]:
    """Keep device settings stable when the vendor changes enumeration order.

    Args:
        product_discovery_document: Local discovery result.
    """
    devices_by_index = {}
    for compute_device_record in product_discovery_document["devices"]:
        compute_device_identifier = compute_device_record["id"]
        if compute_device_identifier in ("auto", "cpu", "gpu"):
            device_selection_index = ("auto", "cpu", "gpu").index(compute_device_identifier)
        elif re.fullmatch("gpu[0-9]+", compute_device_identifier):
            device_selection_index = int(compute_device_identifier[3:]) + 3
        else:
            continue
        devices_by_index[device_selection_index] = compute_device_record
    return devices_by_index


def validate_rc_astro_executable(candidate_executable_path: Path) -> tuple[str, str | None]:
    """Validate the local program independently of purchased products.

    Args:
        candidate_executable_path: Selected executable, never a shell command.
    """
    try:
        if not candidate_executable_path.is_file():
            return "not_found", None
        if (
            not candidate_executable_path.is_absolute()
            or candidate_executable_path.name.casefold() != PROGRAM_FILE_NAME
            or candidate_executable_path.is_symlink()
            or (os.name == "nt" and len(candidate_executable_path.resolve().drive) != 2)
        ):
            return "invalid", None
        return "ready", read_product_catalog(candidate_executable_path)["cliVersion"]
    except (ValueError, RuntimeError, OSError):
        return "invalid", None


def run_product_action(
    executable_file_path: Path, product_action_name: str, activation_code_text: str | None, progress_update_callback: Callable[[dict], None]
) -> dict:
    """Limit management to the local account and vendor model downloads.

    Args:
        executable_file_path: Saved program, never a path from the action payload.
        product_action_name: Requested management operation.
        activation_code_text: Transient user code, never returned in diagnostics.
        progress_update_callback: Receives only model byte counters.
    """
    product_discovery_document = read_product_catalog(executable_file_path)
    if product_action_name != "inspect":
        if product_action_name == "activate" and activation_code_text:
            if not re.fullmatch("[a-zA-Z]{8}", activation_code_text):
                raise ValueError("Invalid activation code")
            product_action_arguments = ["license", activation_code_text]
        elif product_action_name == "download":
            product_action_arguments = ["download-models"]
        else:
            raise ValueError("Unknown RC Astro action")
        run_program_request(
            executable_file_path,
            [*product_action_arguments, *build_host_arguments(product_discovery_document)],
            executable_file_path.parent,
            operation_timeout_seconds=1800,
            event_received_callback=progress_update_callback,
        )
        product_discovery_document = read_product_catalog(executable_file_path)
    return {
        "devices": [
            {"index": device_selection_index, "name": compute_device_record.get("name") or compute_device_record["id"].upper()}
            for device_selection_index, compute_device_record in resolve_compute_devices(product_discovery_document).items()
        ],
        "products": [
            {
                "name": product_status_record["displayName"],
                "status": product_status_record["license"]["status"],
                "days": product_status_record["license"].get("daysLeft"),
                "versions": product_status_record.get("mlVersions", []) if product_status_record["license"]["valid"] else [],
            }
            for product_status_record in product_discovery_document["products"]
            if product_status_record["key"] in SUPPORTED_PRODUCT_KEYS
        ],
    }
