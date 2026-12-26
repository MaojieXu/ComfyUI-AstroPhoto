"""Equipment snapshots and reverse lookups used by Asset operations."""

from typing import Literal

from sqlalchemy import ColumnElement, or_
from sqlalchemy.orm import Session

from ....core.constants import DEFAULT_PAGE_ITEM_COUNT
from ....domain.equipment import EquipmentTypeKind
from ...models import EquipmentSetupRecord
from ...models.assets import MediaAssetRecord
from ..equipment.setups import load_setup_members
from ..pagination import RepositoryPageResult
from .projections import EquipmentBasisSnapshot
from .queries import get_matching_asset_count, load_asset_id_page

type EquipmentUsageKind = EquipmentTypeKind | Literal["equipment_setup"]


def load_equipment_basis(
    database_read_session: Session,
    equipment_setup_id: int | None = None,
) -> EquipmentBasisSnapshot:
    """Load the selected equipment setup and its ordered member rows.

    Args:
        database_read_session: Caller-owned database session.
        equipment_setup_id: Optional equipment setup identifier.

    Returns:
        Current setup record and its ordered member rows keyed by setup ID.
    """
    equipment_setup_record = database_read_session.get(EquipmentSetupRecord, equipment_setup_id) if equipment_setup_id is not None else None
    if equipment_setup_record is None:
        return EquipmentBasisSnapshot(
            equipment_setup_record=None,
            equipment_setup_members_by_id={},
        )
    equipment_setup_members = load_setup_members(database_read_session, [equipment_setup_record.equipment_profile_id])
    return EquipmentBasisSnapshot(
        equipment_setup_record=equipment_setup_record,
        equipment_setup_members_by_id=equipment_setup_members,
    )


def _build_equipment_asset_predicate(
    usage_equipment_kind: EquipmentUsageKind,
    equipment_record_id: int,
) -> ColumnElement[bool]:
    """Build the shared direct or captured equipment usage predicate.

    Args:
        usage_equipment_kind: Equipment type or setup usage category.
        equipment_record_id: Device or setup identifier to match.

    Returns:
        SQL predicate matching direct columns or captured equipment snapshots.
    """
    if usage_equipment_kind == "equipment_setup":
        return or_(
            MediaAssetRecord.equipment_setup_id == equipment_record_id,
            MediaAssetRecord.media_asset_equipment_snapshot.contains({"setup": {"id": equipment_record_id}}),
        )
    direct_asset_column = {
        "camera": MediaAssetRecord.media_asset_camera_id,
        "primary_optics": MediaAssetRecord.primary_optics_id,
        "filter": MediaAssetRecord.media_asset_filter_id,
    }.get(usage_equipment_kind)
    equipment_asset_predicates = [
        MediaAssetRecord.media_asset_equipment_snapshot.contains(
            {
                "members": [
                    {
                        "id": equipment_record_id,
                        "equipment_type": usage_equipment_kind,
                    }
                ]
            }
        )
    ]
    if direct_asset_column is not None:
        equipment_asset_predicates.append(direct_asset_column == equipment_record_id)
    return or_(*equipment_asset_predicates)


def get_equipment_asset_reference_count(
    database_read_session: Session,
    usage_equipment_kind: EquipmentUsageKind,
    equipment_record_id: int,
) -> int:
    """Count assets that directly or historically reference a device or setup.

    Args:
        database_read_session: Session used for the count, including under the deletion lock.
        usage_equipment_kind: Equipment type or setup usage category.
        equipment_record_id: Device or setup identifier to match.

    Returns:
        Number of matching asset records.
    """
    usage_asset_predicate = _build_equipment_asset_predicate(usage_equipment_kind, equipment_record_id)
    return get_matching_asset_count(database_read_session, usage_asset_predicate)


def list_equipment_usage_assets(
    database_read_session: Session,
    usage_equipment_kind: EquipmentUsageKind,
    equipment_record_id: int,
    *,
    after_asset_id: int | None = None,
    maximum_item_count: int = DEFAULT_PAGE_ITEM_COUNT,
) -> RepositoryPageResult[MediaAssetRecord, int]:
    """List assets that reference a device or setup directly or in a capture snapshot.

    Args:
        database_read_session: Caller-owned database session.
        usage_equipment_kind: Equipment type or setup usage category.
        equipment_record_id: Device or setup identifier to match.
        after_asset_id: Exclusive asset identifier cursor.
        maximum_item_count: Maximum assets returned in one page.

    Returns:
        Full match count together with one ordered asset page.
    """
    usage_asset_predicate = _build_equipment_asset_predicate(usage_equipment_kind, equipment_record_id)
    return load_asset_id_page(
        database_read_session,
        usage_asset_predicate,
        matched_asset_count=get_matching_asset_count(database_read_session, usage_asset_predicate),
        maximum_item_count=maximum_item_count,
        after_asset_id=after_asset_id,
    )
