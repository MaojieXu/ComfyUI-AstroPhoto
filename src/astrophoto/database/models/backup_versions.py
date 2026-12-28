"""Persist library-specific policies and the ownership graph of completed manual backups."""

from sqlalchemy import CheckConstraint, ForeignKey, Index, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from .base import DatabaseMappingBase, RecordTimestampMixin


class BackupPreferencesRecord(RecordTimestampMixin, DatabaseMappingBase):
    """Store one selected backup set and retention policy per library."""

    __tablename__ = "backup_preferences"
    __table_args__ = (
        CheckConstraint(
            "backup_preferences_id=1 AND retained_version_count>0 AND settings_row_version>0", name="ck_backup_preferences_bounds"
        ),
    )

    backup_preferences_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    backup_directory_path: Mapped[str]
    backup_directory_identity: Mapped[dict] = mapped_column(JSONB)
    backup_collection_key: Mapped[str]
    retained_version_count: Mapped[int] = mapped_column(default=10)
    is_automatic_cleanup_enabled: Mapped[bool] = mapped_column(default=False)
    settings_row_version: Mapped[int] = mapped_column(default=1)


class BackupVersionRecord(RecordTimestampMixin, DatabaseMappingBase):
    """Locate one immutable database dump and its independent member manifest."""

    __tablename__ = "backup_versions"
    __table_args__ = (
        CheckConstraint("backup_content_mode IN ('database','full','incremental')", name="ck_backup_versions_mode"),
        CheckConstraint("copied_storage_bytes>=0", name="ck_backup_versions_size"),
        Index("ix_backup_versions_collection", "backup_collection_key", "backup_version_id"),
    )

    backup_version_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    backup_collection_key: Mapped[str]
    backup_content_mode: Mapped[str] = mapped_column(Text)
    copied_storage_bytes: Mapped[int]
    backup_manifest_identity: Mapped[dict] = mapped_column(JSONB)
    is_backup_verified: Mapped[bool]


class BackupObjectRecord(DatabaseMappingBase):
    """Track each independent backup copy, never the source disk's path."""

    __tablename__ = "backup_objects"
    __table_args__ = (
        UniqueConstraint("backup_collection_key", "backup_object_name", name="uq_backup_objects_storage_key"),
        Index("ix_backup_objects_generation", "backup_collection_key", "managed_file_id", "managed_file_generation"),
    )

    backup_object_id: Mapped[int] = mapped_column(primary_key=True)
    backup_collection_key: Mapped[str]
    backup_object_name: Mapped[str]
    managed_file_id: Mapped[int]
    managed_file_generation: Mapped[int]
    backup_file_size_bytes: Mapped[int]
    backup_object_identity: Mapped[dict] = mapped_column(JSONB)


class BackupVersionMemberRecord(DatabaseMappingBase):
    """Protect shared objects while any retained version still references them."""

    __tablename__ = "backup_version_members"
    __table_args__ = (Index("ix_backup_version_members_object", "backup_object_id"),)

    backup_version_id: Mapped[int] = mapped_column(
        ForeignKey("backup_versions.backup_version_id", name="fk_backup_version_members_version", ondelete="CASCADE"), primary_key=True
    )
    managed_file_id: Mapped[int] = mapped_column(primary_key=True)
    backup_object_id: Mapped[int] = mapped_column(
        ForeignKey("backup_objects.backup_object_id", name="fk_backup_version_members_object", ondelete="RESTRICT")
    )
