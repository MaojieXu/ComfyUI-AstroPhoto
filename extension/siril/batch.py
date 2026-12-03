"""Execute native Siril sequences and publish verified per-frame results."""

import re
from pathlib import Path

from ._dependencies import errors, fits, manager
from .processing import prepare_result, run_script, script_target
from .session import quote
from .software import SirilTemporaryDirectory

FRAME_ERRORS = {"FITS_INVALID", "SOURCE_NOT_FOUND", "SOURCE_CHANGED", "SIRIL_FRAME_INVALID"}


def convert_frames(cli, source, work, sequence, checkpoint, *, runner=run_script):
    """Use Siril's conversion summary to account for rejected inputs."""
    log = runner(cli, source, work, (f"convert src {quote('-out=' + sequence.as_posix())}",),
                 checkpoint, timeout=3600, allow_conversion_partial=True)
    summary = re.search(r"\((\d+) image\(s\) converted, (\d+) failed\)", log)
    frames = sorted(sequence.glob("src_*.fit"))
    if summary is None or not frames or int(summary[1]) != len(frames):
        raise errors.StorageError("SIRIL_RUN_FAILED", "Cannot verify converted frame count")
    return frames, int(summary[2])


def process_batch(runtime, software, source, owner, interrupted, command, ports, *,
                  frames=None, prepare_frame=None, validate_output=None,
                  runner=run_script, sequence_name="src_", group_key=None, before_publish=None,
                  validate_file=None, propagate_cfa_identity=False):
    """Keep native sequence execution, retrying smaller sequences when a frame interrupts it."""
    from .frame_identity import digest, read_manifest, write_manifest

    identities = None
    if propagate_cfa_identity:
        if frames is None or len(ports) != 1:
            raise ValueError("CFA identity propagation requires original frames and one output")
        source = Path(source).resolve()
        identities = read_manifest(source)
        if identities is not None:
            names = set()
            for frame in frames:
                frame = Path(frame)
                if frame.parent.resolve() != source or frame.name.casefold() not in identities:
                    raise errors.StorageError("SIRIL_FRAME_INVALID", "CFA frame is not present in the source manifest")
                names.add(frame.name.casefold())
            if len(names) != len(frames) or names != set(identities):
                raise errors.StorageError("SIRIL_FRAME_INVALID", "CFA source frames differ from the manifest")
    cli, checkpoint = script_target(runtime, software, interrupted)
    scope = runtime.node_results.for_scope(owner)
    with prepare_result(scope) as directory:
        work = Path(directory)
        rejected = 0
        if frames is None:
            conversion = work / "conversion"
            conversion.mkdir()
            converted = work / "converted"
            converted.mkdir()
            frames, rejected = convert_frames(cli, source, conversion, converted, checkpoint)
        targets = [scope.output(work, port) for port, _ in ports]
        completed = []
        for target in targets:
            target.mkdir(parents=True)

        total = len(frames) + rejected
        groups = {}
        for index, frame in enumerate(frames, 1):
            checkpoint()
            try:
                info, _ = fits.inspect_fits(frame)
                options = prepare_frame(frame, info) if prepare_frame else ()
                key = group_key(frame, info) if group_key else None
            except errors.StorageError as exc:
                if exc.code not in FRAME_ERRORS:
                    raise
                rejected += 1
            else:
                groups.setdefault(key, []).append((index, frame, info, options))

        def attempt(items):
            if not items:
                return 0
            with SirilTemporaryDirectory(prefix="batch-", dir=work) as directory:
                scratch = Path(directory)
                staged = scratch / "frames"
                staged.mkdir()
                normalizations = []
                staged_items = []
                for index, frame, info, options in items:
                    checkpoint()
                    name = f"{sequence_name}{index:05d}.fit"
                    try:
                        manager.stage_copy(frame, staged / name, list(info.revision), checkpoint)
                    except errors.StorageError as exc:
                        if exc.code not in FRAME_ERRORS:
                            raise
                        manager.remove_stage(staged / name)
                        continue
                    if identities is not None and digest(staged / name) != identities[frame.name.casefold()]["sha256"]:
                        raise errors.StorageError("SOURCE_CHANGED", "CFA frame changed while preparing processing")
                    staged_items.append((index, frame, info, options))
                    normalizations.extend(f"{operation} {name}" for operation in options)
                missing = len(items) - len(staged_items)
                if not staged_items:
                    return missing
                if len(staged_items) == 1:
                    index = staged_items[0][0]
                    (staged / f"{sequence_name}.seq").write_text(
                        f"S '{sequence_name}' {index} 1 1 5 -1 6 0 0 0\nL -1\nI {index} 1\n", encoding="ascii")
                try:
                    runner(cli, staged, scratch, ("setext fit", *normalizations, command), checkpoint, timeout=3600)
                except errors.StorageError as exc:
                    if exc.code != "SIRIL_RUN_FAILED":
                        raise
                    remaining = staged_items
                else:
                    remaining = []
                    for index, frame, info, options in staged_items:
                        checkpoint()
                        results = [staged / f"{prefix}{sequence_name}{index:05d}.fit" for _, prefix in ports]
                        try:
                            for result in results:
                                output_info, _ = fits.inspect_fits(result)
                                if validate_output:
                                    validate_output(info, output_info)
                                if validate_file:
                                    validate_file(result)
                                if identities is not None and (info.width, info.height, info.channels) != (
                                    output_info.width, output_info.height, output_info.channels
                                ):
                                    raise errors.StorageError("SIRIL_FRAME_INVALID", "CFA plane geometry changed")
                        except errors.StorageError as exc:
                            if exc.code not in FRAME_ERRORS:
                                raise
                            remaining.append((index, frame, info, options))
                            continue
                        for result, target in zip(results, targets, strict=True):
                            result.replace(target / result.name)
                        completed.append((frame, tuple(target / result.name for result, target in zip(results, targets, strict=True))))
            if not remaining:
                return missing
            if len(staged_items) == 1:
                return missing + 1
            middle = max(1, len(remaining) // 2)
            return missing + attempt(remaining[:middle]) + attempt(remaining[middle:])

        failed = rejected + sum(attempt(items) for items in groups.values())
        if failed == total:
            raise errors.StorageError("SIRIL_RUN_FAILED", f"No frames completed successfully ({failed} failed)")
        checkpoint()
        if identities is not None:
            # Verify inputs still match the snapshot used when staging the frames.
            if read_manifest(source, required=True) != identities:
                raise errors.StorageError("SOURCE_CHANGED", "CFA identity information changed during processing")
            entries = [(results[0].name, identities[frame.name.casefold()]["frame_id"],
                        identities[frame.name.casefold()]["branch"]) for frame, results in completed]
            write_manifest(targets[0], entries)
        if before_publish:
            before_publish(completed, targets)
        checkpoint()
        scope.publish(work, folders=tuple(targets))
        return tuple(scope.output(scope.root, port) for port, _ in ports), {
            "total": total, "failed": failed,
        }
