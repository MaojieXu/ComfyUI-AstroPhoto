"""Shared AstroPhoto V3 adapter for Siril business nodes."""

from comfy_api.latest import io
from comfy_execution.graph_utils import ExecutionBlocker

from ...astrophoto.workflow.execution.inputs import result_scope as execution_scope
from ..node_components.scientific import FolderPath, ImagePath, ScientificNode
from ._dependencies import errors

StorageError = errors.StorageError

__all__ = ["FolderPath", "ImagePath", "SirilNode", "StorageError"]


class SirilNode(ScientificNode, io.ComfyNode):
    @classmethod
    def fingerprint_inputs(cls, **_kwargs):
        # Explicit Queue actions recheck the software, paths and active Workspace.
        return float("nan")

    @classmethod
    def result_scope(cls, value):
        return execution_scope(value, cls.hidden.extra_pnginfo, cls.hidden.unique_id)

    @staticmethod
    def scope_input():
        return io.String.Input("astrophoto_result_scope", default="", optional=True, socketless=True)

    @staticmethod
    def path_output(*paths, ui=None):
        values = [str(path) if path is not None else None for path in paths]
        return io.NodeOutput(*(value if value is not None else ExecutionBlocker(None) for value in values),
                             ui={**(ui or {}), "astrophoto_paths": values})
