"""Remove background gradients from one image or a native Siril sequence."""

import math
from sys import float_info

from .._dependencies import errors, paths
from .cropping import crop_frames
from ..node_definition import NodeDefinition
from ..processing import edit_single_frame


def background_command(model, degree, samples, tolerance, smooth, dither, *, batch=False):
    if (model not in {"Polynomial", "RBF"} or type(degree) is not int or not 1 <= degree <= 4
            or type(samples) is not int or samples < 2 or type(dither) is not bool
            or type(tolerance) not in (int, float) or not math.isfinite(tolerance) or tolerance < 0
            or type(smooth) not in (int, float) or not math.isfinite(smooth) or not 0 <= smooth <= 1):
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS")
    method = "-rbf" if model == "RBF" else str(degree)
    args = [method, f"-samples={samples}", f"-tolerance={tolerance:.17g}"]
    if model == "RBF":
        args.append(f"-smooth={smooth:.17g}")
    if batch and not dither:
        args.append("-nodither")
    elif not batch and dither:
        args.append("-dither")
    return ("seqsubsky src_ " if batch else "subsky ") + " ".join(args)


def extract_background(runtime, software, image_path, folder_path, owner, interrupted, **values):
    if bool(image_path) == bool(folder_path):
        raise errors.StorageError("INVALID_SIRIL_ARGUMENTS", "Connect exactly one file or folder")
    command = background_command(**values, batch=bool(folder_path))
    if image_path:
        return edit_single_frame(runtime, software, image_path, owner, command, interrupted)
    source = paths.canonicalize_root(folder_path)
    frames = crop_frames(source)
    from astropy.io import fits as astropy_fits
    from ..batch import process_batch

    def signature(frame, info):
        pattern = str(astropy_fits.getheader(frame).get("BAYERPAT", "")).strip().upper()
        return info.width, info.height, info.channels, pattern

    (target,), report = process_batch(
        runtime, software, source, owner, interrupted, command, (("folder_result", "bkg_"),),
        frames=frames, group_key=signature, propagate_cfa_identity=True,
    )
    return target, report


def load_node():
    from comfy_api.latest import io
    from ..commands import COMMANDS
    from ..node import FolderPath, ImagePath, SirilNode, StorageError

    class BackgroundNode(SirilNode):
        @classmethod
        def define_schema(cls):
            return io.Schema(
                node_id=DEFINITION.node_id, display_name="Background Extraction",
                category=COMMANDS["subsky"].category,
                description="Fit and subtract a background gradient from one image or a sequence.",
                search_aliases=["subsky", "gradient removal", "背景提取", "去梯度"],
                inputs=[
                    ImagePath.Input("image_path", display_name="To extract · File path", optional=True, tooltip="Connect one image; use either a file or a folder."),
                    FolderPath.Input("folder_path", display_name="To extract · Folder path", optional=True, tooltip="Connect a folder of matching FITS frames; use either a folder or a file."),
                    io.Combo.Input("model", options=["Polynomial", "RBF"], default="Polynomial", display_name="Background model", tooltip="Choose the fitted background model.\n\nPolynomial: use a polynomial of the selected degree.\nRBF: use a radial basis function with adjustable smoothing.\n\nFor CFA images, prefer a first-degree polynomial."),
                    io.Int.Input("degree", default=1, min=1, max=4, display_name="Polynomial degree", tooltip="Control polynomial complexity.\n\nIncrease it for complex gradients; decrease it if real structures are removed. Higher degrees may overfit. Available for Polynomial only."),
                    io.Int.Input("samples", default=20, min=2, max=2147483647, display_name="Samples per row", tooltip="Control the number of background samples per horizontal row. Increase for denser sampling; decrease for fewer samples. More samples can include real structures."),
                    io.Float.Input("tolerance", default=1.0, min=0, max=float_info.max, step=0.01, round=False, display_name="Bright-area exclusion tolerance", tooltip="Control exclusion of bright samples in MAD units.\n\nFor values above zero, lower values are stricter; higher values allow brighter samples and may include astronomical signal. Zero disables this threshold."),
                    io.Float.Input("smooth", default=0.5, min=0, max=1, step=0.01, round=False, display_name="RBF smoothing", tooltip="Control RBF smoothing.\n\nIncrease it when the model follows local variations too closely; decrease it if gradients are missed. Higher values generally smooth more but may miss gradients; lower values may fit noise. Available for RBF only."),
                    io.Boolean.Input("dither", default=True, display_name="Gradient dithering", tooltip="Control dithering for low-dynamic-range gradients.\n\nOn: reduce possible gradient banding.\nOff: do not add dithering."),
                    cls.scope_input(),
                ],
                outputs=[ImagePath.Output(id="image_result", display_name="Extracted · File path", tooltip="Background-corrected image; available for file input."),
                         FolderPath.Output(id="folder_result", display_name="Extracted · Folder path", tooltip="Background-corrected frames; available for folder input.")],
                hidden=[io.Hidden.unique_id], is_output_node=True,
            )

        @classmethod
        def execute(cls, model="Polynomial", degree=1, samples=20, tolerance=1.0, smooth=0.5, dither=True, image_path="", folder_path="", astrophoto_result_scope=""):
            from comfy.model_management import throw_exception_if_processing_interrupted
            if bool(image_path) == bool(folder_path):
                raise StorageError("INVALID_SIRIL_ARGUMENTS", "Connect exactly one file or folder")
            storage = cls.storage()
            with storage.formal_processing:
                result = extract_background(storage, cls.runtime.processing_bundle.software, image_path, folder_path,
                    cls.result_scope(astrophoto_result_scope, "background"), throw_exception_if_processing_interrupted,
                    model=model, degree=degree, samples=samples, tolerance=tolerance, smooth=smooth, dither=dither)
            if folder_path:
                path, report = result
                return cls.path_output(None, path, ui={"astrophoto_batch": [report]})
            return cls.path_output(result, None)
    return BackgroundNode


DEFINITION = NodeDefinition("subsky", "AstroPhotoSiril_background", {
    "display_name": "背景提取", "description": "拟合并减去单张或一组图像中的背景梯度。CFA 图像建议优先使用一阶多项式。",
    "inputs": {
        "image_path": {"name": "待提取 · 文件路径", "tooltip": "连接一张图像；文件与文件夹输入二选一。"},
        "folder_path": {"name": "待提取 · 文件夹路径", "tooltip": "连接一组尺寸和图像类型一致的 FITS 图像；文件与文件夹输入二选一。"},
        "model": {"name": "背景模型", "tooltip": "选择背景拟合模型。\n\n多项式：使用指定阶数的多项式。\nRBF：使用可调整平滑度的径向基函数。\n\nCFA 图像建议优先使用一阶多项式。"},
        "degree": {"name": "多项式阶数", "tooltip": "控制多项式模型的复杂度。\n\n背景梯度复杂时可尝试提高；真实结构被误扣时可尝试降低。阶数越高可能越容易过拟合。仅多项式模型可用。"},
        "samples": {"name": "每行采样点数", "tooltip": "控制每条水平线的背景采样点数。\n\n需要更密的采样时可增加；采样过密时可减少。更多样本可能混入真实天体结构。"},
        "tolerance": {"name": "亮区排除容差", "tooltip": "控制自动采样时排除亮区的阈值，单位为 MAD。\n\n数值大于 0 时，较小值通常筛选更严格；较大值允许更亮的样本，也可能混入天体信号。0 表示关闭此阈值筛选。"},
        "smooth": {"name": "RBF 平滑度", "tooltip": "控制 RBF 模型的平滑程度。\n\n模型过度跟随局部变化时可尝试增大；梯度未充分拟合时可尝试减小。较大值可能遗漏局部梯度，较小值可能拟合噪声。仅 RBF 模型可用。"},
        "dither": {"name": "渐变抖动", "tooltip": "控制是否对低动态范围渐变添加抖动。\n\n开启：有助于减少可能出现的条带。\n关闭：不添加抖动。"},
    },
    "outputs": {"0": {"name": "提取结果 · 文件路径", "tooltip": "背景提取后的图像；输入文件时可用。"}, "1": {"name": "提取结果 · 文件夹路径", "tooltip": "包含背景提取结果的文件夹；输入文件夹时可用。"}},
}, load_node, {"id": "background", "title": "Background Extraction", "title_zh": "背景提取", "description": "Fit and subtract a background gradient.", "description_zh": "拟合并减去背景梯度。", "usage": "", "requires": [], "search_aliases": ["subsky", "gradient removal", "背景提取", "去梯度"]})
