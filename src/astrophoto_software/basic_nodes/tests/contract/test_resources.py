"""Verify the installed core resource bundle and real import/reopen lifecycle."""

import asyncio

import numpy as np
import pytest
from astropy.io import fits
from tests.support.temp_roots import local_appdata_root

from astrophoto.app import AstroPhotoApplication
from astrophoto.core.config import RuntimeAppSettings
from astrophoto.core.config.system import RuntimeCacheSettings, RuntimeSystemSettings
from astrophoto.host.nodes.localization import build_node_locale_entry
from astrophoto.host.nodes.views import build_view_schema
from astrophoto.nodes import register
from astrophoto.services import LibraryServiceRegistry
from astrophoto.services.media.receipts import read_import_receipt
from astrophoto.services.nodes.cache import CanvasCacheNodeRecord, CanvasCacheSnapshotRecord
from astrophoto.services.nodes.resources import list_source_file_members, resolve_asset_node_source, run_resource_operation
from astrophoto_software.basic_nodes.nodes.resources.bundle import core_nodes
from astrophoto_software.registry import installed_bundles

entries = register(core_nodes)


def test_core_resource_registration_contract():
    expected = (
        ("AstroPhotoFileSource", (), ("source",), ("file_path",), False),
        ("AstroPhotoFolderSource", (), ("source",), ("folder_path",), False),
        ("AstroPhotoAggregate", ("files", "folders"), (), ("folder_path",), True),
        ("AstroPhotoExtractFile", ("folder_path",), ("selection",), ("file_path",), False),
        ("AstroPhotoExtractFiles", ("folder_path",), ("selection",), ("folder_path",), True),
        ("AstroPhotoCollectResult", ("source",), ("catalog",), (), True),
        ("AstroPhotoCollectFolder", ("source",), ("catalog",), (), True),
    )
    assert (
        tuple(
            (
                entry.node.node_id,
                tuple(field.id for field in entry.inputs),
                tuple(parameter.id for parameter in entry.node.parameters),
                tuple(port.id for port in entry.outputs),
                entry.node.terminal,
            )
            for entry in entries
        )
        == expected
    )
    assert build_view_schema(entries[2])["dynamicInputs"] == ["files", "folders"]
    selection_control_record = build_view_schema(entries[4])["controls"][0]
    assert {
        control_field_name: control_field_value
        for control_field_name, control_field_value in selection_control_record.items()
        if control_field_name != "help"
    } == {
        "id": "selection",
        "kind": "members",
        "relativeTo": "folder_path",
    }
    assert selection_control_record["help"]["summary"] == {"en": "Select files", "zh": "选择文件"}
    assert build_view_schema(entries[4])["viewers"][0]["compareInputs"] is False
    assert [build_node_locale_entry(entry)["display_name"] for entry in entries] == [
        "导入文件",
        "导入文件夹",
        "汇集文件",
        "提取单图",
        "筛选文件",
        "结果入库",
        "目录入库",
    ]
    assert core_nodes.id not in {bundle.id for bundle in installed_bundles()}


def _app(data_home):
    """Build an isolated application for the real resource declarations."""
    app = AstroPhotoApplication[LibraryServiceRegistry](
        RuntimeAppSettings(
            data_home=data_home,
            runtime_system_settings=RuntimeSystemSettings(cache=RuntimeCacheSettings(minimum_free_bytes=0)),
        ),
        is_trusted_local_host=True,
    )
    app.node_types = frozenset(entry.node.node_id for entry in entries)
    return app


@pytest.fixture
def isolated_root():
    """Allocate and release an independent storage root for the resource contract."""
    with local_appdata_root() as work:
        yield work


def test_core_resources_import_folder_sequence_and_reopen(isolated_root):
    data_home = isolated_root / ".astrophoto"
    source = isolated_root / "frames"
    source.mkdir()
    fits.writeto(source / "A.fits", np.full((8, 8), 11, dtype=np.int16))
    fits.writeto(source / "B.fits", np.full((8, 8), 29, dtype=np.int16))
    by_id = {entry.node.node_id: entry for entry in entries}

    async def exercise():
        """Import source files and verify the sequence after reopening the library."""
        app = _app(data_home)
        await app.start_application_lifecycle()
        try:
            with app.storage.acquire_library_service_binding() as binding:
                media = binding.active_library_services.library_media_runtime
                cache = app.node_cache
                node_ids = {"AstroPhotoFolderSource": "1", "AstroPhotoCollectFolder": "2"}
                canvas = cache.sync_canvas_cache(
                    CanvasCacheSnapshotRecord(
                        canvas="Core Resources",
                        nodes=[
                            CanvasCacheNodeRecord(id=node_ids[node_id], name=by_id[node_id].node.title.en, type=node_id)
                            for node_id in node_ids
                        ],
                    )
                ).scope_canvas_identifier
                assert canvas is not None
                folder = run_resource_operation(
                    by_id["AstroPhotoFolderSource"],
                    cache.node_result_store,
                    media,
                    canvas,
                    "1",
                    {"source": str(source)},
                    False,
                    lambda: None,
                    None,
                )
                operation = run_resource_operation(
                    by_id["AstroPhotoCollectFolder"],
                    cache.node_result_store,
                    media,
                    canvas,
                    "2",
                    {"source": folder.execution_result_references, "catalog": '{"catalog":{"name":"Night"}}'},
                    False,
                    lambda: None,
                    "import-folder",
                )
                assert isinstance(operation, int)
                for _ in range(500):
                    outcome = read_import_receipt(media, operation)
                    if outcome.status == "completed":
                        break
                    await asyncio.sleep(0.01)
                else:
                    pytest.fail("Core folder import did not complete")
                asset_id = outcome.created[0].asset_id
        finally:
            await app.close_application_lifecycle()

        reopened = _app(data_home)
        await reopened.start_application_lifecycle()
        try:
            with reopened.storage.acquire_library_service_binding() as binding:
                media = binding.active_library_services.library_media_runtime
                selected = resolve_asset_node_source(media, asset_id, None)
                assert (selected.registered_node_type, selected.source_display_title) == ("AstroPhotoFolderSource", "Night")
                members = list_source_file_members(media, selected.source_input_locator, True)
                assert [member.member_display_filename for member in members] == ["A.fits", "B.fits"]
                assert [int(fits.getdata(member.node_result_reference.read_verified_source_path())[0, 0]) for member in members] == [11, 29]
        finally:
            await reopened.close_application_lifecycle()

    asyncio.run(exercise())
