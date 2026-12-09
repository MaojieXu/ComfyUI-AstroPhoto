"""Batch catalog operations preserve each item's own transaction and receipt."""

from typing import Annotated, Literal

from pydantic import Field, JsonValue, ValidationError, model_validator

from ...api.contract import CanonicalId, InputModel, OutputModel
from ...core.errors import FailureEvidence, StorageError
from ...database.catalog_models import AssetName, ImageResult, SubframeCollection, Video
from ...database.equipment_models import CameraPreset
from ...system.runlog import record_item_failure
from ..catalog import queries as catalog_queries
from ..catalog.rules import name_key
from ..catalog import schemas as catalog_schemas
from ..catalog import service as catalog_service
from . import managed_delete


class Target(InputModel):
    kind: catalog_schemas.Resource | None = None
    id: CanonicalId | None = None
    name: catalog_schemas.Name | None = None
    asset_type: Literal["subframe_collection", "video", "image_result", "master_frame"] | None = None
    member_id: CanonicalId | None = None
    file_name: str | None = None
    file_path: str | None = None

    @model_validator(mode="after")
    def select_one(self):
        if (self.id is None) == (self.name is None) or self.id is not None and self.kind is None:
            raise ValueError("Choose a name or an ID with kind")
        if sum(value is not None for value in (self.member_id, self.file_name, self.file_path)) > 1:
            raise ValueError("Choose one member selector")
        if (self.file_name is not None or self.file_path is not None) and self.name is None:
            raise ValueError("A file selector requires a collection name")
        if any(value is not None for value in (self.member_id, self.file_name, self.file_path)) and self.kind not in (None, "subframe_collection"):
            raise ValueError("A member belongs to a collection")
        return self


Targets = Annotated[list[Target], Field(min_length=1, max_length=100)]


class EditRequest(InputModel):
    items: Targets
    patch: dict[str, JsonValue] = Field(min_length=1)

    @model_validator(mode="after")
    def no_shared_revision(self):
        if "revision" in self.patch:
            raise ValueError("A shared patch cannot contain an item revision")
        return self


class ImpactRequest(InputModel):
    items: Targets


class DeleteTarget(Target):
    impact_revision: Annotated[str, Field(min_length=1)]


class DeleteBatch(InputModel):
    items: Annotated[list[DeleteTarget], Field(min_length=1, max_length=100)]


class ApplyPreset(InputModel):
    preset_id: CanonicalId
    items: Targets


class ItemError(OutputModel):
    code: str
    details: dict[str, JsonValue] | None = None
    stage: str
    reason_code: str
    event_id: CanonicalId | None = None


class ItemResult(OutputModel):
    kind: catalog_schemas.Resource | None = None
    id: CanonicalId | None = None
    name: str | None = None
    member_id: CanonicalId | None = None
    status: Literal["succeeded", "failed"]
    result: dict[str, JsonValue] | None = None
    error: ItemError | None = None


class BatchResult(OutputModel):
    items: list[ItemResult]


def resolve(runtime, name, asset_type=None, *, file_path=None, file_name=None):
    with runtime.db.session(transaction="read") as session:
        return resolve_in_session(session, name, asset_type, file_path=file_path, file_name=file_name)


def resolve_in_session(session, name, asset_type=None, *, file_path=None, file_name=None):
    entry = session.get(AssetName, name_key(name))
    if entry is None:
        raise StorageError("LIBRARY_RECORD_NOT_FOUND", details={"name": name})
    for kind, model in (("subframe_collection", SubframeCollection), ("video", Video), ("image_result", ImageResult)):
        row = session.get(model, entry.resource_id)
        if row is not None:
            resource = catalog_queries.view(session, kind, row, detail=True, bindings=True)
            break
    else:
        raise StorageError("RECOVERY_REQUIRED", "Catalog name has no resource")
    if asset_type and resource["asset_type"] != asset_type:
        raise StorageError("INVALID_ASSET_TYPE", details={"name": name, "asset_type": resource["asset_type"]})
    result = {"kind": kind, "resource": resource}
    if kind == "subframe_collection":
        result["calibration_masters"] = catalog_queries.linked_masters(session, row.id)
    if file_path is not None or file_name is not None:
        if kind != "subframe_collection" or (file_path is None) == (file_name is None):
            raise StorageError("INVALID_REQUEST")
        matches = [member for member in catalog_queries.collection_members(session, row.id)
                   if (member["file_path"] == file_path if file_path is not None else member["file_name"] == file_name)]
        if not matches:
            raise StorageError("FILE_NOT_FOUND")
        if len(matches) != 1:
            raise StorageError("AMBIGUOUS_PATH", details={"paths": [item["file_path"] for item in matches[:20]]})
        result["member"] = matches[0]
    return result


class ResolveRequest(InputModel):
    name: catalog_schemas.Name
    asset_type: Literal["subframe_collection", "video", "image_result", "master_frame"] | None = None
    file_path: str | None = None
    file_name: str | None = None


class ResolveResult(OutputModel):
    kind: catalog_schemas.Resource
    resource: catalog_schemas.CatalogResource
    member: catalog_schemas.SubframeFile | None = None
    calibration_masters: catalog_schemas.MasterList | None = None


def _apply(runtime, items, action, stage):
    result = []
    for index, item in enumerate(items, 1):
        identity = {"kind": item.kind, "id": item.id, "name": item.name, "member_id": item.member_id}
        try:
            if item.name is not None:
                found = resolve(runtime, item.name, item.asset_type, file_name=item.file_name, file_path=item.file_path)
                kind, ident = found["kind"], found["resource"]["id"]
                if item.kind is not None and item.kind != kind:
                    raise StorageError("INVALID_ASSET_TYPE")
                identity.update(kind=kind, id=ident)
                if "member" in found:
                    item = item.model_copy(update={"member_id": found["member"]["id"]})
                    identity["member_id"] = item.member_id
            else:
                kind, ident = item.kind, item.id
            if item.member_id is not None and kind != "subframe_collection":
                raise StorageError("INVALID_ASSET_TYPE")
            value = action(item, kind, ident)
            result.append({**identity, "status": "succeeded", "result": value})
        except StorageError as exc:
            evidence = record_item_failure(exc, stage, "batch_item_rejected", index=index)
            result.append({**identity, "status": "failed", "error": {**evidence, "details": exc.details}})
    return {"items": result}


def edit(runtime, request):
    def apply(item, kind, ident):
        if item.member_id is not None:
            raise StorageError("INVALID_REQUEST")
        try:
            patch = catalog_schemas.PATCH_MODELS[kind].model_validate(request.patch)
        except ValidationError as exc:
            raise StorageError("INVALID_REQUEST") from exc
        return catalog_service.edit_resource(runtime, kind, ident, patch.model_dump(exclude_unset=True))
    return _apply(runtime, request.items, apply, "edit_catalog_item")


def impacts(runtime, request):
    return _apply(runtime, request.items,
                  lambda item, kind, ident: managed_delete.deletion_impact(runtime, kind, ident, item.member_id),
                  "check_catalog_delete_impact")


def delete(runtime, request):
    def apply(item, kind, ident):
        body = {"impact_revision": item.impact_revision}
        if kind == "subframe_collection" and item.member_id is None:
            return managed_delete.remove_collection(runtime, ident, body)
        return managed_delete.remove_file(runtime, kind, ident, item.member_id, body)
    return _apply(runtime, request.items, apply, "delete_catalog_item")


def apply_preset(runtime, request):
    def apply(item, kind, ident):
        if item.member_id is not None or kind == "video":
            raise StorageError("INVALID_ASSET_TYPE")
        with runtime.db.session(transaction="write") as session:
            preset = session.get(CameraPreset, request.preset_id)
            if preset is None:
                raise StorageError("LIBRARY_RECORD_NOT_FOUND", details={"preset_id": request.preset_id})
            row, image, master = catalog_queries.edit_records(session, kind, ident)
            target = master or image or row
            if kind == "subframe_collection":
                snapshot = target.equipment_snapshot
                camera_id = snapshot.get("camera_id") if snapshot else None
            else:
                camera_id = target.camera_id
            if catalog_queries.current_camera_id(session, camera_id) != preset.camera_id:
                raise StorageError("CAMERA_MISMATCH", details={"camera_id": camera_id, "preset_camera_id": preset.camera_id},
                                   diagnostic=FailureEvidence("apply_camera_preset", "preset_camera_mismatch"))
            patch = {field: getattr(preset, field) for field in catalog_schemas.CaptureFields.model_fields
                     if getattr(preset, field) is not None}
            return catalog_service.update_resource(session, kind, ident, patch, None)
    return _apply(runtime, request.items, apply, "apply_camera_preset")
