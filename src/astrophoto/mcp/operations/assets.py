"""Progressive discovery for currently available Asset operations."""

from collections.abc import Callable
from typing import TYPE_CHECKING, Literal, cast

from pydantic import MISSING, RootModel, field_validator, model_validator

from ...core.receipts import CommittedWriteReceipt
from ...domain.equipment import name_key
from ...schemas.assets import (
    AssetDeletionImpact,
    AssetDetail,
    AssetMatch,
    AssetQuery,
    AssetSearchQuery,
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
)
from ...schemas.common import InputModel, OutputModel, ResourceId
from ...schemas.equipment_common import ProfileName
from ...schemas.media import AcceptedOperation, RepairPreview
from ...services import LibraryServiceRegistry
from ...services.assets.equipment import resolve_equipment_names
from ...services.media.access import open_asset_folder, resolve_media_files
from ...services.media.deletion import delete_managed_asset, read_asset_deletion_impact
from ...services.media.frame_deletion import delete_managed_frame, read_frame_deletion_impact
from ...services.media.repair import restore_managed_media_file
from ..discovery import Operation, validate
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
from .media import media_operations

if TYPE_CHECKING:
    from ...app import Application

CATEGORY = "assets"
DESCRIPTION = "Find and manage registered astronomical images, sequences and videos."


class RepairResult(RootModel[RepairPreview | AcceptedOperation]):
    pass


class NamedFilters(InputModel):
    camera: ProfileName | MISSING = MISSING
    primary_optics: ProfileName | MISSING = MISSING
    equipment_setup: ProfileName | MISSING = MISSING
    filters: list[ProfileName] | MISSING = MISSING

    @field_validator("filters")
    @classmethod
    def unique_filters(cls, values: list[str]) -> list[str]:
        if not values or len({name_key(value) for value in values}) != len(values):
            raise ValueError("Choose one or more distinct filters")
        return values

    @model_validator(mode="after")
    def exclusive_names(self):
        for name in ("camera", "primary_optics", "equipment_setup", "filters"):
            key = "filter_id" if name == "filters" else name + "_id"
            if name in self.model_fields_set and key in self.model_fields_set:
                raise ValueError(f"Provide {name} or {key}, not both")
        return self

    def resolved(self, services: LibraryServiceRegistry, query_model: type[AssetQuery] | type[AssetStatisticsQuery]):
        ids = resolve_equipment_names(
            services.asset_record_service.database_transaction_manager,
            camera_profile_name=self.camera,
            primary_optics_name=self.primary_optics,
            equipment_setup_name=self.equipment_setup,
            filter_profile_names=self.filters,
        )
        if not ids:
            return self
        fields = self.model_dump(include=set(query_model.model_fields))
        return validate(query_model, {**fields, **ids})


class SearchArguments(NamedFilters, AssetSearchQuery):
    pass


class StatisticsArguments(NamedFilters, AssetStatisticsQuery):
    pass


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
    app: "Application[LibraryServiceRegistry]",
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
        action: Callable[[LibraryServiceRegistry, T], OutputModel | CommittedWriteReceipt],
        *,
        read_only: bool,
    ) -> Operation[T]:
        def execute(data: T) -> OutputModel | CommittedWriteReceipt:
            with app.storage.acquire_library_service_binding() as binding:
                return action(binding.active_library_services, data)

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

    def search(services: LibraryServiceRegistry, data: SearchArguments) -> OutputModel:
        page = services.asset_record_service.list_asset_summaries(data.resolved(services, AssetQuery))
        if data.view == "summary":
            return AssetSearchPage(items=page.items, total=page.total, next_cursor=page.next_cursor)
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
            lambda services, data: services.asset_record_service.report_asset_statistics(data.resolved(services, AssetStatisticsQuery)),
            read_only=True,
        ),
        op(
            "asset_get",
            "Read one asset by integer ID or exact name. If the name is ambiguous, inspect candidates from asset_search.",
            AssetReadTarget,
            AssetDetail,
            lambda services, data: services.asset_record_service.read_asset_detail(data.target),
            read_only=True,
        ),
        op(
            "asset_files",
            "Read an asset's files by asset ID and current parent version. Use start_position to locate a matching sequence frame.",
            AssetFilesArguments,
            FilePage,
            lambda services, data: services.asset_record_service.read_asset_file_page(data.asset_id, data),
            read_only=True,
        ),
        op(
            "asset_references",
            "Read direct derived results by asset_id or exact name.",
            AssetReferencesArguments,
            ReferencePage,
            lambda services, data: services.asset_record_service.read_asset_reference_page(data.target, data),
            read_only=True,
        ),
        op(
            "asset_provenance",
            "Read the asset's direct source records in order. This does not traverse a processing graph or read source files.",
            AssetProvenanceArguments,
            SourcePage,
            lambda services, data: services.asset_record_service.read_asset_provenance(data.target, data),
            read_only=True,
        ),
        op(
            "asset_update",
            "Update one asset by integer ID and expected version. Supply only intended field changes; use null to clear nullable fields.",
            AssetUpdateArguments,
            AssetDetail,
            lambda services, data: services.asset_record_service.update_asset_details(data.asset_id, data),
            read_only=False,
        ),
        op(
            "asset_set_frame_excluded",
            "Mark or restore a specific file in a sequence by asset ID, file ID and parent version.",
            AssetFrameArguments,
            FrameChange,
            lambda services, data: services.asset_record_service.set_frame_excluded(data.asset_id, data.file_id, data),
            read_only=False,
        ),
        op(
            "asset_resolve_files",
            "Resolve verified managed files locally only with explicit user authorization. Omit file_id for all files.",
            ResolveFilesInput,
            ResolvedFiles,
            lambda services, data: resolve_media_files(
                services.library_media_runtime, data.asset_id, None if data.file_id is MISSING else data.file_id
            ),
            read_only=True,
        ),
        op(
            "asset_open_folder",
            "Open the registered asset folder on this host only when the user explicitly asks. The result does not expose a path.",
            AssetIdInput,
            OpenFolderResult,
            lambda services, data: open_asset_folder(services.library_media_runtime, data.asset_id),
            read_only=False,
        ),
        op(
            "asset_deletion_impact",
            "Check blockers and affected assets before deleting. Show the impact and obtain explicit user approval before asset_delete.",
            AssetIdInput,
            AssetDeletionImpact,
            lambda services, data: read_asset_deletion_impact(
                services.library_media_runtime, data.asset_id, operation_caller_scope="agent"
            ),
            read_only=True,
        ),
        op(
            "asset_delete",
            "Delete exactly the approved asset using its current version, impact confirmation and idempotency key. Never infer or widen the deletion scope.",
            AssetDeleteArguments,
            DeleteReceipt,
            lambda services, data: delete_managed_asset(
                services.library_media_runtime, data.asset_id, data, operation_caller_scope="agent"
            ),
            read_only=False,
        ),
        op(
            "asset_frame_deletion_impact",
            "Check the effect of deleting one selected sequence file. If it is the last frame, use the whole-asset deletion flow instead.",
            AssetFrameTarget,
            FrameDeletionImpact,
            lambda services, data: read_frame_deletion_impact(
                services.library_media_runtime, data.asset_id, data.file_id, operation_caller_scope="agent"
            ),
            read_only=True,
        ),
        op(
            "asset_delete_frame",
            "Delete one frame only after the user approves the displayed impact. Use the confirmed asset ID, file ID, current parent version and fresh confirmation.",
            AssetFrameDeleteArguments,
            FrameDeleteReceipt,
            lambda services, data: delete_managed_frame(
                services.library_media_runtime, data.asset_id, data.file_id, data, operation_caller_scope="agent"
            ),
            read_only=False,
        ),
        op(
            "asset_repair",
            "Check a user-selected replacement for a missing file. After explicit approval, repeat with the returned confirmation and same key. Matching layout does not prove identical content.",
            AssetRepairArguments,
            cast(type[OutputModel], RepairResult),
            lambda services, data: restore_managed_media_file(
                services.library_media_runtime, data.asset_id, data.file_id, data, operation_caller_scope="agent"
            ),
            read_only=False,
        ),
    ] + media_operations(app, visible=visible, can_read=can_read, can_write=can_write)
