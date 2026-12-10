"""Resolve catalog assets and registered subframes by name."""

from typing import Literal

from ...api.contract import InputModel, OutputModel
from ...core.errors import StorageError
from ...database.catalog_models import AssetName, ImageResult, SubframeCollection, Video
from ..catalog import queries as catalog_queries, schemas as catalog_schemas
from ..catalog.rules import name_key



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
