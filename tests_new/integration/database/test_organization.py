import pytest
from sqlalchemy import inspect
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from astrophoto_new.core.errors import AstroPhotoError
from astrophoto_new.database.models import Project, ProjectFolder
from astrophoto_new.database.schema import validate_database


def test_organization_schema_and_folder_constraints(engine):
    assert "capture_sessions" not in inspect(engine).get_table_names()
    assert "capture_session_id" not in {column["name"] for column in inspect(engine).get_columns("assets")}
    assert {"projects", "project_folders", "project_assets"} <= set(inspect(engine).get_table_names())
    with Session(engine) as db, db.begin():
        db.add_all([Project(name=n, name_key=n) for n in ("first", "second")])
        db.flush()
        db.add(ProjectFolder(project_id=1, name="Root", name_key="root"))
        db.flush()
        db.add(ProjectFolder(project_id=1, parent_id=1, name="Ha", name_key="ha"))
        db.flush()
        for project, parent, name in [(1, None, "other"), (2, 1, "foreign"), (1, 1, "ha")]:
            with pytest.raises(IntegrityError), db.begin_nested():
                db.add(ProjectFolder(project_id=project, parent_id=parent, name=name, name_key=name))
                db.flush()
    assert validate_database(engine, "first").foreign_keys


def test_wrong_root_index_predicate_is_rejected(engine):
    with engine.begin() as db:
        db.exec_driver_sql("DROP INDEX uq_project_root")
        db.exec_driver_sql("CREATE UNIQUE INDEX uq_project_root ON project_folders(project_id) WHERE parent_id IS NOT NULL")
    with pytest.raises(AstroPhotoError) as exc:
        validate_database(engine, "first")
    assert exc.value.code == "DATABASE_SCHEMA_MISMATCH"
