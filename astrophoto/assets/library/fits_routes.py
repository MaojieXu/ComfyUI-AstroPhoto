"""List registered FITS inputs for workflow widgets."""

from typing import Literal

from ...api.contract import CanonicalId, OutputModel, QueryModel, RouteSpec
from .service import frame_assets


class FitsQuery(QueryModel):
    after: CanonicalId | Literal[""] = ""


class FitsAsset(OutputModel):
    id: CanonicalId
    name: str


class FitsPage(OutputModel):
    assets: list[FitsAsset]
    next: CanonicalId | None


def frames(storage, call):
    return frame_assets(storage, call.query.after)


def routes():
    return [RouteSpec("GET", "/fits/assets", frames, group="library", auth="storage",
                      query_model=FitsQuery, response_model=FitsPage)]
