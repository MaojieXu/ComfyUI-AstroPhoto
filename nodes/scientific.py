"""ComfyUI file sources and workflow-scoped file aggregation."""

from comfy_api.latest import io
from comfy_execution.graph_utils import ExecutionBlocker

from ..astrophoto.core.errors import StorageError
from ..astrophoto.workflow.execution.inputs import (
    collect_files, extract_files, resolve_file, resolve_folder, result_scope,
)

ImagePath = io.Custom("IMAGE_PATH")
FolderPath = io.Custom("FOLDER_PATH")


class ScientificNode:
    runtime = None

    @classmethod
    def storage(cls):
        if cls.runtime is None or cls.runtime.storage is None:
            raise StorageError("STORAGE_UNAVAILABLE")
        if not cls.runtime.trusted_local:
            raise StorageError("UNAUTHORIZED_STORAGE_OPERATION")
        return cls.runtime.storage

    @classmethod
    def fingerprint_inputs(cls, **_inputs):
        # Re-resolve source locations and never reuse prompt-scoped work folders.
        return float("nan")


class PathSourceNode(ScientificNode, io.ComfyNode):
    """Map a path source definition to the host's widget and output port."""

    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id=cls.__name__, display_name=cls.title, category="AstroPhoto/Common Nodes",
            description=cls.description,
            inputs=[io.Custom(cls.source_type).Input("source", display_name=cls.source_label)],
            outputs=[cls.path_type.Output(id=cls.port_id, display_name=cls.port_label, tooltip=cls.port_tooltip)],
        )

    @classmethod
    def execute(cls, source):
        path = cls.resolve(cls.storage(), source)
        return io.NodeOutput(str(path))


class AstroPhotoFileSource(PathSourceNode):
    title = "Import File"
    description = "Provide a host file path from a local file or a registered asset."
    source_type, source_label = "ASTRO_FILE_SOURCE", "File"
    path_type, port_id, port_label = ImagePath, "file_path", "Source · File path"
    port_tooltip = "Path of the selected file."

    resolve = staticmethod(resolve_file)


class AstroPhotoFolderSource(PathSourceNode):
    title = "Import Folder"
    description = "Provide the absolute path of a local folder or a registered subframe group."
    source_type, source_label = "ASTRO_FOLDER_SOURCE", "Folder"
    path_type, port_id, port_label = FolderPath, "folder_path", "Source · Folder path"
    port_tooltip = "Path of the selected folder."

    resolve = staticmethod(resolve_folder)


class AstroPhotoAggregate(ScientificNode, io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="AstroPhotoAggregate", display_name="Collect Files", category="AstroPhoto/Common Nodes",
            description="Copy files and first-level folder contents into one temporary folder. Keep the originals and add suffixes to duplicate file names.",
            inputs=[
                io.Autogrow.Input("files", display_name="Files to collect", template=io.Autogrow.TemplatePrefix(
                    ImagePath.Input("file", display_name="Collect · File path", optional=True), prefix="file", min=1, max=100)),
                io.Autogrow.Input("folders", display_name="Folders to collect", template=io.Autogrow.TemplatePrefix(
                    FolderPath.Input("folder", display_name="Collect · Folder path", optional=True), prefix="folder", min=1, max=100)),
                io.String.Input("astrophoto_result_scope", default="", optional=True, socketless=True),
            ],
            outputs=[FolderPath.Output(id="folder_path", display_name="Collected · Folder path", tooltip="Folder containing the collected files.")],
            hidden=[io.Hidden.unique_id],
            not_idempotent=True, is_output_node=True,
        )

    @classmethod
    def execute(cls, files=None, folders=None, astrophoto_result_scope=""):
        from comfy.model_management import throw_exception_if_processing_interrupted
        from comfy_api.latest import ComfyAPISync
        entries = [value for group in (files or {}, folders or {}) for _, value in
                   sorted(group.items(), key=lambda item: int(''.join(filter(str.isdigit, item[0]))))]
        owner = result_scope(astrophoto_result_scope, "aggregate", cls.hidden.extra_pnginfo, cls.hidden.unique_id)
        directory, count = collect_files(
            cls.storage(), entries, owner, throw_exception_if_processing_interrupted,
            ComfyAPISync().execution.set_progress,
        )
        path = str(directory)
        return io.NodeOutput(path, ui={"astrophoto_aggregate_count": [count], "astrophoto_paths": [path]})


class AstroPhotoExtractFiles(ScientificNode, io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="AstroPhotoExtractFiles", display_name="Extract Files", category="AstroPhoto/Common Nodes",
            description="Select files from a folder and copy them to a result folder.",
            inputs=[FolderPath.Input("folder_path", display_name="Extract from · Folder path"),
                    io.Custom("ASTRO_FILE_SELECTION").Input("selection", display_name="Select files"),
                    io.String.Input("astrophoto_result_scope", default="", optional=True, socketless=True)],
            outputs=[ImagePath.Output(id="file_path", display_name="Extracted · File path", tooltip="Path of the extracted file when exactly one file is selected."),
                     FolderPath.Output(id="folder_path", display_name="Extracted · Folder path", tooltip="Folder containing the selected files.")],
            hidden=[io.Hidden.unique_id], not_idempotent=True, is_output_node=True,
        )

    @classmethod
    def execute(cls, folder_path, selection, astrophoto_result_scope=""):
        from comfy.model_management import throw_exception_if_processing_interrupted
        from comfy_api.latest import ComfyAPISync

        owner = result_scope(astrophoto_result_scope, "extract", cls.hidden.extra_pnginfo, cls.hidden.unique_id)
        directory, single_file = extract_files(
            cls.storage(), folder_path, selection, owner, throw_exception_if_processing_interrupted,
            ComfyAPISync().execution.set_progress,
        )
        file_path = str(single_file) if single_file is not None else None
        return io.NodeOutput(
            file_path if file_path is not None else ExecutionBlocker(None),
            str(directory),
            ui={"astrophoto_paths": [file_path, str(directory)]},
        )


SOURCE_NODES = (AstroPhotoFileSource, AstroPhotoFolderSource, AstroPhotoAggregate, AstroPhotoExtractFiles)
