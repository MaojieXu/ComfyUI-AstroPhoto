"""Access AstroPhoto equipment through the authorized loopback HTTP API."""

from typing import Annotated, Literal
from unicodedata import normalize

from fastmcp.exceptions import ToolError
from pydantic import Field, StrictBool, StrictInt, StrictStr, ValidationError, model_validator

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


class Preset(HTTPModel):
    id: CanonicalID
    camera_id: CanonicalID
    exposure_seconds: float | None
    iso: float | None
    gain: float | None
    offset: float | None
    binning: StrictStr | None
    readout_mode: StrictStr | None
    temperature_c: float | None
    created_at_utc: StrictStr


class PresetResult(HTTPModel):
    preset: Preset
    created: StrictBool


class EquipmentUpdateResult(HTTPModel):
    before: EquipmentDetail
    after: EquipmentDetail
    changed: list[StrictStr]
    cleared: list[StrictStr]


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


class TrainUpdateResult(HTTPModel):
    before: TrainRecord
    after: TrainRecord
    changed: list[StrictStr]
    cleared: list[StrictStr]


class ImpactTrain(HTTPModel):
    id: CanonicalID
    name: StrictStr
    row_version: Version


class ImpactAsset(HTTPModel):
    id: CanonicalID
    kind: StrictStr
    name: StrictStr
    revision: Version


class ImpactAttribute(HTTPModel):
    asset_id: CanonicalID
    revision: Version


class ImpactReferences(HTTPModel):
    trains: list[ImpactTrain]
    assets: list[ImpactAsset]
    attributes: list[ImpactAttribute]
    presets: list[Preset]


class Impact[T: HTTPModel](HTTPModel):
    target: T
    references: ImpactReferences
    token: Annotated[StrictStr, Field(pattern=r"^[0-9a-f]{64}$")]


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
        if kind == "presets":
            model = Records[Preset]
        elif kind == "preset_result":
            model = PresetResult
        elif kind == "equipment_update":
            model = EquipmentUpdateResult
        elif kind == "train_update":
            model = TrainUpdateResult
        elif kind in ("equipment_impact", "train_impact", "preset_impact"):
            model = Impact[{"equipment_impact": EquipmentDetail, "train_impact": TrainRecord,
                            "preset_impact": Preset}[kind]]
        else:
            item_type = (EquipmentRecord if collection else EquipmentDetail) if kind == "equipment" else TrainRecord
            model = (Page[item_type] if paged else Records[item_type]) if collection else item_type
        try:
            validated = model.model_validate(result)
            if kind in ("equipment_impact", "train_impact", "preset_impact"):
                parts = path.split("/")
                target_id = parts[-2]
                if validated.target.id != target_id or (kind == "preset_impact" and validated.target.camera_id != parts[1]):
                    raise ValueError("impact target does not match request")
            if kind in ("equipment_update", "train_update"):
                if (validated.before.id != validated.after.id or key(validated.before.name) != key(body["name"])
                        or len(validated.changed) != len(set(validated.changed))
                        or len(validated.cleared) != len(set(validated.cleared))
                        or not set(validated.cleared) <= set(validated.changed)):
                    raise ValueError("invalid updated resource receipt")
            if kind in ("presets", "preset_result"):
                camera_id = path.split("/")[1]
                presets = validated.items if kind == "presets" else [validated.preset]
                if any(preset.camera_id != camera_id for preset in presets):
                    raise ValueError("preset camera does not match request")
        except (ValidationError, ValueError):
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
    path = "equipment/resolve" if kind == "equipment" else "optical-trains/resolve"
    item = await api.request("POST", path, kind, body={"name": name, "include_archived": archived},
                             expected_instance=expected_instance)
    if key(item["name"]) != key(name):
        raise ToolError("INVALID_RESPONSE: equipment resolve returned a different name")
    return item
