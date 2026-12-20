"""Virtual folders and live references to library assets."""

from sqlalchemy import CheckConstraint, ForeignKey, ForeignKeyConstraint, Index, Integer, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, TimestampMixin, _utc_now


class Project(TimestampMixin, Base):
    __tablename__ = "projects"
    __table_args__ = (
        CheckConstraint("id BETWEEN 1 AND 9007199254740991", name="ck_project_id"),
        CheckConstraint("trim(name) <> '' AND trim(name_key) <> ''", name="ck_project_name"),
        CheckConstraint("row_version >= 1", name="ck_project_version"),
        UniqueConstraint("name_key", name="uq_project_name"),
        {"sqlite_autoincrement": True},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(Text)
    name_key: Mapped[str] = mapped_column(Text)
    notes: Mapped[str | None] = mapped_column(Text)
    row_version: Mapped[int] = mapped_column(Integer, server_default="1")


class ProjectFolder(Base):
    __tablename__ = "project_folders"
    __table_args__ = (
        CheckConstraint("id BETWEEN 1 AND 9007199254740991", name="ck_project_folder_id"),
        CheckConstraint("trim(name) <> '' AND trim(name_key) <> ''", name="ck_project_folder_name"),
        UniqueConstraint("project_id", "id", name="uq_project_folder_owner"),
        ForeignKeyConstraint(["project_id", "parent_id"], ["project_folders.project_id", "project_folders.id"], ondelete="CASCADE"),
        UniqueConstraint("parent_id", "name_key", name="uq_project_folder_sibling"),
        Index("uq_project_root", "project_id", unique=True, sqlite_where=text("parent_id IS NULL")),
        {"sqlite_autoincrement": True},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"))
    parent_id: Mapped[int | None] = mapped_column(Integer)
    name: Mapped[str] = mapped_column(Text)
    name_key: Mapped[str] = mapped_column(Text)


class ProjectAsset(Base):
    __tablename__ = "project_assets"
    __table_args__ = (
        CheckConstraint("id BETWEEN 1 AND 9007199254740991", name="ck_project_asset_id"),
        UniqueConstraint("folder_id", "asset_id", name="uq_project_asset_position"),
        Index("ix_project_assets_asset", "asset_id"),
        {"sqlite_autoincrement": True},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    folder_id: Mapped[int] = mapped_column(ForeignKey("project_folders.id", ondelete="CASCADE"))
    asset_id: Mapped[int] = mapped_column(ForeignKey("assets.id", ondelete="CASCADE"))
    created_at_utc: Mapped[str] = mapped_column(Text, default=_utc_now)
