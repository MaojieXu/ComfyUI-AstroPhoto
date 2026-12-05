"""Access AstroPhoto equipment through the authorized loopback HTTP API."""

from typing import Annotated, Literal
from unicodedata import normalize

from fastmcp.exceptions import ToolError
from pydantic import Field, StrictInt, StrictStr, ValidationError, model_validator

from .contracts import CanonicalID, HTTPModel, Nonempty
from .errors import HostResponseError
from .transport import PREFIX, PublicHTTP


Version = Annotated[StrictInt, Field(ge=1)]
Kind = Literal["camera", "primary_optics", "optical_accessory", "filter", "other"]


class EquipmentRecord(HTTPModel):
    id: CanonicalID
    equipment_type: Kind
    name: StrictStr
    product_name: StrictStr
    row_version: Version


class EquipmentUsage(HTTPModel):
    train_id: CanonicalID
    name: Nonempty


class EquipmentDetail(EquipmentRecord):
    usage_summary: list[EquipmentUsage]


class TrainSummary(HTTPModel):
    camera: StrictStr | None
    primary_optics: StrictStr | None
    accessories: list[StrictStr]
    filters: list[StrictStr]
    others: list[StrictStr]


class TrainRecord(HTTPModel):
    id: CanonicalID
    name: StrictStr
    status: Literal["draft", "published", "archived", "deleted"]
    row_version: Version
    camera_id: CanonicalID | None
    primary_optics_id: CanonicalID | None
    accessory_id: CanonicalID | None
    filter_ids: Annotated[list[CanonicalID], Field(max_length=50)]
    other_ids: Annotated[list[CanonicalID], Field(max_length=50)]
    summary: TrainSummary

    @model_validator(mode="after")
    def consistent_members(self):
        summary = self.summary
        if (len(set(self.filter_ids)) != len(self.filter_ids) or len(set(self.other_ids)) != len(self.other_ids)
                or (summary.camera is None) != (self.camera_id is None)
                or (summary.primary_optics is None) != (self.primary_optics_id is None)
                or len(summary.accessories) != int(self.accessory_id is not None)
                or len(summary.filters) != len(self.filter_ids)
                or len(summary.others) != len(self.other_ids)):
            raise ValueError("train summary does not match member identifiers")
        return self


class Records[T: HTTPModel](HTTPModel):
    items: list[T]


class Page[T: HTTPModel](Records[T]):
    total: Annotated[StrictInt, Field(ge=0)]
    next: Annotated[StrictStr, Field(min_length=1, max_length=4096)] | None

    @model_validator(mode="after")
    def count_items(self):
        if self.total < len(self.items):
            raise ValueError("page total is less than returned records")
        return self


class EquipmentHTTP(PublicHTTP):
    async def get(self, path, kind, *, params=None, collection=False, paged=False, expected_instance=None):
        return await self.request("GET", path, kind, params=params, collection=collection, paged=paged,
                                  expected_instance=expected_instance)

    async def request(self, method, path, kind, *, params=None, collection=False, paged=False, body=None,
                      expected_instance=None):
        try:
            response = await self._response(method, PREFIX + path, params=params, body=body,
                                            expected_instance=expected_instance)
        except HostResponseError as exc:
            code = exc.code
            fields = exc.fields
            if code == "EQUIPMENT_VALIDATION_FAILED" and fields.get("name") == "duplicate":
                code = "NAME_ALREADY_EXISTS"
            elif fields.get("after") == "invalid_cursor":
                code = "INVALID_CURSOR"
            elif code in ("EQUIPMENT_VERSION_CONFLICT", "DRAFT_VERSION_CONFLICT", "REVISION_CONFLICT"):
                code = "VERSION_CONFLICT"
            elif "archived_equipment" in fields.values():
                code = "EQUIPMENT_ARCHIVED"
            elif kind == "train" and "missing_equipment" in fields.values():
                code = "NAME_NOT_FOUND"
            elif kind == "train" and "duplicate" in fields.values():
                code = "DUPLICATE_MEMBER"
            elif code == "EQUIPMENT_VALIDATION_FAILED":
                code = "INVALID_ARGUMENT"
            suffix = "".join(f" {key}={value}" for key, value in sorted(fields.items()))
            raise ToolError(f"{code}: AstroPhoto HTTP {exc.status}{suffix}") from None
        if method == "DELETE":
            if response.status_code != 204:
                raise ToolError("INVALID_RESPONSE: AstroPhoto returned an unexpected deletion response")
            return {"id": path.rsplit("/", 1)[-1], "deleted": True}
        result = self.json_object(response)
        if kind == "equipment":
            item_type = EquipmentRecord if collection else EquipmentDetail
        else:
            item_type = TrainRecord
        model = (Page[item_type] if paged else Records[item_type]) if collection else item_type
        try:
            model.model_validate(result)
        except ValidationError:
            raise ToolError("INVALID_RESPONSE: AstroPhoto returned an unexpected equipment DTO") from None
        return result


def key(name):
    return normalize('NFC', name.strip().casefold())


async def listing(api, kind, query='', archive='active', sort='name_asc', cursor=None, limit=50, equipment_type=None, expected_instance=None, *, exact_name=None):
    params = {'q': query, 'archived': {'active': 'false', 'archived': 'true', 'all': 'all'}[archive],
              'sort': sort, 'limit': str(limit)}
    if equipment_type is not None:
        params['type'] = equipment_type
    if cursor is not None:
        params['after'] = cursor
    if exact_name is not None:
        params['exact_name'] = exact_name
    return await api.get('equipment' if kind == 'equipment' else 'optical-trains', kind,
                         params=params, collection=True, paged=True,
                         **({'expected_instance': expected_instance} if expected_instance else {}))


async def resolve(api, kind, name, *, archived=False, expected_instance=None):
    options = {"expected_instance": expected_instance} if expected_instance is not None else {}
    result = await listing(api, kind, archive="all" if archived else "active", limit=2, exact_name=name, **options)
    rows = result["items"]
    if result["next"] is not None or result["total"] != len(rows) or len(rows) > 1:
        raise ToolError("INVALID_RESPONSE: equipment exact-name search is not unique")
    if not rows:
        raise ToolError(f"NAME_NOT_FOUND: {name}")
    item = rows[0]
    path = ("equipment/" if kind == "equipment" else "optical-trains/") + item["id"]
    detail = await api.get(path, kind, **options)
    if detail["id"] != item["id"] or (kind == "equipment" and detail["equipment_type"] != item["equipment_type"]):
        raise ToolError("INVALID_RESPONSE: equipment detail does not match the listed identity")
    if key(detail["name"]) != key(item["name"]):
        raise ToolError("VERSION_CONFLICT: equipment changed while resolving; query again")
    return detail
