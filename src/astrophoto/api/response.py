"""Serialize public JSON results before constructing the aiohttp response."""

import json
from collections.abc import Callable

from aiohttp import web
from pydantic import TypeAdapter

from ..core.receipts import CommittedWriteReceipt
from ..schemas.common import OutputModel
from .errors import internal_error

type ResultStatus = int | Callable[[dict[str, object]], int]


def encode_result(result: object, adapter: TypeAdapter[OutputModel] | None, status: ResultStatus, request_id: str) -> tuple[int, bytes]:
    confirmed = result if isinstance(result, CommittedWriteReceipt) else None
    try:
        if status == 204:
            return 204, b""
        if adapter is None:
            raise ValueError("JSON response model required")
        value = adapter.validate_python(confirmed.confirmed_write_result if confirmed else result, extra="ignore")
        public = adapter.dump_python(value, mode="json", by_alias=True, exclude_unset=True, warnings="error")
        code = status(public) if callable(status) else status
        if not 200 <= code < 300:
            raise ValueError("Expected a success status")
        if code == 204:
            return code, b""
        payload = {**public, "request_id": request_id}
        return code, json.dumps(payload, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf-8")
    except Exception as exc:
        if confirmed:
            raise confirmed.build_receipt_error() from exc
        raise internal_error("serialize_response") from exc


def json_response(status: int, body: bytes) -> web.Response:
    if status == 204:
        return web.Response(status=status)
    return web.Response(status=status, body=body, content_type="application/json", charset="utf-8")
