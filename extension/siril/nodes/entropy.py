"""Measure full-image entropy using Siril's histogram calculation."""

import math
import re
from pathlib import Path

from .._dependencies import errors, fits, locations
from ..node_definition import NodeDefinition
from ..processing import prepare_result, run_script, script_target
from ..session import quote

_ENTROPY = re.compile(r"(?m)^(?:log: )?Entropy: ([+-]?\d+\.\d{3})\s*$")


def parse_entropy(log):
    matches = _ENTROPY.findall(log)
    if len(matches) != 1:
        raise errors.StorageError("SIRIL_RUN_FAILED", "Siril did not return exactly one valid entropy value")
    value = float(matches[0])
    if not math.isfinite(value) or value < 0:
        raise errors.StorageError("SIRIL_RUN_FAILED", "Siril returned invalid entropy")
    return value


def check_finite_input(path):
    import numpy as np
    from astropy.io import fits as astrofits

    with astrofits.open(path, mode="readonly", memmap=False, do_not_scale_image_data=True) as hdus:
        _, hdu = fits.image_hdu(hdus)
        pixels = hdu.data
        for row in range(0, pixels.shape[-2], 64):
            if not np.isfinite(pixels[..., row:row + 64, :]).all():
                raise errors.StorageError("SIRIL_FRAME_INVALID", "Entropy input contains non-finite pixels")
        del pixels


def measure_entropy(runtime, software, image_path, scope_id, interrupted):
    _, source = locations.resolve_input(runtime, image_path)
    fits.inspect_fits(source)
    check_finite_input(source)
    cli, checkpoint = script_target(runtime, software, interrupted)
    scope = runtime.node_results.for_scope(scope_id)
    with prepare_result(scope) as directory:
        work = Path(directory)
        log = run_script(cli, work, work, (f"load {quote(source.as_posix())}", "entropy"), checkpoint, timeout=3600)
        value = parse_entropy(log)
        checkpoint()
        return value


def load_node():
    from comfy_api.latest import io
    from ..commands import COMMANDS
    from ..node import ImagePath, SirilNode

    class EntropyNode(SirilNode):
        @classmethod
        def define_schema(cls):
            return io.Schema(node_id=DEFINITION.node_id, display_name="Image Entropy", category=COMMANDS["entropy"].category,
                description="Measure full-image histogram entropy. RGB channel entropies are summed; the Siril CLI reports three decimal places.",
                search_aliases=DEFINITION.catalogue_overrides["search_aliases"],
                inputs=[ImagePath.Input("image_path", display_name="To measure · File path", tooltip="Connect a finite monochrome or RGB FITS image. RGB channel entropies are summed."), cls.scope_input()],
                outputs=[io.Float.Output(id="entropy", display_name="Image entropy", tooltip="Full-image entropy using natural logarithms; CLI precision is 0.001. Compare images with matching channel counts and data ranges.")],
                hidden=[io.Hidden.unique_id], is_output_node=True)

        @classmethod
        def execute(cls, image_path, astrophoto_result_scope=""):
            from comfy.model_management import throw_exception_if_processing_interrupted
            storage = cls.storage()
            with storage.formal_processing:
                result = measure_entropy(storage, cls.runtime.processing_bundle.software, image_path,
                    cls.result_scope(astrophoto_result_scope, "entropy"), throw_exception_if_processing_interrupted)
            return io.NodeOutput(result)

    return EntropyNode


DEFINITION = NodeDefinition("entropy", "AstroPhotoSiril_entropy", {
    "display_name": "图像熵测量", "description": "测量整幅图像的直方图熵。RGB 各通道的熵相加，Siril CLI 输出三位小数。",
    "inputs": {"image_path": {"name": "待测量 · 文件路径", "tooltip": "连接像素均为有限值的单通道或 RGB FITS 图像。RGB 会将各通道的熵相加。"}},
    "outputs": {"0": {"name": "图像熵", "tooltip": "以自然对数计算的整图熵，CLI 精度为 0.001。应比较通道数和数据范围一致的图像。"}},
}, load_node, {"id": "entropy", "title": "Image Entropy", "title_zh": "图像熵测量",
               "description": "Measure full-image histogram entropy.", "description_zh": "测量整幅图像的直方图熵。",
               "search_aliases": ["entropy", "图像熵", "图像熵测量"]})
