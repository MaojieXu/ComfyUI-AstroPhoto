"""Reconstruct one Bayer mosaic from four position planes."""

from pathlib import Path

from .._dependencies import errors, fits as frame_io, paths, locations
from ..node_definition import NodeDefinition
from ..processing import prepare_result, publish_frame, run_script, script_target
from ..session import quote


PATTERNS = ("RGGB", "BGGR", "GRBG", "GBRG")
CHOOSE_PATTERN = "chooseBayerPattern"
INPUT_IDS = tuple(f"cfa{index}" for index in range(4))
ALIASES = ["merge_cfa", "split_cfa", "Reconstruct Bayer CFA", "Bayer CFA 重建"]
DESCRIPTION = "Rebuild one Bayer mosaic from four matching CFA position planes."
DESCRIPTION_ZH = "将四张对应的 CFA 位置子图重建为一张 Bayer 马赛克图像。"


def plane_layout(path, label):
    from astropy.io import fits

    try:
        if path.suffix.lower() not in frame_io.SUFFIXES:
            raise ValueError("Expected a FITS file")
        with fits.open(path, memmap=True, do_not_scale_image_data=True) as hdus:
            index, image = frame_io.image_hdu(hdus)
            if index != 0 or len(image.shape) != 2:
                raise ValueError("Expected a single-channel primary image")
            header = image.header
            shape = image.shape
            bitpix = header["BITPIX"]
            order = str(header.get("ROWORDER", "")).strip().upper()
            offsets = (header.get("XBAYROFF", 0), header.get("YBAYROFF", 0))
            pattern = str(header.get("BAYERPAT", "")).strip().upper()
            if order not in {"", "TOP-DOWN", "BOTTOM-UP"}:
                raise ValueError("Unrecognized FITS row order")
    except (OSError, ValueError, TypeError, KeyError, errors.StorageError) as exc:
        raise errors.StorageError("FITS_INVALID", f"{label}: expected a readable single-channel FITS with a valid row order.") from exc
    return shape, bitpix, order, offsets, pattern


def reconstruct(runtime, software, source_paths, scope_id, pattern, interrupted):
    if pattern not in PATTERNS:
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "Select the original Bayer pattern.")
    cli, checkpoint = script_target(runtime, software, interrupted)
    sources = []
    expected = None
    for index, value in enumerate(source_paths):
        checkpoint()
        label = f"CFA{index}"
        if not value:
            raise errors.StorageError("FITS_INVALID", f"Connect the {label} FITS plane.")
        _, resolved = locations.resolve_input(runtime, value)
        source = paths.checked_path(resolved)
        shape, bitpix, order, offsets, existing_pattern = plane_layout(source, label)
        if offsets != (0, 0) or existing_pattern:
            raise errors.StorageError("INVALID_SIRIL_PARAMETERS",
                                      f"{label}: use a position plane without a Bayer pattern or nonzero offsets.")
        layout = shape, bitpix, order
        if expected is None:
            expected = layout
        elif layout != expected:
            raise errors.StorageError("FITS_INVALID", f"{label}: dimensions, bit depth and row order must match CFA0.")
        sources.append(quote(source.as_posix()))

    height, width = expected[0]
    scope = runtime.node_results.for_scope(scope_id)
    with prepare_result(scope) as directory:
        work = Path(directory)
        command = " ".join(("merge_cfa", *sources, pattern))
        run_script(cli, work, work, ("setext fit", command, "save result"), checkpoint, timeout=3600)
        result = work / "result.fit"
        if not result.is_file():
            raise errors.StorageError("SIRIL_OUTPUT_INVALID")
        shape, _, order, offsets, result_pattern = plane_layout(result, "Reconstructed CFA")
        if shape != (2 * height, 2 * width) or result_pattern != pattern or offsets != (0, 0) or (
            expected[2] and order != expected[2]
        ):
            raise errors.StorageError("SIRIL_OUTPUT_INVALID", "The reconstructed mosaic does not match the expected FITS layout.")
        return publish_frame(scope, work, result, checkpoint)


def reconstruct_folders(runtime, software, folders, scope_id, pattern, interrupted):
    """Rebuild matched CFA plane groups; identities must survive prior operations."""
    from ..frame_identity import BRANCHES, copy_verified, group_planes
    from ..cli import SirilTemporaryDirectory

    if pattern not in PATTERNS:
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "Select the original Bayer pattern.")
    directories = tuple(paths.canonicalize_root(folder) for folder in folders)
    if len(directories) != 4 or any(not folder.is_dir() for folder in directories):
        raise errors.StorageError("SOURCE_NOT_FOUND", "Connect four CFA plane folders.")
    groups = group_planes(directories)
    if not groups:
        raise errors.StorageError("SIRIL_FRAME_INVALID", "No identified CFA frames found.")
    cli, checkpoint = script_target(runtime, software, interrupted)
    scope = runtime.node_results.for_scope(scope_id)
    with prepare_result(scope) as directory:
        work = Path(directory)
        output = scope.output(work, "folder_result")
        output.mkdir(parents=True)
        eligible = {}
        failed = 0
        for frame_id, group in sorted(groups.items()):
            checkpoint()
            if set(group) != set(BRANCHES):
                failed += 1
                continue
            try:
                layouts = [plane_layout(group[branch].path, branch) for branch in BRANCHES]
                if any(layout[:3] != layouts[0][:3] or layout[3] != (0, 0) or layout[4] for layout in layouts):
                    raise errors.StorageError("SIRIL_FRAME_INVALID", "CFA plane layouts do not match")
            except errors.StorageError as exc:
                if exc.code not in {"FITS_INVALID", "SIRIL_FRAME_INVALID"}:
                    raise
                failed += 1
                continue
            eligible.setdefault(layouts[0][:3], []).append((frame_id, group))

        def attempt(items, layout):
            if not items:
                return 0
            with SirilTemporaryDirectory(prefix="merge-cfa-", dir=work) as temporary:
                staged = Path(temporary)
                for index, (_, group) in enumerate(items, 1):
                    for number, branch in enumerate(BRANCHES):
                        copy_verified(group[branch], staged / f"plane{number}_{index:05}.fit", checkpoint)
                if len(items) == 1:
                    for number in range(4):
                        (staged / f"plane{number}_.seq").write_text(
                            f"S 'plane{number}_' 1 1 1 5 -1 6 0 0 0\nL -1\nI 1 1\n", encoding="ascii")
                command = "seqmerge_cfa plane0_ plane1_ plane2_ plane3_ " + pattern
                try:
                    run_script(cli, staged, staged, ("setext fit", command), checkpoint, timeout=3600)
                except errors.StorageError as exc:
                    if exc.code != "SIRIL_RUN_FAILED":
                        raise
                    remaining = items
                else:
                    remaining = []
                    for index, item in enumerate(items, 1):
                        result = staged / f"mCFA_plane0_{index:05}.fit"
                        try:
                            shape, _, order, offsets, result_pattern = plane_layout(result, "Reconstructed CFA")
                            if shape != (layout[0][0] * 2, layout[0][1] * 2) or offsets != (0, 0) or result_pattern != pattern or (layout[2] and order != layout[2]):
                                raise errors.StorageError("SIRIL_FRAME_INVALID", "Invalid reconstructed CFA")
                        except errors.StorageError:
                            remaining.append(item)
                        else:
                            result.replace(output / f"{item[0]}.fit")
            if not remaining:
                return 0
            if len(items) == 1:
                return 1
            middle = max(1, len(remaining) // 2)
            return attempt(remaining[:middle], layout) + attempt(remaining[middle:], layout)

        failed += sum(attempt(items, layout) for layout, items in eligible.items())
        if failed == len(groups):
            raise errors.StorageError("SIRIL_RUN_FAILED", "No complete CFA groups could be reconstructed.")
        checkpoint()
        scope.publish(work, folders=(output,))
        return scope.output(scope.root, "folder_result"), {"total": len(groups), "failed": failed}


PATTERN_HELP = (
    "Select the Bayer pattern from the original FITS. Keep CFA0 to CFA3 in their original order.\n\n"
    "RGGB: RG / GB.\nBGGR: BG / GR.\nGRBG: GR / BG.\nGBRG: GB / RG.\n\n"
    "Use an original image with zero Bayer offsets. Splitting may discard offset metadata from the planes."
)


def load_node():
    from comfy_api.latest import io

    from ..commands import COMMANDS
    from ..node import FolderPath, ImagePath, SirilNode

    class SirilMergeCFANode(SirilNode):
        @classmethod
        def define_schema(cls):
            return io.Schema(
                node_id=DEFINITION.node_id, display_name="Reconstruct Bayer CFA",
                category=COMMANDS["merge_cfa"].category, description=DESCRIPTION, search_aliases=ALIASES,
                inputs=[
                    *(ImagePath.Input(key, display_name=f"{key.upper()} · File path",
                                      optional=True, tooltip=f"Connect the {key.upper()} plane from the same original exposure.")
                      for key in INPUT_IDS),
                    *(FolderPath.Input(f"{key}_folder", display_name=f"{key.upper()} · Folder path",
                                       optional=True, tooltip=f"Connect identified {key.upper()} position planes.")
                      for key in INPUT_IDS),
                    io.Combo.Input("pattern", options=[CHOOSE_PATTERN, *PATTERNS], default=CHOOSE_PATTERN,
                                   display_name="Bayer pattern", tooltip=PATTERN_HELP),
                    cls.scope_input(),
                ],
                outputs=[ImagePath.Output(id="output_path", display_name="Reconstructed CFA · File path",
                                          tooltip="Single-channel Bayer FITS ready for demosaicing."),
                         FolderPath.Output(id="folder_result", display_name="Reconstructed CFA · Folder path",
                                           tooltip="Folder of reconstructed Bayer FITS frames.")],
                hidden=[io.Hidden.unique_id], is_output_node=True,
            )

        @classmethod
        def execute(cls, pattern, cfa0="", cfa1="", cfa2="", cfa3="", cfa0_folder="", cfa1_folder="", cfa2_folder="", cfa3_folder="", astrophoto_result_scope=""):
            from comfy.model_management import throw_exception_if_processing_interrupted

            storage = cls.storage()
            files, folders = (cfa0, cfa1, cfa2, cfa3), (cfa0_folder, cfa1_folder, cfa2_folder, cfa3_folder)
            if not ((all(files) and not any(folders)) or (all(folders) and not any(files))):
                raise errors.StorageError("INVALID_SIRIL_ARGUMENTS", "Connect exactly four CFA files or four CFA folders.")
            with storage.formal_processing:
                if all(folders):
                    result, report = reconstruct_folders(storage, cls.runtime.processing_bundle.software, folders,
                                                         cls.result_scope(astrophoto_result_scope, "merge_cfa"), pattern,
                                                         throw_exception_if_processing_interrupted)
                    return cls.path_output(None, result, ui={"astrophoto_batch": [report]})
                result = reconstruct(
                    storage, cls.runtime.processing_bundle.software, files,
                    cls.result_scope(astrophoto_result_scope, "merge_cfa"), pattern,
                    throw_exception_if_processing_interrupted,
                )
            return cls.path_output(result, None)

    return SirilMergeCFANode


DEFINITION = NodeDefinition(
    "merge_cfa", "AstroPhotoSiril_merge_cfa",
    {
        "display_name": "Bayer CFA 重建", "description": DESCRIPTION_ZH,
        "inputs": {
            **{key: {"name": f"{key.upper()} · 文件路径", "tooltip": f"连接来自同一原始曝光的 {key.upper()} 位置子图。"}
               for key in INPUT_IDS},
            **{f"{key}_folder": {"name": f"{key.upper()} · 文件夹路径", "tooltip": f"连接包含帧身份信息的 {key.upper()} 子图文件夹。"}
               for key in INPUT_IDS},
            "pattern": {"name": "Bayer 模式", "tooltip": (
                "选择原始 FITS 的 Bayer 模式。CFA0 至 CFA3 保持原编号顺序。\n\n"
                "RGGB：RG / GB。\nBGGR：BG / GR。\nGRBG：GR / BG。\nGBRG：GB / RG。\n\n"
                "请使用 Bayer 偏移为零的原始图像。拆分可能丢弃子图中的偏移信息。"
            )},
        },
        "outputs": {"0": {"name": "CFA 重建结果 · 文件路径", "tooltip": "可用于去马赛克的单通道 Bayer FITS。"},
                    "1": {"name": "CFA 重建结果 · 文件夹路径", "tooltip": "包含重建 Bayer FITS 的文件夹。"}},
    },
    load_node,
    {"title": "Reconstruct Bayer CFA", "title_zh": "Bayer CFA 重建",
     "description": DESCRIPTION, "description_zh": DESCRIPTION_ZH, "search_aliases": ALIASES},
)
