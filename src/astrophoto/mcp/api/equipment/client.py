"""Equipment API transport and name resolution."""

from fastmcp.exceptions import ToolError
from pydantic import ValidationError

from ...protocol.naming import key
from ..errors import HostResponseError
from ..http import PREFIX, PublicHTTP
from .models import EquipmentDetail, EquipmentRecord, Impact, Page, Records, TrainRecord

IMPACT_TARGETS = {"equipment_impact": EquipmentDetail, "train_impact": TrainRecord}


def equipment_error_code(code: str | None, fields: dict[str, str], kind: str) -> str | None:
    """Map equipment service errors to the public MCP codes."""
    if code == "EQUIPMENT_VALIDATION_FAILED" and fields.get("name") == "duplicate":
        return "NAME_ALREADY_EXISTS"
    if fields.get("after") == "invalid_cursor":
        return "INVALID_CURSOR"
    if code in ("EQUIPMENT_VERSION_CONFLICT", "DRAFT_VERSION_CONFLICT", "REVISION_CONFLICT"):
        return "VERSION_CONFLICT"
    if kind == "train" and "missing_equipment" in fields.values():
        return "NAME_NOT_FOUND"
    if kind == "train" and "duplicate" in fields.values():
        return "DUPLICATE_MEMBER"
    if code == "EQUIPMENT_VALIDATION_FAILED":
        return "INVALID_ARGUMENT"
    return code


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
            fields = exc.fields
            code = equipment_error_code(exc.code, fields, kind)
            suffix = "".join(f" {name}={value}" for name, value in sorted(fields.items()))
            suffix += "".join(f" {name}={value}" for name, value in exc.evidence.items())
            if exc.request_id:
                suffix += f" request_id={exc.request_id}"
            raise HostResponseError(f"{code}: AstroPhoto HTTP {exc.status}{suffix}", exc.status,
                                   code=code, fields=fields,
                                   request_id=exc.request_id, evidence=exc.evidence) from None
        if method == "DELETE":
            if response.status_code != 204:
                raise ToolError("INVALID_RESPONSE: AstroPhoto returned an unexpected deletion response")
            return {"id": path.rsplit("/", 1)[-1], "deleted": True}
        result = self.json_object(response)
        if kind in IMPACT_TARGETS:
            model = Impact[IMPACT_TARGETS[kind]]
        else:
            item_type = (EquipmentRecord if collection else EquipmentDetail) if kind == "equipment" else TrainRecord
            model = (Page[item_type] if paged else Records[item_type]) if collection else item_type
        try:
            validated = model.model_validate(result)
            if kind in IMPACT_TARGETS:
                parts = path.split("/")
                target_id = parts[-2]
                if validated.target.id != target_id:
                    raise ValueError("impact target does not match request")
        except (ValidationError, ValueError):
            raise ToolError("INVALID_RESPONSE: AstroPhoto returned an unexpected equipment DTO") from None
        return result


async def listing(api, kind, query='', sort='name_asc', cursor=None, limit=50, equipment_type=None, expected_instance=None, *, exact_name=None):
    params = {'q': query, 'sort': sort, 'limit': str(limit)}
    if equipment_type is not None:
        params['type'] = equipment_type
    if cursor is not None:
        params['after'] = cursor
    if exact_name is not None:
        params['exact_name'] = exact_name
    return await api.get('equipment' if kind == 'equipment' else 'optical-trains', kind,
                         params=params, collection=True, paged=True,
                         **({'expected_instance': expected_instance} if expected_instance else {}))


async def resolve(api, kind, name, *, expected_instance=None):
    path = "equipment/resolve" if kind == "equipment" else "optical-trains/resolve"
    item = await api.request("POST", path, kind, body={"name": name},
                             expected_instance=expected_instance)
    if key(item["name"]) != key(name):
        raise ToolError("INVALID_RESPONSE: equipment resolve returned a different name")
    return item


def member_fields(values):
    wire_fields = {"camera": "camera_name", "primary_optics": "primary_optics_name",
                   "accessory": "accessory_name", "filters": "filter_names", "other": "other_names"}
    return {wire_fields[name]: value for name, value in values.items()}
