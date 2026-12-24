"""One display-only image size for cards and details."""

from aiohttp import web
from pydantic import field_validator

from ...schemas.common import IdPath, QueryModel, ResourceId
from ..dependencies import RequestContext, Scope, require_services
from ..middleware.security import AccessPolicy, BrowserTarget
from ..pixels import pixel_response
from ..request import RequestData, invalid
from ..router import NativeResponse, NativeRoute
from .asset_queries import _decimal


class PreviewQuery(QueryModel):
    expected_version: ResourceId
    file_id: ResourceId | None = None

    @field_validator("expected_version", "file_id", mode="before")
    @classmethod
    def parse_id(cls, value, info):
        return _decimal(value, info.field_name)


async def preview(request: web.Request, ctx: RequestContext, response: NativeResponse) -> web.Response:
    if request.can_read_body:
        raise invalid("body", "unexpected")
    data = RequestData(dict(request.match_info), tuple(request.query.items()), b"").parse(
        path_model=IdPath, query_model=PreviewQuery, body_model=None, required=False, agent=ctx.caller.agent
    )
    frame = await require_services(ctx).asset_preview_service.load_asset_preview(
        data.path.id,
        data.query.expected_version,
        data.query.file_id,
        is_request_connected=lambda: request.transport is not None and not request.transport.is_closing(),
    )
    return pixel_response(frame)


def routes() -> list[NativeRoute]:
    return [
        NativeRoute(
            method="GET",
            path="/assets/{id}/preview",
            action=preview,
            policy=AccessPolicy.LIBRARY,
            target=BrowserTarget.STORAGE,
            scope=Scope.STORAGE,
        )
    ]
