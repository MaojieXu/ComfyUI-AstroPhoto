"""Verify the installed core resource bundle and real import/reopen lifecycle."""

import asyncio

import numpy
import pytest
from astropy.io import fits
from tests.support.temp_roots import open_isolated_appdata_root

from astrophoto.app import AstroPhotoApplication
from astrophoto.core.config import RuntimeAppSettings
from astrophoto.core.config.system import (
    RuntimeCacheSettings,
    RuntimeSystemSettings,
)
from astrophoto.host.nodes.localization import build_node_locale_entry
from astrophoto.host.nodes.views import build_view_schema
from astrophoto.nodes import register_software_bundles
from astrophoto.services import LibraryServiceRegistry
from astrophoto.services.media.receipts import read_import_receipt
from astrophoto.services.nodes.cache import (
    CanvasCacheNodeRecord,
    CanvasCacheSnapshotRecord,
)
from astrophoto.services.nodes.resources import (
    list_source_file_members,
    resolve_asset_node_source,
    run_resource_operation,
)
from astrophoto_software.basic_nodes.nodes.resources.bundle import (
    CORE_RESOURCE_BUNDLE,
)
from astrophoto_software.registry import collect_installed_bundles

core_resource_entries = register_software_bundles(CORE_RESOURCE_BUNDLE)


def test_core_resource_registration_contract():
    """Register core resource node IDs, ports, parameters, and localized labels."""
    expected_node_contract_rows = (
        ("AstroPhotoFileSource", (), ("source",), ("file_path",), False),
        ("AstroPhotoFolderSource", (), ("source",), ("folder_path",), False),
        (
            "AstroPhotoAggregate",
            ("files", "folders"),
            (),
            ("folder_path",),
            True,
        ),
        (
            "AstroPhotoExtractFile",
            ("folder_path",),
            ("selection",),
            ("file_path",),
            False,
        ),
        (
            "AstroPhotoExtractFiles",
            ("folder_path",),
            ("selection",),
            ("folder_path",),
            True,
        ),
        (
            "AstroPhotoCollectResult",
            ("source",),
            ("catalog",),
            (),
            True,
        ),
        (
            "AstroPhotoCollectFolder",
            ("source",),
            ("catalog",),
            (),
            True,
        ),
    )
    assert (
        tuple(
            (
                registered_resource_entry.declared_node_definition.node_type_identifier,
                tuple(
                    input_field_definition.node_port_identifier
                    for input_field_definition in registered_resource_entry.registered_input_ports
                ),
                tuple(
                    node_parameter_definition.declared_parameter_identifier
                    for node_parameter_definition in registered_resource_entry.declared_node_definition.declared_parameter_descriptors
                ),
                tuple(
                    output_port_definition.node_port_identifier
                    for output_port_definition in registered_resource_entry.registered_output_ports
                ),
                registered_resource_entry.declared_node_definition.is_terminal_node,
            )
            for registered_resource_entry in core_resource_entries
        )
        == expected_node_contract_rows
    )
    assert build_view_schema(core_resource_entries[2])["dynamicInputs"] == [
        "files",
        "folders",
    ]
    selection_control_record = build_view_schema(core_resource_entries[4])[
        "controls"
    ][0]
    assert {
        control_field_name: control_field_value
        for control_field_name, control_field_value in selection_control_record.items()
        if control_field_name != "help"
    } == {
        "id": "selection",
        "kind": "members",
        "relativeTo": "folder_path",
    }
    assert selection_control_record["help"]["summary"] == {
        "en": "Select files",
        "zh": "选择文件",
    }
    assert (
        build_view_schema(core_resource_entries[4])["viewers"][0][
            "compareInputs"
        ]
        is False
    )
    assert [
        build_node_locale_entry(registered_resource_entry)["display_name"]
        for registered_resource_entry in core_resource_entries
    ] == [
        "导入文件",
        "导入文件夹",
        "汇集文件",
        "提取单图",
        "筛选文件",
        "结果入库",
        "目录入库",
    ]
    assert CORE_RESOURCE_BUNDLE.registered_software_identifier not in {
        installed_software_bundle.registered_software_identifier
        for installed_software_bundle in collect_installed_bundles()
    }


def _create_isolated_application(data_home_path):
    """Build an isolated application for the real resource declarations.

    Args:
        data_home_path: Temporary application data root owned by the test.

    Returns:
        Started-capable application configured with only core resource node types.
    """
    isolated_application_instance = AstroPhotoApplication[
        LibraryServiceRegistry
    ](
        RuntimeAppSettings(
            library_root_path=data_home_path,
            runtime_system_settings=RuntimeSystemSettings(
                cache=RuntimeCacheSettings(minimum_free_bytes=0)
            ),
        ),
        is_trusted_local_host=True,
    )
    isolated_application_instance.registered_node_types = frozenset(
        registered_resource_entry.declared_node_definition.node_type_identifier
        for registered_resource_entry in core_resource_entries
    )
    return isolated_application_instance


@pytest.fixture
def isolated_appdata_root():
    """Allocate and release an independent storage root for the resource contract."""
    with open_isolated_appdata_root() as isolated_appdata_directory:
        yield isolated_appdata_directory


def test_core_resources_import_folder_sequence_and_reopen(isolated_appdata_root):
    """Import a folder sequence, reopen the library, and verify stable members."""
    data_home_path = isolated_appdata_root / ".astrophoto"
    frame_sequence_directory = isolated_appdata_root / "frames"
    frame_sequence_directory.mkdir()
    fits.writeto(
        frame_sequence_directory / "A.fits",
        numpy.full((8, 8), 11, dtype=numpy.int16),
    )
    fits.writeto(
        frame_sequence_directory / "B.fits",
        numpy.full((8, 8), 29, dtype=numpy.int16),
    )
    registered_entries_by_identifier = {
        registered_resource_entry.declared_node_definition.node_type_identifier: registered_resource_entry
        for registered_resource_entry in core_resource_entries
    }

    async def verify_folder_import_lifecycle():
        """Import source files and verify the sequence after reopening the library."""
        isolated_application_instance = _create_isolated_application(
            data_home_path
        )
        await isolated_application_instance.start_application_lifecycle()
        try:
            with (
                isolated_application_instance.library_storage_manager.acquire_library_service_binding()
                as library_service_binding
            ):
                library_media_runtime = (
                    library_service_binding.active_library_services.library_media_runtime
                )
                node_result_cache = isolated_application_instance.canvas_result_cache
                canvas_node_identifiers_by_type = {
                    "AstroPhotoFolderSource": "1",
                    "AstroPhotoCollectFolder": "2",
                }
                canvas_scope_identifier = node_result_cache.sync_canvas_cache(
                    CanvasCacheSnapshotRecord(
                        canvas="Core Resources",
                        nodes=[
                            CanvasCacheNodeRecord(
                                id=canvas_node_identifiers_by_type[
                                    node_type_identifier
                                ],
                                name=registered_entries_by_identifier[
                                    node_type_identifier
                                ].declared_node_definition.display_title_text.english_text_value,
                                type=node_type_identifier,
                            )
                            for node_type_identifier in canvas_node_identifiers_by_type
                        ],
                    )
                ).scope_canvas_identifier
                assert canvas_scope_identifier is not None
                folder_import_operation = run_resource_operation(
                    registered_entries_by_identifier["AstroPhotoFolderSource"],
                    node_result_cache.node_result_store,
                    library_media_runtime,
                    canvas_scope_identifier,
                    "1",
                    {"source": str(frame_sequence_directory)},
                    False,
                    lambda: None,
                    None,
                )
                folder_import_operation_identifier = run_resource_operation(
                    registered_entries_by_identifier[
                        "AstroPhotoCollectFolder"
                    ],
                    node_result_cache.node_result_store,
                    library_media_runtime,
                    canvas_scope_identifier,
                    "2",
                    {
                        "source": folder_import_operation.execution_result_references,
                        "catalog": '{"catalog":{"name":"Night"}}',
                    },
                    False,
                    lambda: None,
                    "import-folder",
                )
                assert isinstance(folder_import_operation_identifier, int)
                for _poll_attempt_index in range(500):
                    import_receipt_outcome = read_import_receipt(
                        library_media_runtime,
                        folder_import_operation_identifier,
                    )
                    if import_receipt_outcome.operation_status_kind == "completed":
                        break
                    await asyncio.sleep(0.01)
                else:
                    pytest.fail("Core folder import did not complete")
                imported_asset_identifier = import_receipt_outcome.created_unit_results[
                    0
                ].created_asset_identifier
        finally:
            await isolated_application_instance.close_application_lifecycle()

        reopened_application_instance = _create_isolated_application(
            data_home_path
        )
        await reopened_application_instance.start_application_lifecycle()
        try:
            with (
                reopened_application_instance.library_storage_manager.acquire_library_service_binding()
                as library_service_binding
            ):
                library_media_runtime = (
                    library_service_binding.active_library_services.library_media_runtime
                )
                selected_asset_source = resolve_asset_node_source(
                    library_media_runtime,
                    imported_asset_identifier,
                    None,
                )
                assert (
                    selected_asset_source.registered_node_type,
                    selected_asset_source.source_display_title,
                ) == ("AstroPhotoFolderSource", "Night")
                sequence_member_records = list_source_file_members(
                    library_media_runtime,
                    selected_asset_source.source_input_locator,
                    True,
                )
                assert [
                    sequence_member_record.member_display_filename
                    for sequence_member_record in sequence_member_records
                ] == ["A.fits", "B.fits"]
                assert [
                    int(
                        fits.getdata(
                            sequence_member_record.node_result_reference.read_verified_source_path()
                        )[0, 0]
                    )
                    for sequence_member_record in sequence_member_records
                ] == [11, 29]
        finally:
            await reopened_application_instance.close_application_lifecycle()

    asyncio.run(verify_folder_import_lifecycle())
