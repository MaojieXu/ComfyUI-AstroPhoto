"""Progressive discovery for currently available Asset operations."""

from collections.abc import Callable
from typing import TYPE_CHECKING, Literal

from pydantic import MISSING, Field, model_validator

from ...core.config.equipment import MAX_PAGE_SIZE
from ...core.receipts import Committed
from ...schemas.assets import (
    AssetDeletionImpact,
    AssetDetail,
    AssetFilters,
    AssetMatch,
    AssetSearchQuery,
    AssetSearchView,
    AssetSort,
    AssetStatistics,
    AssetStatisticsQuery,
    AssetSummary,
    DeleteReceipt,
    FilePage,
    FrameChange,
    FrameDeleteReceipt,
    FrameDeletionImpact,
    OpenFolderResult,
    ReferencePage,
    ResolvedFiles,
    SourcePage,
    StatisticsGroup,
)
from ...schemas.common import InputModel, OutputModel, ResourceId, SortDirection
from ...schemas.equipment_common import OpaqueToken, ProfileName
from ...schemas.media import AcceptedOperation
from ...services import Services
from ...services.media.access import open_folder, resolve_files
from ...services.media.deletion import delete, deletion_impact
from ...services.media.frame_deletion import delete_frame, frame_deletion_impact
from ...services.media.repair import repair_file
from ..discovery import Operation
from .assets_inputs import (
    AssetDeleteArguments,
    AssetFilesArguments,
    AssetFrameArguments,
    AssetFrameDeleteArguments,
    AssetFrameTarget,
    AssetIdInput,
    AssetProvenanceArguments,
    AssetReadTarget,
    AssetReferencesArguments,
    AssetRepairArguments,
    AssetUpdateArguments,
)
from .media import _resolve_name, _resolve_setup, media_operations

if TYPE_CHECKING:
    from ...app import Application

CATEGORY = "assets"
DESCRIPTION = "Find and manage registered astronomical images, sequences and videos."


class NamedFilters(AssetFilters):
    camera: ProfileName | MISSING = MISSING
    primary_optics: ProfileName | MISSING = MISSING
    equipment_setup: ProfileName | MISSING = MISSING
    filters: list[ProfileName] | MISSING = MISSING

    @model_validator(mode="after")
    def exclusive_names(self):
        for name in ("camera", "primary_optics", "equipment_setup", "filters"):
            key = "filter_id" if name == "filters" else name + "_id"
            if name in self.model_fields_set and key in self.model_fields_set:
                raise ValueError(f"Provide {name} or {key}, not both")
        if self.filters is not MISSING and not self.filters:
            raise ValueError("Choose at least one filter")
        return self

    def resolved(self, services: Services):
        fields = self.model_dump(exclude_unset=True, exclude={"camera", "primary_optics", "equipment_setup", "filters"})
        for role in ("camera", "primary_optics"):
            name = getattr(self, role)
            if name is not MISSING:
                fields[role + "_id"] = _resolve_name(services, name, equipment_type=role)
        if self.equipment_setup is not MISSING:
            fields["equipment_setup_id"] = _resolve_setup(services, self.equipment_setup)
        if self.filters is not MISSING:
            fields["filter_id"] = [_resolve_name(services, name, equipment_type="filter") for name in self.filters]
        return fields


class SearchArguments(NamedFilters):
    sort: AssetSort = "created"
    direction: SortDirection = "desc"
    view: AssetSearchView = "compact"
    after: OpaqueToken | MISSING = MISSING
    limit: int = Field(default=10, ge=1, le=MAX_PAGE_SIZE)


class StatisticsArguments(NamedFilters):
    group_by: StatisticsGroup | MISSING = MISSING


class ResolveFilesInput(InputModel):
    asset_id: ResourceId
    file_id: ResourceId | MISSING = MISSING


class CompactAsset(OutputModel):
    id: ResourceId
    name: str
    media_type: Literal["image", "sequence", "video"]
    file_count: int
    row_version: int
    match: AssetMatch | None


class AssetSearchPage(OutputModel):
    items: list[CompactAsset | AssetSummary]
    total: int
    next_cursor: str | None


def operations(
    app: "Application[Services]",
    *,
    visible: Callable[[], bool] = lambda: True,
    can_read: Callable[[], bool] = lambda: True,
    can_write: Callable[[], bool] = lambda: True,
) -> list[Operation]:
    def op[T: InputModel](
        name: str,
        description: str,
        parameters: type[T],
        output: type[OutputModel],
        action: Callable[[Services, T], OutputModel | Committed],
        *,
        read_only: bool,
    ) -> Operation[T]:
        def execute(data: T) -> OutputModel | Committed:
            with app.storage.acquire() as binding:
                return action(binding.services, data)

        permit = can_read if read_only else can_write
        return Operation(
            name=name,
            category=CATEGORY,
            description=description,
            parameters=parameters,
            output=output,
            execute=execute,
            read_only=read_only,
            visible=visible,
            allowed=lambda: app.runtime.trusted_local and permit(),
        )

    def search(services: Services, data: SearchArguments) -> OutputModel:
        fields = data.resolved(services)
        fields["limit"] = data.limit
        page = services.assets.list(AssetSearchQuery.model_validate(fields))
        if data.view == "summary":
            return AssetSearchPage.model_validate(page.model_dump(mode="python"))
        return AssetSearchPage(
            items=[
                CompactAsset(
                    id=item.id,
                    name=item.name,
                    media_type=item.media_type,
                    file_count=item.file_count,
                    row_version=item.row_version,
                    match=item.match,
                )
                for item in page.items
            ],
            total=page.total,
            next_cursor=page.next_cursor,
        )

    return [
        op(
            "asset_search",
            "Search assets with exact filters. Use compact results for selection and summary when comparing capture details.",
            SearchArguments,
            AssetSearchPage,
            search,
            read_only=True,
        ),
        op(
            "asset_statistics",
            "Count all assets matching the supplied filters. This is not paginated.",
            StatisticsArguments,
            AssetStatistics,
            lambda services, data: services.assets.statistics(AssetStatisticsQuery.model_validate(data.resolved(services))),
            read_only=True,
        ),
        op(
            "asset_get",
            "Read one asset by integer ID or exact name. If the name is ambiguous, inspect candidates from asset_search.",
            AssetReadTarget,
            AssetDetail,
            lambda services, data: services.assets.get(data.target),
            read_only=True,
        ),
        op(
            "asset_files",
            "Read an asset's files by asset ID and current parent version. Use start_position to locate a matching sequence frame.",
            AssetFilesArguments,
            FilePage,
            lambda services, data: services.assets.files(data.asset_id, data),
            read_only=True,
        ),
        op(
            "asset_references",
            "List direct result references for an asset. Omit relation unless the caller knows the supported relationship.",
            AssetReferencesArguments,
            ReferencePage,
            lambda services, data: services.assets.references(data.target, data),
            read_only=True,
        ),
        op(
            "asset_provenance",
            "Read the asset's direct source records in order. This does not traverse a processing graph or read source files.",
            AssetProvenanceArguments,
            SourcePage,
            lambda services, data: services.assets.provenance(data.target, data),
            read_only=True,
        ),
        op(
            "asset_update",
            "Update one asset by integer ID and expected version. Supply only intended field changes; use null to clear nullable fields.",
            AssetUpdateArguments,
            AssetDetail,
            lambda services, data: services.assets.update(data.asset_id, data),
            read_only=False,
        ),
        op(
            "asset_set_frame_excluded",
            "Mark or restore a specific file in a sequence by asset ID, file ID and parent version.",
            AssetFrameArguments,
            FrameChange,
            lambda services, data: services.assets.set_frame_excluded(data.asset_id, data.file_id, data),
            read_only=False,
        ),
        op(
            "asset_resolve_files",
            "Resolve verified managed files locally only with explicit user authorization. Omit file_id for all files.",
            ResolveFilesInput,
            ResolvedFiles,
            lambda services, data: resolve_files(services.media, data.asset_id, None if data.file_id is MISSING else data.file_id),
            read_only=True,
        ),
        op(
            "asset_open_folder",
            "Open the registered asset folder on this host only when the user explicitly asks. The result does not expose a path.",
            AssetIdInput,
            OpenFolderResult,
            lambda services, data: open_folder(services.media, data.asset_id),
            read_only=False,
        ),
        op(
            "asset_deletion_impact",
            "Check blockers and affected assets before deleting. Show the impact and obtain explicit user approval before asset_delete.",
            AssetIdInput,
            AssetDeletionImpact,
            lambda services, data: deletion_impact(services.media, data.asset_id, caller_scope="agent"),
            read_only=True,
        ),
        op(
            "asset_delete",
            "Delete exactly the approved asset using its current version, impact confirmation and idempotency key. Never infer or widen the deletion scope.",
            AssetDeleteArguments,
            DeleteReceipt,
            lambda services, data: delete(services.media, data.asset_id, data, caller_scope="agent"),
            read_only=False,
        ),
        op(
            "asset_frame_deletion_impact",
            "Check the effect of deleting one selected sequence file. If it is the last frame, use the whole-asset deletion flow instead.",
            AssetFrameTarget,
            FrameDeletionImpact,
            lambda services, data: frame_deletion_impact(services.media, data.asset_id, data.file_id, caller_scope="agent"),
            read_only=True,
        ),
        op(
            "asset_delete_frame",
            "Delete one frame only after the user approves the displayed impact. Use the confirmed asset ID, file ID, current parent version and fresh confirmation.",
            AssetFrameDeleteArguments,
            FrameDeleteReceipt,
            lambda services, data: delete_frame(services.media, data.asset_id, data.file_id, data, caller_scope="agent"),
            read_only=False,
        ),
        op(
            "asset_repair",
            "Restore one confirmed missing file from the exact backup file the user supplied. Never search for a backup or include source paths in the response.",
            AssetRepairArguments,
            AcceptedOperation,
            lambda services, data: repair_file(services.media, data.asset_id, data.file_id, data, caller_scope="agent"),
            read_only=False,
        ),
    ] + media_operations(app, visible=visible, can_read=can_read, can_write=can_write)
