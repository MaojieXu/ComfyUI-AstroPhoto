from pathlib import Path
from tempfile import mkdtemp
from uuid import UUID, uuid4

from ..core.config.database import DEFAULT_DATABASE, DatabaseSettings
from ..core.config.storage import IDENTITY_MAX_BYTES
from ..core.files import read_json, rename_noreplace, write_json_atomic
from ..core.paths import checked_path
from ..database.engine import create_database_engine
from ..database.schema import create_database, validate_database
from .layout import StorageLayout


def _initialize(layout: StorageLayout, settings: DatabaseSettings, *, empty: bool) -> None:
    root = layout.root
    stage = StorageLayout(Path(mkdtemp(prefix=".ap-init-", dir=root.parent)))
    try:
        stage.identity.parent.mkdir()
        stage.database.parent.mkdir()
        instance_id = str(uuid4())
        write_json_atomic(stage.identity, {"instance_id": instance_id}, replace=False, max_bytes=IDENTITY_MAX_BYTES)
        create_database(stage.database, instance_id, settings=settings)
        if empty:
            # rmdir fails if an external writer added anything during creation.
            checked_path(root).rmdir()
        rename_noreplace(stage.root, root)
    except BaseException:
        # Only remove empty directories. Never recursively delete uncertain contents.
        for directory in (stage.database.parent, stage.identity.parent, stage.root):
            try:
                checked_path(directory).rmdir()
            except (OSError, ValueError):
                pass
        raise


def prepare_root(layout: StorageLayout, settings: DatabaseSettings = DEFAULT_DATABASE) -> str:
    """Only call while holding the sibling lock."""
    root = checked_path(layout.root)
    try:
        empty = not any(root.iterdir())
    except FileNotFoundError:
        _initialize(layout, settings, empty=False)
    else:
        if empty:
            _initialize(layout, settings, empty=True)

    return validate_root(layout, settings)


def validate_root(layout: StorageLayout, settings: DatabaseSettings = DEFAULT_DATABASE) -> str:
    """Read-only admission for a populated library."""
    identity = checked_path(layout.identity)
    if identity.stat().st_nlink != 1:
        raise ValueError("Shared identity file")
    data = read_json(identity, max_bytes=IDENTITY_MAX_BYTES)
    value = data.get("instance_id")
    if set(data) != {"instance_id"} or not isinstance(value, str) or str(UUID(value)) != value:
        raise ValueError("Invalid storage identity")
    engine = create_database_engine(checked_path(layout.database), read_only=True, settings=settings)
    try:
        validate_database(engine, value)
    finally:
        engine.dispose()
    return value
