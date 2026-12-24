"""Business operations are never registered as directly callable MCP tools."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from pydantic import ValidationError

from ..core.errors.catalog import ApplicationErrorCode
from ..core.errors.details import build_validation_failure
from ..core.errors.exceptions import AstroPhotoError
from ..core.receipts import CommittedWriteReceipt
from ..schemas.common import InputModel, OutputModel
from .references import References, reference_schema


class PublicTool(StrEnum):
    GUIDE = "usage_guide"
    CATEGORIES = "list_tool_categories"
    DESCRIBE = "list_category_tools"
    CALL = "call_tool"


ENTRIES = frozenset(PublicTool)


@dataclass(frozen=True)
class ImageReply:
    png: bytes
    metadata: OutputModel | dict[str, object]


@dataclass(frozen=True, slots=True, kw_only=True)
class Operation[T: InputModel]:
    name: str
    category: str
    description: str
    parameters: type[T]
    output: type[OutputModel]
    execute: Callable[[T], OutputModel | CommittedWriteReceipt | ImageReply]
    read_only: bool
    visible: Callable[[], bool]
    allowed: Callable[[], bool]
    raw_fields: frozenset[str] = frozenset()


class Catalog:
    def __init__(
        self, categories: dict[str, str], operations: Sequence[Operation[Any]], *, instance: Callable[[], str | None] = lambda: None
    ) -> None:
        self._instance = instance
        self._references = References()
        self._categories = categories.copy()
        self._operations: dict[str, Operation[Any]] = {}
        for op in operations:
            if not op.name.strip() or not op.category.strip() or op.category not in categories:
                raise ValueError("Missing operation or category")
            if op.name in ENTRIES or op.name in self._operations:
                raise ValueError(f"Duplicate or reserved operation name: {op.name}")
            self._operations[op.name] = op

    def available(self) -> list[dict[str, str]]:
        visible = {op.category for op in self._operations.values() if op.visible()}
        return [{"name": name, "description": desc} for name, desc in self._categories.items() if name in visible]

    def describe(self, category: str, names: list[str] | None = None, *, include_output: bool = False) -> dict[str, object]:
        visible = {name: op for name, op in self._operations.items() if op.category == category and op.visible()}
        if not visible:
            raise AstroPhotoError(ApplicationErrorCode.UNKNOWN_CATEGORY)
        if names is not None and any(name not in visible for name in names):
            raise AstroPhotoError(ApplicationErrorCode.UNKNOWN_TOOL)
        tools = []
        for name in visible if names is None else names:
            op = visible[name]
            item: dict[str, object] = {"name": name, "description": op.description}
            if names is None:
                item["readOnly"] = op.read_only
            else:
                item["inputSchema"] = reference_schema(op.parameters.model_json_schema(), output=False, raw_fields=op.raw_fields)
                if include_output:
                    item["outputSchema"] = reference_schema(op.output.model_json_schema(mode="serialization"), output=True)
                item["annotations"] = {"readOnlyHint": op.read_only, "openWorldHint": False}
            tools.append(item)
        return {"category": category, "tools": tools}

    def parameter_fields(self, name: str) -> frozenset[str]:
        op = self._operations.get(name)
        return frozenset(op.parameters.model_fields) if op is not None else frozenset()

    def call(self, name: str, arguments: dict[str, object]) -> dict[str, object] | ImageReply:
        op = self._operations.get(name)
        if op is None or not op.visible():
            raise AstroPhotoError(ApplicationErrorCode.UNKNOWN_TOOL)
        if not op.allowed():
            raise AstroPhotoError(ApplicationErrorCode.UNAUTHORIZED_STORAGE_OPERATION)
        instance = self._instance()
        params = validate(op.parameters, self._references.decode(arguments, instance, raw_fields=op.raw_fields))
        result = op.execute(params)
        confirmed = result if isinstance(result, CommittedWriteReceipt) else None
        try:
            output = op.output.model_validate(
                result.metadata if isinstance(result, ImageReply) else confirmed.confirmed_write_result if confirmed else result
            )
            data = output.model_dump(mode="json", by_alias=True, warnings="error")
            encoded = self._references.encode(data, instance)
            return ImageReply(result.png, encoded) if isinstance(result, ImageReply) else encoded
        except Exception as exc:
            if confirmed:
                raise confirmed.build_receipt_error() from exc
            raise


def validate[T: InputModel](model: type[T], data: dict[str, object]) -> T:
    try:
        return model.model_validate(data)
    except ValidationError as exc:
        raise build_validation_failure(model, exc) from exc
