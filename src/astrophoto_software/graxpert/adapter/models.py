"""Inspect user-managed GraXpert model installations without loading ONNX."""

import os
import re
import sys
from collections.abc import Callable
from pathlib import Path

from .discovery import run_graxpert_command

MODEL_DIRECTORY_NAMES = {"background-extraction": "bge-ai-models", "denoising": "denoise-ai-models"}
MODEL_VERSION_PATTERN = re.compile(r"\d+\.\d+\.\d+")


def resolve_model_directory(frame_operation_name: str) -> Path:
    """Locate the per-user directory used by GraXpert appdirs.

    Args:
        frame_operation_name: Native operation with a downloaded model.
    """
    if sys.platform == "win32":
        application_data_path = Path(os.environ["LOCALAPPDATA"]) / "GraXpert" / "GraXpert"
    elif sys.platform == "darwin":
        application_data_path = Path.home() / "Library" / "Application Support" / "GraXpert"
    else:
        application_data_path = Path.home() / ".local" / "share" / "GraXpert"
    return application_data_path / MODEL_DIRECTORY_NAMES[frame_operation_name]


def select_installed_model(frame_operation_name: str) -> tuple[Path | None, bool]:
    """Choose the newest nonempty ONNX file, ignoring legacy TensorFlow folders.

    Args:
        frame_operation_name: Native AI command.
    """
    model_directory_path = resolve_model_directory(frame_operation_name)
    if not model_directory_path.is_dir():
        return None, False
    installed_model_files = {}
    has_version_directory = False
    for version_directory_path in model_directory_path.iterdir():
        if not version_directory_path.is_dir() or not MODEL_VERSION_PATTERN.fullmatch(version_directory_path.name):
            continue
        has_version_directory = True
        model_file_path = version_directory_path / "model.onnx"
        if model_file_path.is_file() and model_file_path.stat().st_size:
            installed_model_files[tuple(map(int, version_directory_path.name.split(".")))] = model_file_path
    return (installed_model_files[max(installed_model_files)] if installed_model_files else None), has_version_directory


def get_model_signature(node_type_identifier: str) -> tuple:
    """Invalidate cached results when the chosen model changes.

    Args:
        node_type_identifier: Registered node type, including batch variants.
    """
    if "AIBackgroundExtraction" in node_type_identifier:
        frame_operation_name = "background-extraction"
    elif "AIDenoising" in node_type_identifier:
        frame_operation_name = "denoising"
    else:
        return ()
    model_file_path, _ = select_installed_model(frame_operation_name)
    if not model_file_path:
        return ("missing",)
    model_file_status = model_file_path.stat()
    return model_file_path.parent.name, model_file_status.st_size, model_file_status.st_mtime_ns


def inspect_graxpert_models(
    executable_file_path: Path, product_action_name: str, activation_code_text: str | None, progress_update_callback: Callable[[dict], None]
) -> dict:
    """Project model state; only explicit refresh queries the remote list.

    Args:
        executable_file_path: Validated application.
        product_action_name: Local inspection or explicit refresh.
        activation_code_text: Unsupported by GraXpert.
        progress_update_callback: No transfers are started.
    """
    if product_action_name not in ("inspect", "refresh") or activation_code_text:
        raise ValueError("GraXpert supports inspection only")
    model_status_records = []
    for frame_operation_name in MODEL_DIRECTORY_NAMES:
        model_file_path, has_version_directory = select_installed_model(frame_operation_name)
        installed_model_version = model_file_path.parent.name if model_file_path else None
        latest_model_version = None
        if product_action_name == "refresh":
            try:
                help_response_text = run_graxpert_command(
                    executable_file_path, ["--command", frame_operation_name, "--help"], executable_file_path.parent
                )
                version_list_match = re.search(r"available remotely:\s*\[([^\]]*)\]", help_response_text)
                if version_list_match:
                    latest_model_version = max(
                        MODEL_VERSION_PATTERN.findall(version_list_match.group(1)),
                        key=lambda model_version_text: tuple(map(int, model_version_text.split("."))),
                        default=None,
                    )
            except (OSError, RuntimeError):
                pass
        if not installed_model_version:
            model_status_name = "invalid" if has_version_directory else "missing"
        elif latest_model_version and tuple(map(int, latest_model_version.split("."))) > tuple(
            map(int, installed_model_version.split("."))
        ):
            model_status_name = "update_available"
        else:
            model_status_name = "ready"
        model_status_records.append(
            {
                "name": frame_operation_name,
                "status": model_status_name,
                "installed": installed_model_version,
                "latest": latest_model_version,
            }
        )
    return {"products": model_status_records}
