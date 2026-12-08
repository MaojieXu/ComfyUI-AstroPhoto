"""Declared Data Root directories: no import-time I/O, conflicts, preparation."""

import errno
from pathlib import Path, PurePosixPath

import pytest

from astrophoto.core.errors import StorageError
from astrophoto.storage.data_root import DataRoots
from astrophoto.storage.initializer import ensure_data_root, ensure_top_level_directories
from astrophoto.storage.layout import DEFAULT_LAYOUT, ComponentSpec, DataRootLayout, DirectorySpec


def spec(owner, path, create_at="open", lifetime="persistent"):
    return DirectorySpec(owner, PurePosixPath(path), create_at, lifetime)


def test_declarations_do_not_touch_the_filesystem(tmp_path):
    root = tmp_path / "data"
    layout = DataRootLayout((ComponentSpec("runtime", (spec("runtime", "runtime"),)),))
    assert [directory.relative_path for directory in layout.directories("open")] == [PurePosixPath("runtime")]
    assert [d.relative_path.name for d in DEFAULT_LAYOUT.directories("component_enable")] == ["extensions", "cache"]
    assert not root.exists()


@pytest.mark.parametrize("path", ["/absolute", "../escape", "", ".", "runtime/../config"])
def test_declared_paths_must_stay_inside_the_root(path):
    with pytest.raises(StorageError) as error:
        spec("runtime", path)
    assert error.value.code in {"INVALID_STORAGE_PATH", "STORAGE_PATH_CONFLICT"}


def test_directory_owner_must_match_its_component():
    with pytest.raises(StorageError):
        ComponentSpec("runtime", (spec("database", "runtime"),))
    with pytest.raises(StorageError):
        DirectorySpec("not an identifier", PurePosixPath("runtime"), "open", "runtime")


def test_two_components_cannot_declare_the_same_directory():
    with pytest.raises(StorageError) as error:
        DataRootLayout((
            ComponentSpec("runtime", (spec("runtime", "runtime"),)),
            ComponentSpec("cache", (spec("cache", "runtime"),)),
        ))
    assert error.value.code == "STORAGE_PATH_CONFLICT"


def test_duplicate_component_names_are_rejected():
    with pytest.raises(StorageError):
        DataRootLayout((
            ComponentSpec("runtime", (spec("runtime", "runtime"),)),
            ComponentSpec("runtime", ()),
        ))


def test_one_component_cannot_declare_a_directory_in_two_phases():
    with pytest.raises(StorageError) as error:
        DataRootLayout((ComponentSpec("runtime", (
            spec("runtime", "runtime"),
            spec("runtime", "runtime", create_at="component_enable"),
        )),))
    assert error.value.code == "STORAGE_PATH_CONFLICT"


def test_shared_parent_and_owned_child_directories_are_allowed(tmp_path):
    layout = DataRootLayout((
        ComponentSpec("runtime", (spec("runtime", "runtime"),)),
        ComponentSpec("cache", (spec("cache", "runtime/cache"),)),
    ))
    layout.prepare(tmp_path)
    assert (tmp_path / "runtime/cache").is_dir()


def test_prepare_creates_only_the_requested_phase_and_is_idempotent(tmp_path):
    layout = DataRootLayout((
        ComponentSpec("runtime", (spec("runtime", "runtime", lifetime="runtime"),)),
        ComponentSpec("extensions", (spec("extensions", "extension", create_at="component_enable"),)),
    ))
    assert [path.name for path in layout.prepare(tmp_path)] == ["runtime"]
    assert not (tmp_path / "extension").exists()
    assert [path.name for path in layout.prepare(tmp_path)] == ["runtime"]
    assert [path.name for path in layout.prepare(tmp_path, "component_enable")] == ["extension"]


def test_prepare_rejects_a_file_where_a_directory_belongs(tmp_path):
    (tmp_path / "runtime").write_text("not a directory", encoding="utf-8")
    layout = DataRootLayout((ComponentSpec("runtime", (spec("runtime", "runtime"),)),))
    with pytest.raises(StorageError) as error:
        layout.prepare(tmp_path)
    assert error.value.code == "INVALID_STORAGE_PATH"


def test_prepare_reports_a_directory_that_disappears_after_concurrent_creation(tmp_path, monkeypatch):
    root = tmp_path / "data"
    root.mkdir()
    target = root / "database"
    mkdir = Path.mkdir

    def racing_mkdir(self, *args, **kwargs):
        if self != target:
            return mkdir(self, *args, **kwargs)
        # Another process creates the directory and removes it again before the conflict is observed.
        mkdir(self)
        self.rmdir()
        raise FileExistsError(errno.EEXIST, "File exists", str(self))

    monkeypatch.setattr(Path, "mkdir", racing_mkdir)
    with pytest.raises(StorageError) as error:
        ensure_top_level_directories(root)
    assert error.value.code == "STORAGE_INITIALIZATION_FAILED"
    assert str(error.value) == "Storage directory disappeared after concurrent creation"
    assert error.value.details == {"path": str(target)}
    assert isinstance(error.value.__cause__, FileExistsError)
    # config was created first and stays; the missing directories after the failure are not attempted.
    assert [path.name for path in root.iterdir()] == ["config"]

    monkeypatch.setattr(Path, "mkdir", mkdir)
    ensure_top_level_directories(root)
    assert sorted(path.name for path in root.iterdir()) == ["config", "database", "runtime"]
    assert (root / "runtime/locks").is_dir() and (root / "runtime/logs").is_dir()
    # The offline workspace directory stays untouched.
    assert not (root / "storage").exists()


def test_prepare_accepts_a_directory_that_another_process_already_created(tmp_path, monkeypatch):
    root = tmp_path / "data"
    root.mkdir()
    target = root / "database"
    mkdir = Path.mkdir

    def racing_mkdir(self, *args, **kwargs):
        if self != target:
            return mkdir(self, *args, **kwargs)
        mkdir(self)
        raise FileExistsError(errno.EEXIST, "File exists", str(self))

    monkeypatch.setattr(Path, "mkdir", racing_mkdir)
    ensure_top_level_directories(root)
    assert sorted(path.name for path in root.iterdir()) == ["config", "database", "runtime"]
    assert (root / "runtime/locks").is_dir() and (root / "runtime/logs").is_dir()


@pytest.mark.parametrize(("vanishing", "retained"), [
    # database exists when the phase starts; config is created by the same call.
    ("database", ["config", "runtime"]),
    ("config", ["database", "runtime"]),
])
def test_prepare_rejects_a_required_directory_that_disappears_during_preparation(
        tmp_path, monkeypatch, vanishing, retained):
    root = tmp_path / "data"
    root.mkdir()
    target = root / "runtime/logs"
    mkdir = Path.mkdir
    if vanishing == "database":
        (root / "database").mkdir()

    def racing_mkdir(self, *args, **kwargs):
        if self != target:
            return mkdir(self, *args, **kwargs)
        (root / vanishing).rmdir()
        return mkdir(self)

    monkeypatch.setattr(Path, "mkdir", racing_mkdir)
    with pytest.raises(StorageError) as error:
        ensure_top_level_directories(root)
    assert error.value.code == "STORAGE_INITIALIZATION_FAILED"
    assert str(error.value) == "Storage directory disappeared after preparation"
    assert error.value.details == {"path": str(root / vanishing)}
    assert error.value.__cause__ is None
    # The final check runs once the whole phase is prepared, so the created directories stay.
    assert sorted(path.name for path in root.iterdir()) == retained
    assert (root / "runtime/logs").is_dir()

    monkeypatch.setattr(Path, "mkdir", mkdir)
    ensure_top_level_directories(root)
    assert sorted(path.name for path in root.iterdir()) == ["config", "database", "runtime"]
    assert (root / "runtime/locks").is_dir() and not (root / "storage").exists()


def test_storage_recovery_phase_requires_only_its_own_directory(tmp_path):
    root = tmp_path / "data"
    root.mkdir()
    assert [path.name for path in DEFAULT_LAYOUT.prepare(root, "storage_recovery")] == ["storage-recovery"]
    assert [path.name for path in root.iterdir()] == ["storage-recovery"]


def test_ensure_data_root_creates_the_declared_layout(tmp_path):
    root = tmp_path / "data"
    ensure_data_root(root)
    assert sorted(child.name for child in root.iterdir()) == ["config", "database", "runtime", "storage"]
    assert (root / "runtime/locks").is_dir()
    assert (root / "runtime/logs").is_dir()
    assert not (root / "runtime/cache").exists()
    ensure_top_level_directories(root)
    assert not (root / "storage/outputs").exists()
    assert not (root / "storage/Local").exists()


def test_open_creates_only_directories_declared_for_open(tmp_path):
    root = tmp_path / "data"
    ensure_data_root(root)
    for directory in DEFAULT_LAYOUT.directories("open"):
        assert (root / directory.relative_path).is_dir()
    for directory in DEFAULT_LAYOUT.directories("component_enable"):
        assert not (root / directory.relative_path).exists()


def test_runtime_initialize_prepares_the_declared_root_and_owns_the_cache(tmp_path):
    from astrophoto.app import AstroPhotoRuntime

    root = tmp_path / "data"
    service = AstroPhotoRuntime.initialize(root, {})
    try:
        for directory in DEFAULT_LAYOUT.directories("open"):
            assert (root / directory.relative_path).is_dir()
        # The cache owner claims runtime/cache with its identity marker.
        assert (root / "runtime/cache/.astrophoto-cache.json").is_file()
        assert {entry.name for entry in (root / "storage").iterdir()} == {
            ".astrophoto-workspace.json", "objects", ".staging",
        }
        assert not (root / "storage-recovery").exists()
    finally:
        service.close()


def test_open_rejects_unknown_top_level_content_without_taking_over(tmp_path):
    root = tmp_path / "data"
    legacy = root / "legacy"
    legacy.mkdir(parents=True)
    (legacy / "frame.fit").write_bytes(b"pixels")
    (root / "keep.txt").write_bytes(b"user")
    (root / "empty").mkdir()
    before = {path.relative_to(root): path.read_bytes() for path in root.rglob("*") if path.is_file()}

    def factory(_path):
        pytest.fail("unknown Data Root content must fail before the runtime is created")

    with pytest.raises(StorageError) as error:
        DataRoots(root).open(root, factory)
    assert error.value.code == "TARGET_NOT_EMPTY"
    assert error.value.details == {"path": str(root.resolve()), "entries": ["empty", "keep.txt", "legacy"]}
    assert {path.relative_to(root): path.read_bytes() for path in root.rglob("*") if path.is_file()} == before
    assert sorted(path.relative_to(root).as_posix() for path in root.rglob("*")) == [
        "empty", "keep.txt", "legacy", "legacy/frame.fit",
    ]


def test_open_limits_unknown_entry_details_to_100(tmp_path):
    root = tmp_path / "data"
    root.mkdir()
    names = []
    for index in range(150):
        name = f"unknown-{index:03d}"
        target = root / name
        if index % 2:
            target.mkdir()
        else:
            target.write_bytes(b"x")
        names.append(name)

    with pytest.raises(StorageError) as error:
        DataRoots(root).open(root, lambda _path: pytest.fail("unknown content must fail before the runtime is created"))
    assert error.value.code == "TARGET_NOT_EMPTY"
    assert error.value.details["path"] == str(root.resolve())
    assert error.value.details["entries"] == sorted(names)[:100]
