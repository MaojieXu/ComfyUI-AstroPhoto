"""Split a Bayer image into four position planes."""

from pathlib import Path
from uuid import uuid4

from .._dependencies import errors, fits, locations
from ..frame_identity import BRANCHES
from ..node_definition import NodeDefinition
from ..processing import prepare_result, run_script, script_target
from ..session import quote

DESCRIPTION = ("Split Bayer images into four CFA position planes. Odd image dimensions lose the final row or column; "
               "Bayer offsets must be zero because the split planes do not preserve them.")
DESCRIPTION_ZH = ("将 Bayer 图像分解为 CFA0 至 CFA3 四张位置子图。图像宽或高为奇数时会丢弃最后一列或行；"
                  "由于子图不保留 Bayer 偏移，输入偏移必须为零。")


def _validate_source(source, info):
    from astropy.io import fits as astrofits

    if info.channels != 1 or info.cfa_period != 2:
        raise errors.StorageError("SIRIL_FRAME_INVALID", "Expected an undemosaiced Bayer FITS frame")
    with astrofits.open(source, memmap=True, do_not_scale_image_data=True) as hdus:
        _, image = fits.image_hdu(hdus)
        if (image.header.get("XBAYROFF", 0), image.header.get("YBAYROFF", 0)) != (0, 0):
            raise errors.StorageError("SIRIL_FRAME_INVALID", "CFA splitting cannot preserve nonzero Bayer offsets")


def split_image(runtime, software, source_path, scope_id, interrupted):
    _, source = locations.resolve_input(runtime, source_path)
    info, _ = fits.inspect_fits(source)
    _validate_source(source, info)
    cli, checkpoint = script_target(runtime, software, interrupted)
    scope = runtime.node_results.for_scope(scope_id)
    with prepare_result(scope) as directory:
        work = Path(directory)
        run_script(cli, work, work, ("setext fit", f"load {quote(source.as_posix())}", "split_cfa"),
                   checkpoint, timeout=3600)
        targets = []
        for branch in BRANCHES:
            produced = work / f"{branch}_{source.stem}.fit"
            output, _ = fits.inspect_fits(produced)
            if (output.width, output.height, output.channels) != (info.width // 2, info.height // 2, 1):
                raise errors.StorageError("SIRIL_OUTPUT_INVALID", f"Invalid {branch} output")
            target = scope.output(work, branch.lower(), "result.fit")
            target.parent.mkdir(parents=True, exist_ok=True)
            produced.replace(target)
            targets.append((branch.lower(), target))
        checkpoint()
        scope.publish(work, files=tuple(target for _, target in targets))
        return tuple(scope.output(scope.root, port, "result.fit") for port, _ in targets)


def split_folder(runtime, software, source_path, scope_id, interrupted):
    from ..batch import process_batch
    from .cropping import crop_frames
    from ..frame_identity import write_manifest

    frames = crop_frames(source_path)
    identities = {frame: str(uuid4()) for frame in frames}

    def prepare(frame, info):
        _validate_source(frame, info)
        return ()

    def validate(source, result):
        if (result.width, result.height, result.channels) != (source.width // 2, source.height // 2, 1):
            raise errors.StorageError("SIRIL_FRAME_INVALID", "Invalid CFA plane dimensions")

    def publish_identity(completed, targets):
        for position, target in enumerate(targets):
            entries = [(results[position].name, identities[source], BRANCHES[position])
                       for source, results in completed]
            write_manifest(target, entries)

    return process_batch(runtime, software, source_path, scope_id, interrupted, "seqsplit_cfa source_",
                         tuple((f"{branch.lower()}_folder", f"{branch}_") for branch in BRANCHES),
                         frames=frames, prepare_frame=prepare, validate_output=validate,
                         group_key=lambda _path, info: (info.width, info.height, info.bitpix),
                         before_publish=publish_identity, sequence_name="source_")


def load_node():
    from comfy_api.latest import io

    from ..commands import COMMANDS
    from ..node import FolderPath, ImagePath, SirilNode

    class SirilSplitCFANode(SirilNode):
        @classmethod
        def define_schema(cls):
            return io.Schema(
                node_id=DEFINITION.node_id, display_name="Split Bayer CFA",
                category=COMMANDS["split_cfa"].category, description=DESCRIPTION,
                search_aliases=["split_cfa", "Bayer CFA 分解"],
                inputs=[ImagePath.Input("image_path", display_name="To split · File path", optional=True,
                                        tooltip="Connect an undemosaiced Bayer image; use a file or folder."),
                        FolderPath.Input("folder_path", display_name="To split · Folder path", optional=True,
                                         tooltip="Connect a folder of Bayer FITS frames; use a file or folder."), cls.scope_input()],
                outputs=[*(ImagePath.Output(id=branch.lower(), display_name=f"{branch} · File path",
                                            tooltip=f"The {branch} position plane from the source image.")
                           for branch in BRANCHES),
                         *(FolderPath.Output(id=f"{branch.lower()}_folder", display_name=f"{branch} · Folder path",
                                             tooltip=f"Folder containing identified {branch} position planes.")
                           for branch in BRANCHES)],
                hidden=[io.Hidden.unique_id], is_output_node=True,
            )

        @classmethod
        def execute(cls, image_path="", folder_path="", astrophoto_result_scope=""):
            from comfy.model_management import throw_exception_if_processing_interrupted

            storage = cls.storage()
            if bool(image_path) == bool(folder_path):
                raise errors.StorageError("INVALID_SIRIL_ARGUMENTS", "Connect exactly one file or folder.")
            with storage.formal_processing:
                if folder_path:
                    result, report = split_folder(storage, cls.runtime.processing_bundle.software, folder_path,
                                                  cls.result_scope(astrophoto_result_scope, "split_cfa"),
                                                  throw_exception_if_processing_interrupted)
                    return cls.path_output(None, None, None, None, *result, ui={"astrophoto_batch": [report]})
                result = split_image(storage, cls.runtime.processing_bundle.software, image_path,
                                     cls.result_scope(astrophoto_result_scope, "split_cfa"),
                                     throw_exception_if_processing_interrupted)
            return cls.path_output(*result, None, None, None, None)

    return SirilSplitCFANode


DEFINITION = NodeDefinition(
    "split_cfa", "AstroPhotoSiril_split_cfa",
    {"display_name": "Bayer CFA 分解", "description": DESCRIPTION_ZH,
     "inputs": {"image_path": {"name": "待分解 · 文件路径", "tooltip": "连接尚未去马赛克的 Bayer 图像，与文件夹输入二选一。"},
                "folder_path": {"name": "待分解 · 文件夹路径", "tooltip": "连接 Bayer FITS 文件夹，与文件输入二选一。"}},
     "outputs": {**{str(i): {"name": f"{branch} · 文件路径", "tooltip": f"源图像的 {branch} 位置子图。"}
                    for i, branch in enumerate(BRANCHES)},
                 **{str(i + 4): {"name": f"{branch} · 文件夹路径", "tooltip": f"包含 {branch} 位置子图及帧身份的文件夹。"}
                    for i, branch in enumerate(BRANCHES)}}},
    load_node,
    {"title": "Split Bayer CFA", "title_zh": "Bayer CFA 分解", "description": DESCRIPTION,
     "description_zh": DESCRIPTION_ZH, "search_aliases": ["split_cfa", "Bayer CFA 分解"]},
)
