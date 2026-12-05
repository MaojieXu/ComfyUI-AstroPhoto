"""Execute Siril geometry against the same FITS inputs used by the crop editor."""

import json
from pathlib import Path

from .._dependencies import errors, fits, paths, locations
from ..node_definition import NodeDefinition
from ..processing import prepare_result, publish_frame, run_script, script_target
from ..session import quote


def crop_frames(folder):
    directory = paths.canonicalize_root(folder)
    if not directory.is_dir():
        raise errors.StorageError("SOURCE_NOT_FOUND")
    if (directory / "drizztmp").exists():
        raise errors.StorageError("INVALID_SIRIL_ARGUMENTS", "Stack Drizzle frames before cropping so their weights are used")
    files = sorted(
        (p for p in directory.iterdir() if p.suffix.lower() in fits.SUFFIXES and p.is_file()), key=lambda p: (p.name.casefold(), p.name)
    )
    if not files:
        raise errors.StorageError("SOURCE_NOT_FOUND", "No FITS frames in the input folder")
    for file in files:
        if paths.checked_path(file).parent != directory:
            raise errors.StorageError("INVALID_STORAGE_PATH")
    return files


def crop_images(runtime, software, image_path, folder_path, scope_id, rectangle, interrupted):
    x, y, width, height = rectangle
    if any(type(value) is not int for value in rectangle) or min(x, y) < 0 or min(width, height) <= 0:
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "Set a crop rectangle with a positive width and height")
    def prepare_frame(source, info, code="SIRIL_FRAME_INVALID"):
        if x + width > info.width or y + height > info.height:
            raise errors.StorageError(code, f"Crop rectangle is outside {source.name} ({info.width} × {info.height})")
        if any(value % info.cfa_period for value in rectangle):
            raise errors.StorageError(code, f"{source.name}: CFA crop coordinates and size must align to {info.cfa_period} pixels")
        return ("mirrorx_single",) if dict(info.metadata).get("ROWORDER", "").strip().upper() == "TOP-DOWN" else ()

    def validate_output(_source, output):
        if (output.width, output.height) != (width, height):
            raise errors.StorageError("SIRIL_FRAME_INVALID", "Siril returned an unexpected crop size")

    args = " ".join(map(str, rectangle))
    if folder_path:
        from ..batch import process_batch

        (result,), report = process_batch(
            runtime, software, folder_path, scope_id, interrupted, f"seqcrop source_ {args} -prefix=cropped_",
            (("folder_result", "cropped_"),), frames=crop_frames(folder_path), prepare_frame=prepare_frame,
            validate_output=validate_output, runner=run_script, sequence_name="source_",
        )
        return result, report

    _, source = locations.resolve_input(runtime, image_path)
    info, _ = fits.inspect_fits(source)
    orientation = ("mirrorx -bottomup",) if prepare_frame(source, info, "INVALID_SIRIL_PARAMETERS") else ()
    cli, checkpoint = script_target(runtime, software, interrupted)
    scope = runtime.node_results.for_scope(scope_id)
    with prepare_result(scope) as directory:
        work = Path(directory)
        result = work / "result.fit"
        run_script(cli, work, work, (f"load {quote(source.as_posix())}", *orientation, f"crop {args}", "save result"),
                   checkpoint, timeout=3600)
        validate_output(info, fits.inspect_fits(result)[0])
        return publish_frame(scope, work, result, checkpoint)


def load_node():
    from comfy_api.latest import io

    from ..commands import COMMANDS
    from ..node import FolderPath, ImagePath, SirilNode

    class SirilCropNode(SirilNode):
        command = COMMANDS["crop"]

        @classmethod
        def define_schema(cls):
            return io.Schema(
                node_id=DEFINITION.node_id,
                display_name=cls.command.title,
                category=cls.command.category,
                search_aliases=cls.command.search_aliases,
                description="Keep a rectangular region of one image or apply the same crop to a folder of FITS frames.",
                inputs=[
                    ImagePath.Input("image_path", display_name="To crop · File path", optional=True),
                    FolderPath.Input("folder_path", display_name="To crop · Folder path", optional=True),
                    io.Custom("ASTRO_CROP_RECT").Input("rectangle", display_name="Crop region",
                                                      tooltip="Choose the region to keep. The same rectangle must fit every input frame."),
                    cls.scope_input(),
                ],
                outputs=[
                    ImagePath.Output(id="image_result", display_name="Cropped · File path", tooltip="Path of the cropped image; available for a file input."),
                    FolderPath.Output(id="folder_result", display_name="Cropped · Folder path", tooltip="Folder containing cropped images; available for a folder input."),
                ],
                hidden=[io.Hidden.unique_id],
                is_output_node=True,
            )

        @classmethod
        def execute(cls, rectangle, image_path="", folder_path="", astrophoto_result_scope=""):
            from comfy.model_management import throw_exception_if_processing_interrupted

            if bool(image_path) == bool(folder_path):
                raise errors.StorageError("INVALID_SIRIL_ARGUMENTS", "Connect exactly one file or folder")
            try:
                region = json.loads(rectangle)
                if not isinstance(region, list) or len(region) != 4:
                    raise ValueError()
            except (ValueError, TypeError) as exc:
                raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "Select a crop region before running") from exc
            owner = cls.result_scope(astrophoto_result_scope, "crop")
            storage = cls.storage()
            with storage.formal_processing:
                result = crop_images(storage, cls.runtime.processing_bundle.software, image_path, folder_path,
                                     owner, region, throw_exception_if_processing_interrupted)
            if folder_path:
                path, report = result
                return cls.path_output(None, path, ui={"astrophoto_batch": [report]})
            return cls.path_output(result, None)

    return SirilCropNode


DEFINITION = NodeDefinition(
    "crop",
    "AstroPhotoSiril_crop",
    {
        "display_name": "裁剪图像",
        "description": "保留单张图像的矩形区域，或用同一区域裁剪一组 FITS 图像。",
        "inputs": {
            "image_path": {"name": "待裁剪 · 文件路径"},
            "folder_path": {"name": "待裁剪 · 文件夹路径"},
            "rectangle": {"name": "裁剪区域", "tooltip": "指定要保留的区域。批量裁剪时，同一选区必须位于每张输入图像内。"},
        },
        "outputs": {"0": {"name": "裁剪结果 · 文件路径", "tooltip": "裁剪后图像的文件路径；输入文件时可用。"}, "1": {"name": "裁剪结果 · 文件夹路径", "tooltip": "包含裁剪后图像的文件夹路径；输入文件夹时可用。"}},
    },
    load_node,
)
