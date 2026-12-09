"""Shared AstroPhoto modules used by the built-in node declarations.

The package is loaded either as ``<host package>.extension.core`` inside ComfyUI
or as top-level ``extension.core`` by scripts and registration tests. This module
is the only place that resolves the two package roots.
"""

if __package__ == "extension.core":
    from astrophoto.host.node_import import import_source
    from astrophoto.workflow.execution.extract_failures import extract_failure_for_host, extract_stage
    from astrophoto.workflow.execution.inputs import collect_files, extract_files, resolve_file, resolve_folder, result_scope
    from astrophoto.workflow.node_definition import Input, LocalizedText, NodeDefinition, Output, Port, core_failure_for_host
    from astrophoto.workflow.preview.definition import Inspector, Preview
else:
    from ...astrophoto.host.node_import import import_source
    from ...astrophoto.workflow.execution.extract_failures import extract_failure_for_host, extract_stage
    from ...astrophoto.workflow.execution.inputs import collect_files, extract_files, resolve_file, resolve_folder, result_scope
    from ...astrophoto.workflow.node_definition import Input, LocalizedText, NodeDefinition, Output, Port, core_failure_for_host
    from ...astrophoto.workflow.preview.definition import Inspector, Preview

__all__ = [
    "Input", "Inspector", "LocalizedText", "NodeDefinition", "Output", "Port", "Preview",
    "collect_files", "extract_files", "import_source", "resolve_file", "resolve_folder", "result_scope",
    "core_failure_for_host", "extract_failure_for_host", "extract_stage",
]
