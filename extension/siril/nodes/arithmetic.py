"""Apply Siril's image and scalar arithmetic to one FITS image."""

import math
from pathlib import Path
from shutil import copyfile

from .._dependencies import errors, fits, manager, locations
from ..node_definition import NodeDefinition
from ..processing import check_output, prepare_result, publish_frame, run_script, script_target
from ..session import quote
from ..cli import SirilTemporaryDirectory
from ..stretch_common import check_finite

OPERATIONS = ("add_image", "sub_image", "mul_image", "div_image", "scaled_divide", "multiply", "offset")
IMAGE_OPERATIONS = frozenset(OPERATIONS[:5])
FLOAT32_MAX = 3.4028234663852886e38


def arithmetic_command(operation="add_image", scalar=1.0, offset=0, second_path=None):
    if operation not in OPERATIONS:
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "Unknown arithmetic operation")
    if operation in IMAGE_OPERATIONS:
        if not second_path:
            raise errors.StorageError("INVALID_SIRIL_ARGUMENTS", "Connect a second image")
        path = quote(Path(second_path).as_posix())
        if operation != "scaled_divide":
            name = {"add_image": "iadd", "sub_image": "isub", "mul_image": "imul", "div_image": "idiv"}[operation]
            return f"{name} {path}"
    if operation in {"multiply", "scaled_divide"}:
        try:
            valid = type(scalar) in (int, float) and math.isfinite(scalar) and abs(scalar) <= FLOAT32_MAX
        except OverflowError:
            valid = False
        if not valid or (operation == "multiply" and scalar <= 0):
            raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "Invalid multiplication factor")
        return f"fmul {scalar:.17g}" if operation == "multiply" else f"fdiv {path} {scalar:.17g}"
    if type(offset) is not int or not -2147483648 <= offset <= 2147483647:
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "Offset must be a signed 32-bit integer")
    return f"offset {offset}"


def prepare_second(runtime, image_path, second_path, work):
    """Prepare a stable second-image snapshot and a source-revision check."""
    _, first = locations.resolve_input(runtime, image_path)
    original, _ = fits.inspect_fits(first)
    _, second = locations.resolve_input(runtime, second_path)
    info, _ = fits.inspect_fits(second)
    if (original.width, original.height, original.channels) != (info.width, info.height, info.channels):
        raise errors.StorageError("INVALID_SIRIL_ARGUMENTS", "Images must have the same dimensions and channels")
    target = Path(work) / "second.fit"
    copyfile(second, target)

    def check_revision():
        if tuple(manager.fingerprint(manager.source_stat(second))) != info.revision:
            raise errors.StorageError("SOURCE_CHANGED", "Second image changed during processing")

    check_revision()
    return target, check_revision


def calculate_image(runtime, software, image_path, second_path, scope_id, operation, scalar, offset, interrupted):
    # Validate before starting the external process. An unused saved input has no effect.
    arithmetic_command(operation, scalar, offset, second_path)
    _, source = locations.resolve_input(runtime, image_path)
    original, _ = fits.inspect_fits(source)
    cli, checkpoint = script_target(runtime, software, interrupted)
    scope = runtime.node_results.for_scope(scope_id)
    with prepare_result(scope) as directory:
        work = Path(directory)
        second, check_revision = prepare_second(runtime, image_path, second_path, work) if operation in IMAGE_OPERATIONS else (None, lambda: None)
        command = arithmetic_command(operation, scalar, offset, second)
        result = work / "result.fit"
        # Siril may start asynchronous helpers; use the persistent scope as their cwd.
        with SirilTemporaryDirectory(prefix="cli-", dir=work) as cli_directory:
            cli_work = Path(cli_directory)
            cli_result = cli_work / "result.fit"
            run_script(cli, scope.root, cli_work, ("setext fit", "set32bits", f"load {quote(source.as_posix())}",
                command, f"save {quote(cli_result.as_posix())}"), checkpoint, timeout=3600)
            if not cli_result.is_file():
                raise errors.StorageError("SIRIL_OUTPUT_INVALID")
            output, _ = fits.inspect_fits(cli_result)
            check_output(original, output)
            check_finite(cli_result)
            copyfile(cli_result, result)
        checkpoint()
        check_revision()
        if tuple(manager.fingerprint(manager.source_stat(source))) != original.revision:
            raise errors.StorageError("SOURCE_CHANGED", "Input image changed during processing")
        return publish_frame(scope, work, result, checkpoint)


DESCRIPTION = "Apply Siril image or scalar arithmetic to one FITS image."
DESCRIPTION_ZH = "对单张 FITS 图像应用 Siril 图像或数值算术运算。"
ALIASES = ["iadd", "isub", "imul", "idiv", "fdiv", "fmul", "offset", "图像算术"]


def load_node():
    from comfy_api.latest import io
    from ..commands import COMMANDS
    from ..node import ImagePath, SirilNode

    class SirilArithmeticNode(SirilNode):
        @classmethod
        def define_schema(cls):
            return io.Schema(node_id=DEFINITION.node_id, display_name="Image Arithmetic", category=COMMANDS["iadd"].category,
                description=DESCRIPTION, search_aliases=ALIASES,
                inputs=[
                    ImagePath.Input("image_path", display_name="Image A · File path", tooltip="Connect the image to process. Subtraction and division use A as the first operand."),
                    ImagePath.Input("second_path", display_name="Image B · File path", optional=True,
                        tooltip="Connect a second image for image-image operations. Its dimensions and channel count must match A."),
                    io.Combo.Input("operation", options=list(OPERATIONS), default="add_image", display_name="Operation",
                        tooltip="Choose the calculation.\n\nAdd, subtract, multiply or divide images: calculate A with B.\nScaled division: calculate (A / B) × factor.\nMultiply by factor: multiply A by a number.\nADU offset: add an integer ADU value.\n\nSiril image-image operations clip values above 1 to 1 and values below −1 to 0. Division by zero produces 0."),
                    io.Float.Input("scalar", default=1.0, min=-FLOAT32_MAX, max=FLOAT32_MAX, step=.01, round=False,
                        display_name="Factor", tooltip="Set the multiplication factor for scaled division or scalar multiplication.\n\nIncrease to scale the result upward; decrease to reduce it. Scalar multiplication requires a positive factor; scaled division accepts zero or a negative factor. Other operations ignore this value."),
                    io.Int.Input("offset", default=0, min=-2147483648, max=2147483647, display_name="Offset (ADU)",
                        tooltip="Add an integer ADU offset.\n\nIncrease to raise the image values; decrease to lower them. For floating-point images Siril divides this value by 65535. Integer images can be clipped to their representable range. Other operations ignore this value."),
                    cls.scope_input()],
                outputs=[ImagePath.Output(id="image_result", display_name="Result · File path", tooltip="Path of the arithmetic result FITS image.")],
                hidden=[io.Hidden.unique_id], is_output_node=True)

        @classmethod
        def execute(cls, image_path, second_path="", operation="add_image", scalar=1.0, offset=0, astrophoto_result_scope=""):
            from comfy.model_management import throw_exception_if_processing_interrupted

            storage = cls.storage()
            with storage.formal_processing:
                result = calculate_image(storage, cls.runtime.processing_bundle.software, image_path, second_path,
                    cls.result_scope(astrophoto_result_scope, "arithmetic"), operation, scalar, offset,
                    throw_exception_if_processing_interrupted)
            return cls.path_output(result)

    return SirilArithmeticNode


DEFINITION = NodeDefinition("iadd", "AstroPhotoSiril_arithmetic", {
    "display_name": "图像算术", "description": DESCRIPTION_ZH,
    "inputs": {
        "image_path": {"name": "图像 A · 文件路径", "tooltip": "连接待处理图像；减法与除法中 A 为第一个运算数。"},
        "second_path": {"name": "图像 B · 文件路径", "tooltip": "图像与图像运算时连接第二张图像，其尺寸和通道数必须与 A 一致。"},
        "operation": {"name": "运算方式", "tooltip": "选择计算方式。\n\n图像加、减、乘、除：对 A 和 B 运算。\n比例除法：计算 (A / B) × 系数。\n标量乘法：将 A 乘以系数。\nADU 偏移：对 A 加上整数 ADU 值。\n\nSiril 图像间运算将大于 1 的结果限制为 1、小于 −1 的结果置为 0；除数为零时输出 0。"},
        "scalar": {"name": "系数", "tooltip": "设置比例除法或标量乘法的系数。\n\n提高会放大结果，降低会减小结果。标量乘法要求系数为正；比例除法允许零或负值。其他运算忽略此值。"},
        "offset": {"name": "偏移量（ADU）", "tooltip": "设置要加上的整数 ADU 偏移。\n\n提高会增加图像值，降低会减小图像值。对于浮点图像，Siril 会将偏移除以 65535；整数图像可能受数值范围裁剪。其他运算忽略此值。"}},
    "outputs": {"0": {"name": "运算结果 · 文件路径", "tooltip": "算术运算结果 FITS 图像的路径。"}},
}, load_node, {"title": "Image Arithmetic", "title_zh": "图像算术", "description": DESCRIPTION,
               "description_zh": DESCRIPTION_ZH, "search_aliases": ALIASES})
