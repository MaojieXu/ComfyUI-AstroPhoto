"""Persist the library's disk assignments independently of live drive availability."""

from sqlalchemy import CheckConstraint, ForeignKey, Index, Text, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from .base import DatabaseMappingBase, RecordTimestampMixin


class ArchivePolicyRecord(RecordTimestampMixin, DatabaseMappingBase):
    """One library's opt-in policy. The machine codec lives in system settings."""

    __tablename__ = "archive_policies"
    __table_args__ = (
        CheckConstraint("archive_policy_id=1 AND archive_idle_days>0 AND policy_row_version>0", name="ck_archive_policies_bounds"),
    )

    archive_policy_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    archive_idle_days: Mapped[int]
    is_auto_archive_enabled: Mapped[bool]
    is_idle_required: Mapped[bool]
    policy_row_version: Mapped[int] = mapped_column(default=1)


class StorageVolumeRecord(RecordTimestampMixin, DatabaseMappingBase):
    """Keep exactly one free-space reserve per device in the current library."""

    __tablename__ = "storage_volumes"
    __table_args__ = (
        UniqueConstraint("storage_device_key", name="uq_storage_volumes_device"),
        CheckConstraint("volume_reserved_bytes >= 0", name="ck_storage_volumes_reserved_bytes"),
        CheckConstraint("volume_row_version > 0", name="ck_storage_volumes_version"),
    )

    storage_volume_id: Mapped[int] = mapped_column(primary_key=True)
    storage_device_key: Mapped[str]
    volume_reserved_bytes: Mapped[int] = mapped_column(default=0)
    volume_row_version: Mapped[int] = mapped_column(default=1)


class StorageLocationRecord(RecordTimestampMixin, DatabaseMappingBase):
    """Bind a directory to this library, retaining historical identities after detachment."""

    __tablename__ = "storage_locations"
    __table_args__ = (
        Index(
            "ux_storage_locations_directory",
            "location_directory_key",
            unique=True,
            postgresql_where=text("location_binding_state IN ('pending', 'active')"),
        ),
        CheckConstraint("location_binding_state IN ('pending', 'active', 'retired', 'detached')", name="ck_storage_locations_state"),
        CheckConstraint("location_binding_state <> 'active' OR storage_volume_id IS NOT NULL", name="ck_storage_locations_bound"),
        CheckConstraint("asset_priority_order IS NOT NULL OR cache_priority_order IS NOT NULL", name="ck_storage_locations_usage"),
        CheckConstraint("location_cache_limit_bytes >= 0", name="ck_storage_locations_cache_limit"),
        CheckConstraint("location_row_version > 0", name="ck_storage_locations_version"),
    )

    storage_location_id: Mapped[int] = mapped_column(primary_key=True)
    storage_volume_id: Mapped[int | None] = mapped_column(
        ForeignKey("storage_volumes.storage_volume_id", name="fk_storage_locations_volume")
    )
    storage_location_name: Mapped[str]
    location_directory_path: Mapped[str]
    location_directory_key: Mapped[str]
    location_directory_identity: Mapped[dict] = mapped_column(JSONB)
    location_binding_state: Mapped[str] = mapped_column(Text)
    location_row_version: Mapped[int] = mapped_column(default=1)
    asset_priority_order: Mapped[int | None]
    cache_priority_order: Mapped[int | None]
    location_cache_limit_bytes: Mapped[int] = mapped_column(default=0)


class StorageLocationPolicyRecord(RecordTimestampMixin, DatabaseMappingBase):
    """Store independent placement preferences for library pixels and node caches."""

    __tablename__ = "storage_location_policies"
    __table_args__ = (
        CheckConstraint("storage_location_purpose IN ('assets','cache')", name="ck_storage_location_policies_purpose"),
        CheckConstraint("storage_allocation_mode IN ('priority','balanced','pinned')", name="ck_storage_location_policies_mode"),
        CheckConstraint(
            "storage_allocation_mode <> 'pinned' OR preferred_location_id IS NOT NULL", name="ck_storage_location_policies_pin"
        ),
        CheckConstraint("policy_row_version > 0", name="ck_storage_location_policies_version"),
    )

    storage_location_purpose: Mapped[str] = mapped_column(Text, primary_key=True)
    storage_allocation_mode: Mapped[str] = mapped_column(Text, default="priority")
    preferred_location_id: Mapped[int | None] = mapped_column(
        ForeignKey("storage_locations.storage_location_id", name="fk_storage_location_policies_preferred")
    )
    should_group_batch: Mapped[bool] = mapped_column(default=True)
    is_split_suggestion_enabled: Mapped[bool] = mapped_column(default=True)
    policy_row_version: Mapped[int] = mapped_column(default=1)
