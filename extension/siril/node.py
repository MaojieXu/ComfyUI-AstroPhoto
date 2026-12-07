"""Shared AstroPhoto V3 adapter for Siril business nodes."""

from uuid import NAMESPACE_URL, UUID, uuid5

from comfy_api.latest import io
from comfy_execution.graph_utils import ExecutionBlocker

from ._dependencies import errors

StorageError = errors.StorageError
from ...nodes.scientific import FolderPath, ImagePath, ScientificNode

__all__ = ["FolderPath", "ImagePath", "SirilNode", "StorageError"]


class SirilNode(ScientificNode, io.ComfyNode):
    @classmethod
    def fingerprint_inputs(cls, **_kwargs):
        # Explicit Queue actions recheck the software, paths and active Workspace.
        return float("nan")

    @classmethod
    def result_scope(cls, value, operation=""):
        metadata = cls.hidden.extra_pnginfo
        workflow = metadata.get("workflow") if isinstance(metadata, dict) else None
        workflow_id = workflow.get("id") if isinstance(workflow, dict) else None
        prefix = f"{operation}:" if operation else ""
        try:
            return (str(UUID(value)) if value else
                    str(uuid5(NAMESPACE_URL, f"astrophoto:{prefix}{workflow_id}:{cls.hidden.unique_id}")))
        except ValueError as exc:
            raise StorageError("INVALID_REQUEST") from exc

    @staticmethod
    def scope_input():
        return io.String.Input("astrophoto_result_scope", default="", optional=True, socketless=True)

    @staticmethod
    def path_output(*paths, ui=None):
        values = [str(path) if path is not None else None for path in paths]
        return io.NodeOutput(*(value if value is not None else ExecutionBlocker(None) for value in values),
                             ui={**(ui or {}), "astrophoto_paths": values})
