"""Shared ComfyUI port declarations."""

if __package__ == "extension.node_components":
    from astrophoto.workflow.node_definition import Input, LocalizedText, Output, Port
else:
    from ...astrophoto.workflow.node_definition import Input, LocalizedText, Output, Port

__all__ = ["Input", "LocalizedText", "Output", "Port"]
