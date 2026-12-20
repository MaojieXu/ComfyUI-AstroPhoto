import pytest
from PIL import Image
from tests_new.integration.services.media.helpers import create_asset_file
from tests_new.integration.services.media.test_upload_lifecycle import uploaded

from astrophoto_new.core.errors import AstroPhotoError
from astrophoto_new.schemas.media import MediaImportInput
from astrophoto_new.services.media import decoding
from astrophoto_new.services.media.imports.preview import preview, revoke_plan
from astrophoto_new.services.media.imports.uploads import release_uploads
from astrophoto_new.storage.media.uploads import upload_path


def test_selection_reuses_original_indices_and_requires_confirmation_after_reprobe(make_media, tmp_path, monkeypatch):
    runtime, _ = make_media()
    directory = tmp_path / "inputs"
    directory.mkdir()
    paths = [directory / name for name in ("a.txt", "b.png", "c.png")]
    for path in paths:
        Image.new("L", (2, 2)).save(path, format="PNG")
    (directory / "d.txt").write_text("ignore me")
    calls = []
    probe = decoding.probe

    def observe(path, *args, **kwargs):
        calls.append(path.name)
        return probe(path, *args, **kwargs)

    monkeypatch.setattr(decoding, "probe", observe)
    first = preview(runtime, MediaImportInput(media_type="image", source={"kind": "host_directory", "directory": str(directory)}))
    assert first.allowed and first.ignored_count == 1
    assert first.items[0].name == "a.txt" and first.items[0].source_format == "png"
    calls.clear()

    def revise(plan, indices, **options):
        selection = {"kind": "plan", "preview_id": plan.preview_id, "indices": indices}
        return preview(runtime, MediaImportInput(media_type="image", source=selection, **options))

    second = revise(first, [2, 0], notes="updated")
    assert [item.source_index for item in second.items] == [2, 0]
    assert not calls
    Image.new("RGB", (8, 8)).save(paths[2])
    changed = revise(second, [2, 0])
    assert not changed.allowed and changed.items[0].blockers == ["source_changed"]
    assert changed.items[0].pixel_representation == "rgb"
    confirmed = revise(changed, [2], name="renamed")
    assert confirmed.allowed and confirmed.items[0].asset_name == "renamed"
    assert calls == ["c.png"]


def test_library_reuses_registered_fields_but_checks_physical_identity(make_media, database, monkeypatch):
    runtime, _ = make_media()
    aid, _, version = create_asset_file(database, runtime.files)
    monkeypatch.setattr(decoding, "probe", lambda *args, **kwargs: pytest.fail("Library copy must use registered fields"))
    source = {"kind": "images", "items": [{"asset_id": aid, "expected_version": version}]}
    plan = preview(runtime, MediaImportInput(media_type="sequence", source=source))
    assert plan.allowed and plan.items[0].action == "copy" and plan.items[0].source_bit_depth == 16
    (runtime.files.asset_directory("image", "Source") / "source.fit").write_bytes(b"replaced")
    with pytest.raises(AstroPhotoError) as exc:
        preview(runtime, MediaImportInput(media_type="sequence", source={"kind": "plan", "preview_id": plan.preview_id, "indices": [0]}))
    assert exc.value.details["reason"] == "managed_file_changed"


def test_replaced_upload_is_neither_admitted_nor_removed(make_media, fits_probe):
    runtime, _ = make_media()
    data = uploaded(runtime, 1)
    plan = preview(runtime, data)
    uid = data.source.items[0].upload_id
    path = upload_path(runtime.files, uid)
    path.write_bytes(b"changed")
    with pytest.raises(AstroPhotoError):
        preview(runtime, data)
    with pytest.raises(AstroPhotoError):
        preview(runtime, MediaImportInput(media_type="image", source={"kind": "plan", "preview_id": plan.preview_id, "indices": [0]}))
    revoke_plan(runtime, plan.preview_id, caller_scope="workbench")
    release_uploads(runtime, {uid})
    assert path.read_bytes() == b"changed"
