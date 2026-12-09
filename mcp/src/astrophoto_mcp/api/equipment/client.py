"""Equipment API transport and name resolution."""

from fastmcp.exceptions import ToolError
from pydantic import ValidationError

from ...protocol.naming import key
from ..errors import HostResponseError
from ..http import PREFIX, PublicHTTP
from .models import (EquipmentDetail, EquipmentRecord, EquipmentUpdateResult, Impact, Page, Preset,
                     PresetResult, Records, TrainRecord, TrainUpdateResult)

IMPACT_TARGETS = {"equipment_impact": EquipmentDetail, "train_impact": TrainRecord, "preset_impact": Preset}


class EquipmentAPI(PublicHTTP):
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
            suffix = "".join(f" {name}={value}" for name, value in sorted(fields.items()))
            if exc.request_id:
                suffix += f" request_id={exc.request_id}"
            if exc.event_id:
                suffix += f" event_id={exc.event_id}"
            raise HostResponseError(f"{code}: AstroPhoto HTTP {exc.status}{suffix}", exc.status,
                                   code=code, fields=fields,
                                   request_id=exc.request_id, event_id=exc.event_id) from None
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
        elif kind in IMPACT_TARGETS:
            model = Impact[IMPACT_TARGETS[kind]]
        else:
            item_type = (EquipmentRecord if collection else EquipmentDetail) if kind == "equipment" else TrainRecord
            model = (Page[item_type] if paged else Records[item_type]) if collection else item_type
        try:
            validated = model.model_validate(result)
            if kind in IMPACT_TARGETS:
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


def member_fields(values):
    wire_fields = {"camera": "camera_name", "primary_optics": "primary_optics_name",
                   "accessory": "accessory_name", "filters": "filter_names", "other": "other_names"}
    return {wire_fields[name]: value for name, value in values.items()}
