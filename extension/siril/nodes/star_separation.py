"""Run configured StarNet via Siril for one image or a native sequence."""

from pathlib import Path

from .._dependencies import errors, fits as frame_io, locations
from .auto_ghs import check_finite_image
from .cropping import crop_frames
from ..node_definition import NodeDefinition
from ..processing import check_output, prepare_result, run_script, script_target
from ..session import Step, _plugin_settings, quote


DESCRIPTION = "Separate stars from one image or a sequence using a configured StarNet installation."
DESCRIPTION_ZH = "使用已配置的 StarNet 从单张图像或一组图像中分离星点。"
HELP = {
    "stretch": "Control whether Siril pre-stretches a linear image for StarNet.\n\nOn: use for linear data; Siril approximately reverses the stretch on the results.\nOff: use for an already stretched image.\n\nThis process is not guaranteed to be lossless.",
    "upscale": "Control whether Siril temporarily doubles image dimensions before StarNet.\n\nOn: may improve removal of very small stars, with more computation and memory use.\nOff: process at the original input size.\n\nThe result is restored to the original dimensions.",
    "starmask": "Control whether a separate star image is produced.\n\nOn: output a star image alongside the starless image.\nOff: only output the starless image; the star image output is unavailable.\n\nSiril generates the star image with a descreen operation; it is not guaranteed to be an exact inverse.",
    "stride": "Set the StarNet processing stride.\n\nUse the default 256 unless the installed version and image require a different value. Changing it may affect runtime and results.\n\nSiril accepts even integers from 2 to 512.",
}
HELP_ZH = {
    "stretch": "控制 Siril 是否为 StarNet 预拉伸线性图像。\n\n开启：用于线性数据；Siril 会对结果近似逆向拉伸。\n关闭：用于已经拉伸的图像。\n\n该过程不保证完全无损。",
    "upscale": "控制 Siril 是否在调用 StarNet 前将图像临时放大两倍。\n\n开启：可能改善细小星点的移除，但会增加计算和内存消耗。\n关闭：按输入尺寸处理。\n\n结果会恢复到输入尺寸。",
    "starmask": "控制是否额外输出星点图。\n\n开启：同时输出无星图和星点图。\n关闭：只输出无星图，星点图输出不可用。\n\nSiril 使用反滤色操作生成星点图，不保证完全可逆。",
    "stride": "设置 StarNet 的分块步长。\n\n除非所安装的版本和图像需要其他值，使用默认值 256；修改可能影响耗时与结果。\n\nSiril 接受 2–512 的偶数。",
}


def starnet_command(*, stretch=False, upscale=False, starmask=True, stride=256, batch=False):
    if (any(type(value) is not bool for value in (stretch, upscale, starmask, batch))
            or type(stride) is not int or not 2 <= stride <= 512 or stride % 2):
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "StarNet stride must be an even integer between 2 and 512.")
    args = ["seqstarnet source_" if batch else "starnet"]
    if stretch:
        args.append("-stretch")
    if upscale:
        args.append("-upscale")
    if stride != 256:
        args.append(f"-stride={stride}")
    if not starmask:
        args.append("-nostarmask")
    return " ".join(args)


def starnet_settings(batch=False):
    name = "seqstarnet" if batch else "starnet"
    return tuple(_plugin_settings((Step(name, (), "", "", ""),)))


def check_input(info):
    if info.channels not in (1, 3):
        raise errors.StorageError("SIRIL_FRAME_INVALID", "StarNet requires a monochrome or RGB image.")


def validate_result(source_info, result):
    try:
        info, _ = frame_io.inspect_fits(result)
        check_output(source_info, info)
        check_finite_image(result)
    except errors.StorageError as exc:
        raise errors.StorageError("SIRIL_FRAME_INVALID", "StarNet did not produce a valid matching output.") from exc


def separate_single(runtime, software, image_path, scope_id, interrupted, **values):
    command = starnet_command(**values)
    settings = starnet_settings()
    _, source = locations.resolve_input(runtime, image_path)
    info, _ = frame_io.inspect_fits(source)
    check_input(info)
    cli, checkpoint = script_target(runtime, software, interrupted)
    scope = runtime.node_results.for_scope(scope_id)
    with prepare_result(scope) as directory:
        work = Path(directory)
        run_script(cli, work, work, (*settings, "setext fit", f"load {quote(source.as_posix())}", command), checkpoint,
                   timeout=3600, manage_process_tree=True)
        specs = [("starless_image", work / f"starless_{source.stem}.fit")]
        if values.get("starmask", True):
            specs.append(("star_image", work / f"starmask_{source.stem}.fit"))
        for _, path in specs:
            validate_result(info, path)
        targets = []
        for port, path in specs:
            target = scope.output(work, port, "result.fit")
            target.parent.mkdir(parents=True, exist_ok=True)
            path.replace(target)
            targets.append(target)
        checkpoint()
        scope.publish(work, files=tuple(targets))
        return (scope.output(scope.root, "starless_image", "result.fit"),
                scope.output(scope.root, "star_image", "result.fit") if len(specs) == 2 else None)


def separate_batch(runtime, software, folder_path, scope_id, interrupted, **values):
    from ..batch import process_batch

    command = starnet_command(batch=True, **values)
    settings = starnet_settings(batch=True)
    frames = crop_frames(folder_path)
    ports = [("starless_folder", "starless_")]
    if values.get("starmask", True):
        ports.append(("star_folder", "starmask_"))

    def prepare_frame(_frame, info):
        check_input(info)
        return ()

    def validate_layout(original, output):
        try:
            check_output(original, output)
        except errors.StorageError as exc:
            raise errors.StorageError("SIRIL_FRAME_INVALID", "StarNet output layout does not match its input.") from exc

    def validate_file(path):
        try:
            check_finite_image(path)
        except errors.StorageError as exc:
            raise errors.StorageError("SIRIL_FRAME_INVALID", "StarNet produced invalid pixels.") from exc

    def runner(cli, staged, scratch, commands, checkpoint, **options):
        return run_script(cli, staged, scratch, (*settings, *commands), checkpoint, manage_process_tree=True, **options)

    outputs, report = process_batch(runtime, software, folder_path, scope_id, interrupted, command,
        tuple(ports), frames=frames, prepare_frame=prepare_frame, validate_output=validate_layout,
        validate_file=validate_file, runner=runner, sequence_name="source_",
        group_key=lambda _, info: (info.width, info.height, info.channels))
    return (outputs[0], outputs[1] if len(outputs) == 2 else None), report


def load_node():
    from comfy_api.latest import io
    from ..commands import COMMANDS
    from ..node import FolderPath, ImagePath, SirilNode

    class StarSeparationNode(SirilNode):
        @classmethod
        def define_schema(cls):
            return io.Schema(node_id=DEFINITION.node_id, display_name="Star Separation (StarNet)", category=COMMANDS["starnet"].category,
                description=DESCRIPTION, search_aliases=["starnet", "seqstarnet", "star removal", "星点分离（StarNet）"],
                inputs=[
                    ImagePath.Input("image_path", optional=True, display_name="To separate · File path", tooltip="Connect one monochrome or RGB image; use either a file or a folder."),
                    FolderPath.Input("folder_path", optional=True, display_name="To separate · Folder path", tooltip="Connect a folder of monochrome or RGB frames; use either a folder or a file."),
                    io.Boolean.Input("stretch", default=False, display_name="Pre-stretch linear image", tooltip=HELP["stretch"]),
                    io.Boolean.Input("upscale", default=False, display_name="Improve small-star removal", tooltip=HELP["upscale"]),
                    io.Boolean.Input("starmask", default=True, display_name="Output star image", tooltip=HELP["starmask"]),
                    io.Int.Input("stride", default=256, min=2, max=512, step=2, display_name="Stride", tooltip=HELP["stride"]),
                    cls.scope_input(),
                ], outputs=[
                    ImagePath.Output(id="starless_image", display_name="Starless · File path", tooltip="Starless image for a file input."),
                    ImagePath.Output(id="star_image", display_name="Stars · File path", tooltip="Star image for a file input when star output is enabled."),
                    FolderPath.Output(id="starless_folder", display_name="Starless · Folder path", tooltip="Starless images for a folder input."),
                    FolderPath.Output(id="star_folder", display_name="Stars · Folder path", tooltip="Star images for a folder input when star output is enabled."),
                ], hidden=[io.Hidden.unique_id], is_output_node=True)

        @classmethod
        def execute(cls, image_path="", folder_path="", stretch=False, upscale=False, starmask=True, stride=256, astrophoto_result_scope=""):
            from comfy.model_management import throw_exception_if_processing_interrupted
            if bool(image_path) == bool(folder_path):
                raise errors.StorageError("INVALID_SIRIL_ARGUMENTS", "Connect exactly one file or folder.")
            values = dict(stretch=stretch, upscale=upscale, starmask=starmask, stride=stride)
            storage = cls.storage()
            owner = cls.result_scope(astrophoto_result_scope, "star-separation")
            with storage.formal_processing:
                if folder_path:
                    (starless, stars), report = separate_batch(storage, cls.runtime.processing_bundle.software,
                        folder_path, owner, throw_exception_if_processing_interrupted, **values)
                    return cls.path_output(None, None, starless, stars, ui={"astrophoto_batch": [report]})
                starless, stars = separate_single(storage, cls.runtime.processing_bundle.software,
                    image_path, owner, throw_exception_if_processing_interrupted, **values)
                return cls.path_output(starless, stars, None, None)

    return StarSeparationNode


DEFINITION = NodeDefinition("starnet", "AstroPhotoSiril_starnet", {
    "display_name": "星点分离（StarNet）", "description": DESCRIPTION_ZH,
    "inputs": {
        "image_path": {"name": "待分离 · 文件路径", "tooltip": "连接一张单色或 RGB 图像；与文件夹输入二选一。"},
        "folder_path": {"name": "待分离 · 文件夹路径", "tooltip": "连接单色或 RGB 图像文件夹；与文件输入二选一。"},
        **{key: {"name": label, "tooltip": HELP_ZH[key]} for key, label in (("stretch", "线性图像预拉伸"),
            ("upscale", "增强细小星点处理"), ("starmask", "输出星点图"), ("stride", "分块步长"))},
    }, "outputs": {
        "0": {"name": "无星结果 · 文件路径", "tooltip": "输入文件时生成的无星图。"},
        "1": {"name": "星点结果 · 文件路径", "tooltip": "输入文件并开启星点输出时生成的星点图。"},
        "2": {"name": "无星结果 · 文件夹路径", "tooltip": "输入文件夹时成功处理的无星图。"},
        "3": {"name": "星点结果 · 文件夹路径", "tooltip": "输入文件夹并开启星点输出时生成的星点图。"},
    },
}, load_node, {"id": "starnet", "title": "Star Separation (StarNet)", "title_zh": "星点分离（StarNet）",
               "description": DESCRIPTION, "description_zh": DESCRIPTION_ZH, "usage": "", "requires": ["configured StarNet executable"],
               "search_aliases": ["starnet", "seqstarnet", "star removal", "星点分离（StarNet）"]})
