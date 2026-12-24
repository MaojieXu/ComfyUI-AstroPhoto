"""Generate members directly inside the private directory of a new asset."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from itertools import batched

from ....core.config.system import RuntimeMediaSettings
from ....core.filesystem.paths import validate_storage_filename
from ....database.repositories.media_operations import update_media_operation
from ....storage.media import MediaFileIdentity, StagedAssetDirectoryRecord
from ..decoding import MediaFacts
from ..operations import _OperationCancelled, _set_item
from ..runner import OperationControl
from ..runtime import MediaRuntime
from .models import _Entry
from .prepare import TakeConversion, conversion_slots, prepare_file
from .sources import _library_checks, _verify_library_source


def stage_members(
    runtime: MediaRuntime,
    settings: RuntimeMediaSettings,
    operation_id: int,
    entries: list[_Entry],
    control: OperationControl,
    take: TakeConversion,
    stage: StagedAssetDirectoryRecord,
    manifest: dict[str, MediaFileIdentity],
    converted: dict[int, tuple[MediaFacts, dict[str, object]]],
    *,
    persist_progress: bool = True,
) -> None:

    def write(entry: _Entry):
        if entry.source_asset_id is not None:
            _verify_library_source(runtime, entry, checks)
        filename = validate_storage_filename(entry.stored_filename or entry.name)
        staged, facts, conversion = prepare_file(
            runtime,
            entry,
            f"{stage.directory_stage_key}/{filename}",
            take,
            control,
            stage_identity=stage.stage_directory_identity,
        )
        return MediaFileIdentity.decode_file_identity(staged.staged_file_fingerprint), facts, conversion

    first = entries[0].probe
    slots = conversion_slots(settings, entries) if first.action == "to_fits" or first.can_copy_fits else 1
    # Image units use the outer prefetch window. A sequence owns its workers until rollback or publication.
    with ThreadPoolExecutor(max_workers=slots, thread_name_prefix="fits-stage") if slots > 1 else nullcontext() as pool:
        for batch in batched(entries, runtime.settings.import_checkpoint_files):
            if control.stopping:
                raise _OperationCancelled
            checks = _library_checks(runtime, batch)
            for window in batched(batch, slots):
                if control.stopping:
                    raise _OperationCancelled
                futures = [pool.submit(write, item) for item in window] if pool else []
                error: BaseException | None = None
                for index, item in enumerate(window):
                    try:
                        identity, facts, conversion = futures[index].result() if pool else write(item)
                    except BaseException as exc:
                        # Drain successful siblings so rollback knows their exact file identities.
                        error = error or exc
                        continue
                    manifest[item.stored_filename or item.name] = identity
                    converted[item.item_index] = (facts, conversion)
                if error is not None:
                    raise error
            if not persist_progress:
                continue
            final = batch[-1] is entries[-1]
            with runtime.database.open_write_transaction() as tx:
                if final:
                    update_media_operation(tx.database_write_session, operation_id, {"status": "running", "phase": "publishing"})
                for item in batch:
                    filename = item.stored_filename or item.name
                    fingerprint = manifest[filename]
                    _set_item(
                        tx.database_write_session,
                        operation_id,
                        item.item_index,
                        stage="publishing" if final else "staged",
                        result={"fingerprint": fingerprint.encode_file_identity()},
                    )
