"""Compose aligned RGB and LRGB FITS images with Siril."""
from pathlib import Path
from .._dependencies import errors, fits as frame_io, paths, locations
from ..node_definition import NodeDefinition
from ..processing import prepare_result, publish_frame, run_script, script_target
from ..session import quote


def compose_rgb(runtime, software, owner, interrupted, *, red='', green='', blue='', rgb='', luminance='', sum_exposure=True):
    if type(sum_exposure) is not bool:
        raise errors.StorageError('INVALID_SIRIL_PARAMETERS')
    channels = (red, green, blue)
    if rgb:
        if any(channels) or not luminance:
            raise errors.StorageError('INVALID_SIRIL_ARGUMENTS', 'Connect RGB with luminance, or connect all three color channels.')
        sources = [('luminance', luminance, 1), ('rgb', rgb, 3)]
    else:
        if not all(channels):
            raise errors.StorageError('INVALID_SIRIL_ARGUMENTS', 'Connect all three color channels.')
        sources = ([('luminance', luminance, 1)] if luminance else []) + [('red', red, 1), ('green', green, 1), ('blue', blue, 1)]
    resolved, dimensions = {}, set()
    for name, value, required_channels in sources:
        _, source = locations.resolve_input(runtime, value)
        source = paths.checked_path(source)
        info, _ = frame_io.inspect_fits(source)
        if info.channels != required_channels:
            raise errors.StorageError('INVALID_SIRIL_ARGUMENTS', f'{name} requires {required_channels} image channel(s)')
        dimensions.add((info.width, info.height))
        resolved[name] = source
    if len(dimensions) != 1:
        raise errors.StorageError('INVALID_SIRIL_ARGUMENTS', 'All images must have the same dimensions')
    cli, checkpoint = script_target(runtime, software, interrupted)
    scope = runtime.node_results.for_scope(owner)
    with prepare_result(scope) as directory:
        work = Path(directory)
        args = [quote('-lum=' + resolved['luminance'].as_posix())] if luminance else []
        args.extend(quote(resolved[name].as_posix()) for name in (('rgb',) if rgb else ('red', 'green', 'blue')))
        args.append('-out=result.fit')
        if not sum_exposure:
            args.append('-nosum')
        run_script(cli, work, work, ('setext fit', 'rgbcomp ' + ' '.join(args)), checkpoint, timeout=3600)
        result = work / 'result.fit'
        if not result.is_file():
            raise errors.StorageError('SIRIL_RUN_FAILED', 'Siril did not produce a composite image')
        info, _ = frame_io.inspect_fits(result)
        if (info.width, info.height) not in dimensions or info.channels != 3 or info.bitpix != -32:
            raise errors.StorageError('SIRIL_OUTPUT_INVALID')
        return publish_frame(scope, work, result, checkpoint)


def load_node():
    from comfy_api.latest import io
    from ..commands import COMMANDS
    from ..node import ImagePath, SirilNode

    class RGBCompositionNode(SirilNode):
        @classmethod
        def define_schema(cls):
            return io.Schema(
                node_id=DEFINITION.node_id, display_name='RGB / LRGB Composition', category=COMMANDS['rgbcomp'].category,
                description='Combine aligned monochrome channels or an RGB image with luminance.',
                search_aliases=['rgbcomp', 'RGB composition', 'LRGB', 'RGB 合成', 'LRGB 合成', 'RGB / LRGB 合成'],
                inputs=[
                    ImagePath.Input('red', optional=True, display_name='Red channel · File path', tooltip='Connect the aligned monochrome red image with green and blue; mutually exclusive with the RGB image.'),
                    ImagePath.Input('green', optional=True, display_name='Green channel · File path', tooltip='Connect the aligned monochrome green image with red and blue; mutually exclusive with the RGB image.'),
                    ImagePath.Input('blue', optional=True, display_name='Blue channel · File path', tooltip='Connect the aligned monochrome blue image with red and green; mutually exclusive with the RGB image.'),
                    ImagePath.Input('rgb', optional=True, display_name='RGB image · File path', tooltip='Connect an aligned RGB image and luminance for LRGB; mutually exclusive with individual color channels.'),
                    ImagePath.Input('luminance', optional=True, display_name='Luminance · File path', tooltip='Connect an aligned monochrome luminance image for LRGB. Required with an RGB image; optional with three color channels.'),
                    io.Boolean.Input('sum_exposure', default=True, display_name='Accumulate exposure metadata', tooltip='Control whether exposure metadata are accumulated.\n\nOn: accumulate LIVETIME and STACKCNT for independent exposures.\nOff: avoid accumulating them when inputs reuse the same observations.\n\nThis does not change pixels; Siril still merges other metadata.'),
                    cls.scope_input(),
                ],
                outputs=[ImagePath.Output(id='output_path', display_name='Composite · File path', tooltip='Path of the composed RGB or LRGB FITS image.')],
                hidden=[io.Hidden.unique_id], is_output_node=True,
            )

        @classmethod
        def execute(cls, red='', green='', blue='', rgb='', luminance='', sum_exposure=True, astrophoto_result_scope=''):
            from comfy.model_management import throw_exception_if_processing_interrupted
            storage = cls.storage()
            with storage.formal_processing:
                result = compose_rgb(storage, cls.runtime.processing_bundle.software,
                    cls.result_scope(astrophoto_result_scope, 'rgb-composition'), throw_exception_if_processing_interrupted,
                    red=red, green=green, blue=blue, rgb=rgb, luminance=luminance, sum_exposure=sum_exposure)
            return cls.path_output(result)
    return RGBCompositionNode


DEFINITION = NodeDefinition('rgbcomp', 'AstroPhotoSiril_rgbcomp', {
    'display_name': 'RGB / LRGB 合成',
    'description': '合成已对齐的红、绿、蓝单通道图像，可加入亮度图；也可将已有 RGB 图像与亮度图合成。',
    'inputs': {
        'red': {'name': '红色通道 · 文件路径', 'tooltip': '连接已对齐的红色单通道图像，需同时连接绿色和蓝色；与彩色图像输入互斥。'},
        'green': {'name': '绿色通道 · 文件路径', 'tooltip': '连接已对齐的绿色单通道图像，需同时连接红色和蓝色；与彩色图像输入互斥。'},
        'blue': {'name': '蓝色通道 · 文件路径', 'tooltip': '连接已对齐的蓝色单通道图像，需同时连接红色和绿色；与彩色图像输入互斥。'},
        'rgb': {'name': '彩色图像 · 文件路径', 'tooltip': '连接已对齐的 RGB 彩色图像，并连接亮度图像以合成 LRGB；与独立颜色通道互斥。'},
        'luminance': {'name': '亮度通道 · 文件路径', 'tooltip': '连接已对齐的单通道亮度图像以合成 LRGB；使用彩色图像时必需，使用三个颜色通道时可选。'},
        'sum_exposure': {'name': '累计曝光元数据', 'tooltip': '控制是否累计曝光相关元数据。\n\n开启：累计独立曝光的 LIVETIME 和 STACKCNT。\n关闭：当输入重复使用同一观测数据时，避免累计这些数值。\n\n此开关不改变图像像素；Siril 仍会合并其他元数据。'},
    },
    'outputs': {'0': {'name': '合成结果 · 文件路径', 'tooltip': '合成后的 RGB 或 LRGB FITS 图像路径。'}},
}, load_node, {'id': 'rgbcomp', 'title': 'RGB / LRGB Composition', 'title_zh': 'RGB / LRGB 合成', 'description': 'Compose aligned RGB or LRGB images.', 'description_zh': '合成已对齐的 RGB 或 LRGB 图像。', 'usage': '', 'requires': [], 'search_aliases': ['rgbcomp', 'RGB composition', 'LRGB', 'RGB 合成', 'LRGB 合成', 'RGB / LRGB 合成']})
