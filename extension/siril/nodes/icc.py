"""Apply ICC profile operations to one RGB FITS image."""

from io import BytesIO
from pathlib import Path

from .._dependencies import errors, fits as frame_io, paths, locations
from ..node_definition import NodeDefinition
from ..processing import prepare_result, publish_frame, run_script, script_target
from ..session import quote


OPERATIONS = {"iccAssign": "icc_assign", "iccConvert": "icc_convert_to", "iccRemove": "icc_remove"}
PROFILES = ("sRGB", "sRGBlinear", "Rec2020", "Rec2020linear", "iccExternal")
INTENTS = {"perceptual": 0, "relative": 1, "saturation": 2, "absolute": 3}
DEFAULT_OPERATION = "iccAssign"
DEFAULT_PROFILE = "sRGB"
DEFAULT_INTENT = "iccDefault"
CONVERSION_HISTORY = "Converted to ICC profile:"


def rgb_profile(data):
    from PIL import ImageCms

    try:
        profile = ImageCms.getOpenProfile(BytesIO(data))
        if profile.profile.xcolor_space.strip() == "RGB":
            return profile
    except (OSError, ValueError, ImageCms.PyCMSError):
        pass
    raise errors.StorageError("ICC_PROFILE_INVALID", "Expected a valid RGB ICC profile.")


def fits_color_state(path):
    from astropy.io import fits

    try:
        with fits.open(path, memmap=True, do_not_scale_image_data=True) as hdus:
            _, image = frame_io.image_hdu(hdus)
            if len(image.shape) != 3:
                raise errors.StorageError("ICC_RGB_REQUIRED", "Connect an RGB FITS image.")
            profile = hdus["ICCProfile"].data.tobytes() if "ICCProfile" in hdus else None
            history = image.header.get("HISTORY", ())
            conversions = sum(line.startswith(CONVERSION_HISTORY) for line in history)
            return image.shape, profile, conversions
    except (OSError, ValueError, TypeError, AttributeError) as exc:
        raise errors.StorageError("FITS_INVALID") from exc


def apply_icc(runtime, software, image_path, scope_id, operation, profile, intent, profile_path, interrupted):
    if operation not in OPERATIONS or (operation != "iccRemove" and profile not in PROFILES):
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS")
    if operation == "iccConvert" and intent not in (DEFAULT_INTENT, *INTENTS):
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS")

    _, source = locations.resolve_input(runtime, image_path)
    source = paths.checked_path(source)
    if source.suffix.lower() not in frame_io.SUFFIXES:
        raise errors.StorageError("FITS_INVALID")
    shape, source_profile, conversions = fits_color_state(source)
    if operation == "iccConvert":
        if source_profile is None:
            raise errors.StorageError("ICC_SOURCE_REQUIRED", "Assign the correct source ICC profile before converting.")
        rgb_profile(source_profile)

    profile_bytes = None
    if operation != "iccRemove" and profile == "iccExternal":
        if not profile_path:
            raise errors.StorageError("ICC_FILE_REQUIRED", "Connect an RGB ICC profile file.")
        try:
            external = paths.checked_path(profile_path)
            if external.suffix.lower() not in {".icc", ".icm"}:
                raise errors.StorageError("ICC_PROFILE_INVALID", "Use an .icc or .icm file.")
            profile_bytes = external.read_bytes()
        except OSError as exc:
            raise errors.StorageError("ICC_PROFILE_INVALID", "Could not read the ICC profile file.") from exc
        rgb_profile(profile_bytes)

    cli, checkpoint = script_target(runtime, software, interrupted)
    scope = runtime.node_results.for_scope(scope_id)
    with prepare_result(scope) as directory:
        work = Path(directory)
        commands = [f"load {quote(source.as_posix())}", "setext fit"]
        command = OPERATIONS[operation]
        if operation != "iccRemove":
            if profile_bytes is not None:
                (work / "target.icc").write_bytes(profile_bytes)
                profile = "target.icc"
            command += f" {profile}"
        if operation == "iccConvert" and intent != DEFAULT_INTENT:
            # Siril 1.4.5 parses the optional argument into processing_intent,
            # but the transform reads export_intent from this isolated session.
            commands.append(f"set gui.export_intent={INTENTS[intent]}")
            command += f" {intent}"
        run_script(cli, work, work, (*commands, command, "save result"), checkpoint, timeout=3600)
        result = work / "result.fit"
        result_shape, result_profile, result_conversions = fits_color_state(result)
        if result_shape != shape or (result_profile is None) != (operation == "iccRemove"):
            raise errors.StorageError("SIRIL_OUTPUT_INVALID")
        if result_profile is not None:
            rgb_profile(result_profile)
        # The CLI can attach the target profile and return success after a failed transform.
        # Only a completed transform appends this entry. The CLI runs with the C locale.
        if operation == "iccConvert" and result_conversions != conversions + 1:
            raise errors.StorageError("ICC_CONVERSION_FAILED", "Siril did not complete the color conversion.")
        return publish_frame(scope, work, result, checkpoint)


DESCRIPTION = "Assign, convert, or remove the ICC profile of an RGB FITS image."
DESCRIPTION_ZH = "为 RGB FITS 图像指定、转换或移除 ICC 色彩配置。"
ALIASES = ["ICC Color Profile", "ICC 色彩配置", *OPERATIONS.values()]
HELP = {
    "operation": "Choose how to handle the image’s ICC profile.\n\nAssign: label existing pixel values with the correct profile.\nConvert: recalculate pixel values for the target profile. Requires an embedded source profile.\nRemove: discard the embedded profile.",
    "profile": "Choose the profile to assign or convert to.\n\nsRGB: standard display encoding.\nsRGB linear: sRGB primaries with linear encoding.\nRec. 2020: wide gamut with a transfer curve.\nRec. 2020 linear: Rec. 2020 primaries with linear encoding.\nExternal file: connect an RGB ICC file.\n\nAvailable when assigning or converting.",
    "intent": "Choose how colors are mapped during conversion.\n\nSiril default: use the session’s export intent.\nPerceptual: favor overall color relationships.\nRelative colorimetric: map the source white to the target white.\nSaturation: favor vividness, depending on the profiles.\nAbsolute colorimetric: preserve the source white for proofing.\n\nAvailable only when converting.",
}


def load_node():
    from comfy_api.latest import io

    from ..commands import COMMANDS
    from ..node import ImagePath, SirilNode

    class SirilICCNode(SirilNode):
        @classmethod
        def define_schema(cls):
            return io.Schema(
                node_id=DEFINITION.node_id, display_name="ICC Color Profile",
                category=COMMANDS["icc_assign"].category, description=DESCRIPTION, search_aliases=ALIASES,
                inputs=[
                    ImagePath.Input("image_path", display_name="Input RGB image · File path",
                                    tooltip="Connect a single RGB FITS image."),
                    ImagePath.Input("profile_path", optional=True, display_name="ICC profile · File path",
                                    tooltip="Connect an RGB .icc or .icm file when Target profile is External file and the operation is Assign or Convert."),
                    io.Combo.Input("operation", options=list(OPERATIONS), default=DEFAULT_OPERATION,
                                   display_name="Operation", tooltip=HELP["operation"]),
                    io.Combo.Input("profile", options=list(PROFILES), default=DEFAULT_PROFILE,
                                   display_name="Target profile", tooltip=HELP["profile"]),
                    io.Combo.Input("intent", options=[DEFAULT_INTENT, *INTENTS], default=DEFAULT_INTENT,
                                   display_name="Rendering intent", tooltip=HELP["intent"]),
                    cls.scope_input(),
                ],
                outputs=[ImagePath.Output(id="output_path", display_name="Processed · File path",
                                          tooltip="RGB FITS image resulting from the selected ICC operation.")],
                hidden=[io.Hidden.unique_id], is_output_node=True,
            )

        @classmethod
        def execute(cls, image_path, profile_path="", operation=DEFAULT_OPERATION, profile=DEFAULT_PROFILE,
                    intent=DEFAULT_INTENT, astrophoto_result_scope=""):
            from comfy.model_management import throw_exception_if_processing_interrupted

            storage = cls.storage()
            with storage.formal_processing:
                result = apply_icc(
                    storage, cls.runtime.processing_bundle.software, image_path,
                    cls.result_scope(astrophoto_result_scope, "icc"), operation, profile, intent, profile_path,
                    throw_exception_if_processing_interrupted,
                )
            return cls.path_output(result)

    return SirilICCNode


DEFINITION = NodeDefinition(
    "icc_assign", "AstroPhotoSiril_icc",
    {
        "display_name": "ICC 色彩配置", "description": DESCRIPTION_ZH,
        "inputs": {
            "image_path": {"name": "待处理 RGB 图像 · 文件路径", "tooltip": "连接一张 RGB FITS 图像。"},
            "profile_path": {"name": "ICC 配置 · 文件路径", "tooltip": "指定或转换时，若目标配置选择外部文件，请连接 RGB .icc 或 .icm 文件。"},
            "operation": {"name": "操作方式", "tooltip": "选择如何处理图像的 ICC 配置。\n\n指定配置：为现有像素值标明正确的配置。\n转换配置：按目标配置重新计算像素值，需要图像已有源配置。\n移除配置：删除嵌入的配置。"},
            "profile": {"name": "目标配置", "tooltip": "选择要指定或转换到的配置。\n\nsRGB：标准显示编码。\nsRGB 线性：使用 sRGB 原色和线性编码。\nRec. 2020：使用广色域原色和传递曲线。\nRec. 2020 线性：使用 Rec. 2020 原色和线性编码。\n外部文件：连接 RGB ICC 文件。\n\n仅在指定或转换时可用。"},
            "intent": {"name": "渲染意图", "tooltip": "选择转换时如何映射颜色。\n\nSiril 默认：使用当前会话的导出意图。\n感知：侧重保持整体颜色关系。\n相对比色：将源白点映射到目标白点。\n饱和度：侧重保持鲜艳程度，效果取决于配置。\n绝对比色：保留源白点，适用于打样。\n\n仅在转换时可用。"},
        },
        "outputs": {"0": {"name": "处理结果 · 文件路径", "tooltip": "完成所选 ICC 操作后的 RGB FITS 图像。"}},
    },
    load_node,
    {"id": "icc", "title": "ICC Color Profile", "title_zh": "ICC 色彩配置",
     "description": DESCRIPTION, "description_zh": DESCRIPTION_ZH, "search_aliases": ALIASES},
)
