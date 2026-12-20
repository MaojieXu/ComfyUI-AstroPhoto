"""Project membership queries; positions never own the referenced assets."""

from pydantic import MISSING
from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.orm import Session

from ...core.error_catalog import ErrorCode
from ...core.errors import AstroPhotoError
from ...domain.equipment import name_key
from ...schemas.assets import ProjectReference
from ...schemas.organization import Summary
from ...schemas.projects import Folder, ProjectDetail, ProjectQuery
from ..models import Project, ProjectAsset, ProjectFolder
from .assets.types import AssetPageKey
from .organization import required


def project(db: Session, target: int | str) -> Project:
    if isinstance(target, int):
        return required(db, Project, target)
    row = db.scalar(select(Project).where(Project.name_key == name_key(target)))
    if row is None:
        raise AstroPhotoError(ErrorCode.RESOURCE_NOT_FOUND)
    return row


def folder(db: Session, project_id: int, id: int) -> ProjectFolder:
    item = required(db, ProjectFolder, id)
    if item.project_id != project_id:
        raise AstroPhotoError(ErrorCode.RESOURCE_NOT_FOUND)
    return item


def browse_projects(
    db: Session, query: ProjectQuery, after: AssetPageKey | None
) -> tuple[list[Project], int, AssetPageKey | None, dict[int, int] | None]:
    statement = select(Project)
    if query.q:
        statement = statement.where(func.instr(func.astrophoto_casefold(Project.name), query.q.casefold()) > 0)
    for column, start, end in (
        (Project.created_at_utc, query.created_from, query.created_before),
        (Project.updated_at_utc, query.updated_from, query.updated_before),
    ):
        if start is not MISSING:
            statement = statement.where(column >= start)
        if end is not MISSING:
            statement = statement.where(column < end)
    members = (
        select(func.count(func.distinct(ProjectAsset.asset_id)))
        .select_from(ProjectFolder)
        .join(ProjectAsset, ProjectAsset.folder_id == ProjectFolder.id)
        .where(ProjectFolder.project_id == Project.id)
    )
    if query.has_assets is not MISSING:
        populated = members.with_only_columns(ProjectAsset.id).exists()
        statement = statement.where(populated if query.has_assets else ~populated)
    total = db.scalar(select(func.count()).select_from(statement.subquery())) or 0
    field = {
        "created": Project.created_at_utc,
        "updated": Project.updated_at_utc,
        "name": Project.name_key,
        "asset_count": members.scalar_subquery(),
    }[query.sort]
    asc = query.direction == "asc"
    if after is not None:
        assert after.sort_value is not None
        value = int(after.sort_value) if query.sort == "asset_count" else after.sort_value
        statement = statement.where(
            or_(
                field > value if asc else field < value,
                and_(field == value, Project.id > after.asset_id if asc else Project.id < after.asset_id),
            )
        )
    ordered = statement.add_columns(field.label("sort_key")).order_by(
        field.asc() if asc else field.desc(), Project.id.asc() if asc else Project.id.desc()
    )
    rows = db.execute(ordered.limit(query.limit + 1)).all()
    cursor = None
    if len(rows) > query.limit:
        rows.pop()
        cursor = AssetPageKey(str(rows[-1][1]), rows[-1][0].id)
    sizes = {row.id: int(count) for row, count in rows} if query.sort == "asset_count" else None
    return [row for row, _ in rows], total, cursor, sizes


def link_new_asset(db: Session, project_id: int, folder_id: int, asset_id: int) -> bool:
    """Only for newly registered assets. A removed destination must not discard the import."""
    target = db.get(ProjectFolder, folder_id)
    if target is None or target.project_id != project_id:
        return False
    db.add(ProjectAsset(folder_id=folder_id, asset_id=asset_id))
    db.execute(update(Project).where(Project.id == project_id).values(row_version=Project.row_version + 1))
    return True


def counts(db: Session, ids: list[int]) -> dict[int, int]:
    return dict(
        db.execute(
            select(ProjectFolder.project_id, func.count(func.distinct(ProjectAsset.asset_id)))
            .join(ProjectAsset)
            .where(ProjectFolder.project_id.in_(ids))
            .group_by(ProjectFolder.project_id)
        ).all()
    )


def summary(row: Project, count: int) -> Summary:
    return Summary(
        id=row.id,
        name=row.name,
        notes=row.notes,
        created_at_utc=row.created_at_utc,
        updated_at_utc=row.updated_at_utc,
        row_version=row.row_version,
        asset_count=count,
    )


def detail(db: Session, row: Project) -> ProjectDetail:
    folders = [
        Folder(id=f.id, parent_id=f.parent_id, name=f.name, asset_count=count)
        for f, count in db.execute(
            select(ProjectFolder, func.count(ProjectAsset.id))
            .outerjoin(ProjectAsset)
            .where(ProjectFolder.project_id == row.id)
            .group_by(ProjectFolder.id)
            .order_by(ProjectFolder.id)
        )
    ]
    root = next(f.id for f in folders if f.parent_id is None)
    return ProjectDetail(**summary(row, counts(db, [row.id]).get(row.id, 0)).model_dump(), root_folder_id=root, folders=folders)


def check_name(db: Session, name: str, *, parent: int | None = None, exclude: int | None = None) -> None:
    model = ProjectFolder if parent is not None else Project
    statement = select(model.id).where(model.name_key == name_key(name))
    if parent is not None:
        statement = statement.where(ProjectFolder.parent_id == parent)
    if exclude is not None:
        statement = statement.where(model.id != exclude)
    if db.scalar(statement) is not None:
        raise AstroPhotoError(ErrorCode.INVALID_REQUEST, details={"fields": {"name": "already_exists"}})


def positions(db: Session, asset_id: int, limit: int, after: int | None = None):
    base = (
        select(ProjectAsset, ProjectFolder.project_id, Project.name)
        .join(ProjectFolder, ProjectAsset.folder_id == ProjectFolder.id)
        .join(Project, Project.id == ProjectFolder.project_id)
        .where(ProjectAsset.asset_id == asset_id)
    )
    total = db.scalar(select(func.count()).select_from(base.subquery())) or 0
    if not total:
        return [], 0
    if after is not None:
        base = base.where(ProjectAsset.id > after)
    rows = db.execute(base.order_by(ProjectAsset.id).limit(limit)).all()
    folders = {f.id: f for f in db.scalars(select(ProjectFolder).where(ProjectFolder.project_id.in_({pid for _, pid, _ in rows})))}
    result = []
    for item, pid, name in rows:
        path = []
        node = folders[item.folder_id]
        while node.parent_id is not None:
            path.append(node.name)
            node = folders[node.parent_id]
        result.append(
            ProjectReference(
                relation="project", project_id=pid, reference_id=item.id, folder_id=item.folder_id, name=name, folder_path=path[::-1]
            )
        )
    return result, total


def bump_projects(db: Session, asset_id: int) -> None:
    ids = select(ProjectFolder.project_id).join(ProjectAsset).where(ProjectAsset.asset_id == asset_id)
    db.execute(
        update(Project).where(Project.id.in_(ids)).values(row_version=Project.row_version + 1).execution_options(synchronize_session=False)
    )
