"""ComfyUI file sources and workflow-scoped file aggregation."""

from pathlib import Path
import json
from uuid import NAMESPACE_URL, UUID, uuid5

from comfy_api.latest import io
from comfy_execution.graph_utils import ExecutionBlocker

from ..astrophoto.core.errors import StorageError
from ..astrophoto.storage.manager import source_stat
from ..astrophoto.storage.paths import canonicalize_root, checked_path
from ..astrophoto.storage.aggregation import aggregate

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


def asset_id(value):
    try:
        return str(UUID(value))
    except (AttributeError, TypeError, ValueError):
        return None


class PathSourceNode(ScientificNode, io.ComfyNode):
    """Map a path source definition to the host's widget and output port."""

    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id=cls.__name__, display_name=cls.title, category="AstroPhoto/Data Input",
            description=cls.description,
            inputs=[io.Custom(cls.source_type).Input("source", display_name=cls.source_label)],
            outputs=[cls.path_type.Output(id=cls.port_id, display_name=cls.port_label, tooltip=cls.port_tooltip)],
        )

    @classmethod
    def execute(cls, source):
        path = cls.resolve(cls.storage(), source, asset_id(source))
        return io.NodeOutput(str(path))


class AstroPhotoFileSource(PathSourceNode):
    title = "Import File"
    description = "Provide a host file path from a local file or a registered asset."
    source_type, source_label = "ASTRO_FILE_SOURCE", "File"
    path_type, port_id, port_label = ImagePath, "file_path", "Source · File path"
    port_tooltip = "Path of the selected file."

    @staticmethod
    def resolve(storage, source, identifier):
        path = storage.assets.resolve_asset(identifier) if identifier else checked_path(source)
        if not identifier:
            source_stat(path)
        try:
            with path.open("rb"):
                pass
        except OSError as exc:
            raise StorageError("SOURCE_UNREADABLE", str(path)) from exc
        return path


class AstroPhotoFolderSource(PathSourceNode):
    title = "Import Folder"
    description = "Provide the absolute path of a local folder or a registered subframe group."
    source_type, source_label = "ASTRO_FOLDER_SOURCE", "Folder"
    path_type, port_id, port_label = FolderPath, "folder_path", "Source · Folder path"
    port_tooltip = "Path of the selected folder."

    @staticmethod
    def resolve(storage, source, identifier):
        path = storage.assets.resolve_collection_folder(identifier) if identifier else canonicalize_root(source)
        if not path.is_dir():
            raise StorageError("SOURCE_NOT_FOUND", "Folder not found")
        return path


class AstroPhotoAggregate(ScientificNode, io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="AstroPhotoAggregate", display_name="Collect Files", category="AstroPhoto/Data Input",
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
        storage = cls.storage()
        entries = [value for group in (files or {}, folders or {}) for _, value in
                   sorted(group.items(), key=lambda item: int(''.join(filter(str.isdigit, item[0]))))]
        if any(not isinstance(path, str) or not path for path in entries):
            raise StorageError("INVALID_STORAGE_PATH", "Connect a file or folder path")
        api = ComfyAPISync()

        def checkpoint():
            throw_exception_if_processing_interrupted()
            if storage.closing.is_set():
                raise StorageError("OPERATION_CANCELLED")

        metadata = cls.hidden.extra_pnginfo
        workflow = metadata.get("workflow") if isinstance(metadata, dict) else None
        workflow_id = workflow.get("id") if isinstance(workflow, dict) else None
        owner = astrophoto_result_scope or str(uuid5(NAMESPACE_URL, f"astrophoto:aggregate:{workflow_id}:{cls.hidden.unique_id}"))
        scope = storage.node_results.for_scope(owner)
        with storage.formal_processing, scope.prepare() as temporary:
            work = Path(temporary)
            output = scope.output(work, "folder_path")
            output.parent.mkdir(parents=True, exist_ok=True)
            lease, mapping = aggregate(entries, output.parent, checkpoint, api.execution.set_progress)
            with lease:
                Path(lease.name).rename(output)
                checkpoint()
                scope.publish(work, folders=(output,))
        path = str(scope.output(scope.root, "folder_path"))
        return io.NodeOutput(path, ui={"astrophoto_aggregate_count": [len(mapping)], "astrophoto_paths": [path]})


class AstroPhotoExtractFiles(ScientificNode, io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="AstroPhotoExtractFiles", display_name="Extract Files", category="AstroPhoto/Data Input",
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

        storage = cls.storage()
        folder = canonicalize_root(folder_path)
        try:
            names = json.loads(selection)
        except (TypeError, ValueError) as exc:
            raise StorageError("INVALID_REQUEST", "Select files from the input folder") from exc
        if (not isinstance(names, list) or not names or any(
                not isinstance(name, str) or not name or Path(name).name != name for name in names)
                or len(set(names)) != len(names)):
            raise StorageError("INVALID_REQUEST", "Select files from the input folder")
        entries = [folder / name for name in names]
        if any(not path.is_file() for path in entries):
            raise StorageError("SOURCE_NOT_FOUND", "Selected file not found")
        api = ComfyAPISync()

        def checkpoint():
            throw_exception_if_processing_interrupted()
            if storage.closing.is_set():
                raise StorageError("OPERATION_CANCELLED")

        metadata = cls.hidden.extra_pnginfo
        workflow = metadata.get("workflow") if isinstance(metadata, dict) else None
        workflow_id = workflow.get("id") if isinstance(workflow, dict) else None
        owner = astrophoto_result_scope or str(uuid5(NAMESPACE_URL, f"astrophoto:extract:{workflow_id}:{cls.hidden.unique_id}"))
        scope = storage.node_results.for_scope(owner)
        with storage.formal_processing, scope.prepare() as temporary:
            work = Path(temporary)
            output = scope.output(work, "folder_path")
            output.parent.mkdir(parents=True, exist_ok=True)
            lease, mapping = aggregate(entries, output.parent, checkpoint, api.execution.set_progress)
            with lease:
                Path(lease.name).rename(output)
                checkpoint()
                scope.publish(work, folders=(output,))
        result = scope.output(scope.root, "folder_path")
        file_path = str(result / Path(mapping[0][1]).name) if len(mapping) == 1 else ExecutionBlocker(None)
        ui = {"astrophoto_paths": [file_path if len(mapping) == 1 else None, str(result)]}
        return io.NodeOutput(file_path, str(result), ui=ui)


SOURCE_NODES = (AstroPhotoFileSource, AstroPhotoFolderSource, AstroPhotoAggregate, AstroPhotoExtractFiles)
