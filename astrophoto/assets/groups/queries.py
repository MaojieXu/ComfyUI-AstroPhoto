"""Read import group membership and its distribution across workspaces."""

from sqlalchemy import func, select

from ...database.catalog_models import Subframe, SubframeCollection
from ...database.models import AssetLocation, StorageLocation


def group_summaries(session):
    counts = session.execute(
        select(SubframeCollection.id, SubframeCollection.revision, SubframeCollection.name, SubframeCollection.frame_type,
               StorageLocation.id, StorageLocation.name, func.count(Subframe.id))
        .select_from(SubframeCollection)
        .outerjoin(Subframe, SubframeCollection.id == Subframe.collection_id)
        .outerjoin(AssetLocation, AssetLocation.asset_id == Subframe.id)
        .outerjoin(StorageLocation, StorageLocation.id == AssetLocation.workspace_id)
        .group_by(SubframeCollection.id, StorageLocation.id)
        .order_by(SubframeCollection.id, StorageLocation.name, StorageLocation.id)
    )
    groups = {}
    for group_id, revision, name, frame_type, location_id, location_name, count in counts:
        group = groups.setdefault(group_id, {"id": group_id, "revision": revision, "name": name,
                                             "frame_type": frame_type, "count": 0, "workspaces": []})
        group["count"] += count
        if location_id is not None:
            group["workspaces"].append({"id": location_id, "name": location_name, "count": count})
    return list(groups.values())
