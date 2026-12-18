"""Business operations are never registered as directly callable MCP tools."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from enum import StrEnum

from pydantic import ValidationError

from ..core.error_catalog import ErrorCode
from ..core.errors import AstroPhotoError
from ..core.receipts import Committed
from ..schemas.common import InputModel, OutputModel


class PublicTool(StrEnum):
    GUIDE = "usage_guide"
    CATEGORIES = "list_tool_categories"
    DESCRIBE = "list_category_tools"
    CALL = "call_tool"


ENTRIES = frozenset(PublicTool)


@dataclass(frozen=True, slots=True, kw_only=True)
class Operation[T: InputModel]:
    name: str
    category: str
    description: str
    parameters: type[T]
    output: type[OutputModel]
    execute: Callable[[T], OutputModel | Committed]
    read_only: bool
    visible: Callable[[], bool]
    allowed: Callable[[], bool]


class Catalog:
    def __init__(self, categories: dict[str, str], operations: Sequence[Operation]) -> None:
        self._categories = categories.copy()
        self._operations: dict[str, Operation] = {}
        for op in operations:
            if not op.name.strip() or not op.category.strip() or op.category not in categories:
                raise ValueError("Missing operation or category")
            if op.name in ENTRIES or op.name in self._operations:
                raise ValueError(f"Duplicate or reserved operation name: {op.name}")
            op.parameters.model_json_schema()
            op.output.model_json_schema(mode="serialization")
            self._operations[op.name] = op

    def available(self) -> list[dict[str, str]]:
        visible = {op.category for op in self._operations.values() if op.visible()}
        return [{"name": name, "description": desc} for name, desc in self._categories.items() if name in visible]

    def describe(self, category: str) -> dict[str, object]:
        tools = [
            {
                "name": name,
                "description": op.description,
                "inputSchema": op.parameters.model_json_schema(),
                "outputSchema": op.output.model_json_schema(mode="serialization"),
                "annotations": {"readOnlyHint": op.read_only, "openWorldHint": False},
            }
            for name, op in self._operations.items()
            if op.category == category and op.visible()
        ]
        if not tools:
            raise AstroPhotoError(ErrorCode.UNKNOWN_CATEGORY)
        return {"category": category, "tools": tools}

    def call(self, name: str, arguments: dict[str, object]) -> dict[str, object]:
        op = self._operations.get(name)
        if op is None or not op.visible():
            raise AstroPhotoError(ErrorCode.UNKNOWN_TOOL)
        if not op.allowed():
            raise AstroPhotoError(ErrorCode.UNAUTHORIZED_STORAGE_OPERATION)
        params = validate(op.parameters, arguments)
        result = op.execute(params)
        confirmed = result if isinstance(result, Committed) else None
        try:
            output = op.output.model_validate(confirmed.result if confirmed else result)
            return output.model_dump(mode="json", by_alias=True, warnings="error")
        except Exception as exc:
            if confirmed:
                raise confirmed.invalid_receipt() from exc
            raise


def validate[T: InputModel](model: type[T], data: dict[str, object]) -> T:
    try:
        return model.model_validate(data)
    except ValidationError as exc:
        issue = exc.errors(include_input=False, include_context=False, include_url=False)[0]
        key = issue["loc"][0] if issue["loc"] else None
        details = {"validation_type": issue["type"]}
        if isinstance(key, str) and key in model.model_fields:
            details["field"] = key
        raise AstroPhotoError(ErrorCode.INVALID_REQUEST, details=details) from exc
