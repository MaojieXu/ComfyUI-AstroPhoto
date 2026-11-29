"""Access AstroPhoto equipment through the authorized loopback HTTP API."""

import httpx
from fastmcp.exceptions import ToolError

from ..config import HTTP_TIMEOUT
from ..target import INSTANCE_HEADER, LocalTarget
from . import PREFIX, canonical_id, safe_fields


def valid_id(value):
    try:
        canonical_id(value)
    except ToolError:
        return False
    return True


def valid_record(value, kind):
    if not isinstance(value, dict) or not valid_id(value.get("id")):
        return False
    if kind == "equipment":
        return (value.get("equipment_type") in ("camera", "primary_optics", "optical_accessory", "filter", "other")
                and isinstance(value.get("name"), str) and isinstance(value.get("product_name"), str)
                and type(value.get("row_version")) is int and value["row_version"] > 0)
    if kind == "train":
        summary = value.get("summary")
        singles = ("camera_id", "primary_optics_id", "accessory_id")
        lists = ("filter_ids", "other_ids")
        return (value.get("status") in ("draft", "published", "archived", "deleted") and isinstance(value.get("name"), str)
                and all(field in value and (value[field] is None or valid_id(value[field])) for field in singles)
                and all(isinstance(value.get(field), list) and len(value[field]) <= 50
                        and all(valid_id(item) for item in value[field]) and len(set(value[field])) == len(value[field])
                        for field in lists)
                and isinstance(summary, dict)
                and all(field in summary and (summary[field] is None or isinstance(summary[field], str))
                        for field in ("camera", "primary_optics"))
                and all(isinstance(summary.get(field), list) and all(isinstance(item, str) for item in summary[field])
                        for field in ("accessories", "filters", "others"))
                and (summary["camera"] is None) == (value["camera_id"] is None)
                and (summary["primary_optics"] is None) == (value["primary_optics_id"] is None)
                and len(summary["accessories"]) == (0 if value["accessory_id"] is None else 1)
                and len(summary["filters"]) == len(value["filter_ids"])
                and len(summary["others"]) == len(value["other_ids"])
                and type(value.get("row_version")) is int
                and value["row_version"] > 0)
    return False


class EquipmentHTTP:
    def __init__(self, base_url, transport=None):
        self.base_url = base_url
        self.transport = transport

    async def get(self, path, kind, *, params=None, collection=False, paged=False, expected_instance=None):
        return await self.request("GET", path, kind, params=params, collection=collection, paged=paged,
                                  expected_instance=expected_instance)

    async def request(self, method, path, kind, *, params=None, collection=False, paged=False, body=None,
                      expected_instance=None):
        headers = {"X-AstroPhoto-Agent": "1"}
        base_url = self.base_url
        if isinstance(base_url, LocalTarget):
            base_url, identity = base_url.binding()
            if expected_instance is not None and identity != expected_instance:
                raise ToolError("TARGET_INSTANCE_MISMATCH: selected AstroPhoto instance changed")
            headers[INSTANCE_HEADER] = identity
        elif expected_instance is not None:
            headers[INSTANCE_HEADER] = expected_instance
        async with httpx.AsyncClient(base_url=base_url, timeout=HTTP_TIMEOUT, transport=self.transport,
                                     trust_env=False, follow_redirects=False) as client:
            try:
                request = client.build_request(method, PREFIX + path, params=params, headers=headers, json=body)
            except (ValueError, TypeError, RecursionError):
                raise ToolError("INVALID_REQUEST: AstroPhoto requires serializable JSON fields") from None
            try:
                response = await client.send(request)
                response.raise_for_status()
            except httpx.HTTPStatusError:
                code = "HTTP_ERROR"
                fields = {}
                try:
                    payload = response.json()
                    if isinstance(payload, dict) and isinstance(payload.get("error"), dict):
                        candidate = payload["error"].get("code")
                        if (isinstance(candidate, str) and candidate.isascii() and candidate.replace("_", "").isalnum()):
                            code = candidate[:80]
                        fields = safe_fields(payload["error"].get("details"))
                except (ValueError, RecursionError):
                    pass
                if code == "EQUIPMENT_VALIDATION_FAILED" and fields.get("name") == "duplicate":
                    code = "NAME_ALREADY_EXISTS"
                elif fields.get("after") == "invalid_cursor":
                    code = "INVALID_CURSOR"
                elif code in ("EQUIPMENT_VERSION_CONFLICT", "DRAFT_VERSION_CONFLICT", "REVISION_CONFLICT"):
                    code = "VERSION_CONFLICT"
                elif "archived_equipment" in fields.values():
                    code = "EQUIPMENT_ARCHIVED"
                elif code == "EQUIPMENT_VALIDATION_FAILED":
                    code = "INVALID_ARGUMENT"
                suffix = "".join(f" {key}={value}" for key, value in sorted(fields.items()))
                raise ToolError(f"{code}: AstroPhoto HTTP {response.status_code}{suffix}") from None
            except httpx.TimeoutException as exc:
                raise ToolError("TIMEOUT: AstroPhoto did not respond in time") from exc
            except httpx.HTTPError as exc:
                raise ToolError("NETWORK_ERROR: AstroPhoto could not be reached") from exc
        if method == "DELETE":
            if response.status_code != 204:
                raise ToolError("INVALID_RESPONSE: AstroPhoto returned an unexpected deletion response")
            return {"id": path.rsplit("/", 1)[-1], "deleted": True}
        try:
            result = response.json()
        except (ValueError, RecursionError) as exc:
            raise ToolError("INVALID_RESPONSE: AstroPhoto returned invalid JSON") from exc
        if collection:
            records = result.get("items") if isinstance(result, dict) else None
            valid = isinstance(records, list) and all(valid_record(item, kind) for item in records)
            if paged:
                valid = (valid and "next" in result and type(result.get("total")) is int
                         and result["total"] >= len(records))
                if valid and result["next"] is not None:
                    valid = isinstance(result["next"], str) and 1 <= len(result["next"]) <= 4096
        else:
            valid = valid_record(result, kind)
            if valid and kind == "equipment":
                usage = result.get("usage_summary")
                valid = (isinstance(usage, list) and all(isinstance(item, dict) and valid_id(item.get("train_id"))
                         and isinstance(item.get("name"), str) and bool(item["name"]) for item in usage))
        if not valid:
            raise ToolError("INVALID_RESPONSE: AstroPhoto returned an unexpected equipment DTO")
        return result
