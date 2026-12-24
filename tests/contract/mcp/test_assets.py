import asyncio

from fastmcp import Client
from tests.support.application import application
from tests.support.mcp import category_definitions, failure

from astrophoto.mcp.operations import assets as asset_operations
from astrophoto.mcp.registry import build_catalog
from astrophoto.mcp.server import create_server


def test_asset_category_uses_shared_service_and_exposes_current_contract(tmp_path):
    async def exercise():
        async with application(tmp_path) as app, Client(create_server(build_catalog(app))) as client:
            assert len(asset_operations.operations(app)) == 27
            categories = (await client.call_tool("list_tool_categories", {})).structured_content["categories"]
            assert {item["name"] for item in categories} == {"equipment", "assets"}

            tools = await category_definitions(client, "assets")
            by_name = {item["name"]: item for item in tools}
            assert set(by_name) == {
                "asset_search",
                "asset_statistics",
                "asset_get",
                "asset_files",
                "asset_references",
                "asset_provenance",
                "asset_update",
                "asset_set_frame_excluded",
                "asset_open_folder",
                "asset_resolve_files",
                "asset_deletion_impact",
                "asset_delete",
                "asset_frame_deletion_impact",
                "asset_delete_frame",
                "asset_repair",
                "media_capabilities",
                "asset_import_preview",
                "asset_import_plan",
                "asset_import_commit",
                "asset_import_retry",
                "asset_operation_list",
                "asset_operation_get",
                "asset_operation_lookup",
                "asset_operation_cancel",
                "asset_export_destination",
                "asset_export",
                "asset_export_verify",
            }
            for item in tools:
                output = item["outputSchema"]
                assert isinstance(output, dict)
                assert output.get("type") == "object" or "oneOf" in output or "anyOf" in output or "$ref" in output
            assert by_name["asset_search"]["annotations"]["readOnlyHint"] is True
            assert by_name["asset_update"]["annotations"]["readOnlyHint"] is False
            assert by_name["asset_deletion_impact"]["annotations"]["readOnlyHint"] is True
            assert by_name["asset_delete"]["annotations"]["readOnlyHint"] is False
            assert set(by_name["asset_deletion_impact"]["inputSchema"]["properties"]) == {"asset_id"}
            assert by_name["asset_get"]["inputSchema"]["oneOf"] == [{"required": ["asset_id"]}, {"required": ["name"]}]
            assert set(by_name["asset_open_folder"]["inputSchema"]["properties"]) == {"asset_id"}
            assert {"asset_id", "file_id"} <= by_name["asset_frame_deletion_impact"]["inputSchema"]["properties"].keys()
            assert {"asset_id", "file_id", "expected_version", "confirmation", "idempotency_key"} <= by_name["asset_delete_frame"][
                "inputSchema"
            ]["properties"].keys()
            assert {"asset_id", "file_id", "expected_version", "source", "idempotency_key"} <= by_name["asset_repair"]["inputSchema"][
                "properties"
            ].keys()
            assert "D:/" not in str(by_name["asset_repair"])
            repair = by_name["asset_repair"]
            assert "confirmation" in repair["inputSchema"]["properties"]
            assert {v["$ref"].split("/")[-1] for v in repair["outputSchema"]["anyOf"]} == {"RepairPreview", "AcceptedOperation"}
            assert set(by_name["asset_open_folder"]["outputSchema"]["properties"]) == {"asset_id", "opened"}
            assert {"asset_id", "expected_version", "destination", "idempotency_key"} <= by_name["asset_export"]["inputSchema"][
                "properties"
            ].keys()
            assert {"operation_id", "destination"} <= by_name["asset_export_verify"]["inputSchema"]["properties"].keys()
            assert set(by_name["asset_export_destination"]["outputSchema"]["properties"]) == {
                "destination",
                "display_name",
                "expires_at_utc",
            }
            assert by_name["asset_export_destination"]["outputSchema"]["properties"].get("directory") is None
            assert "MISSING" not in str(tools)

            page = (await client.call_tool("call_tool", {"name": "asset_search", "arguments": {"view": "compact"}})).structured_content
            assert page == {"items": [], "total": 0, "next_cursor": None}
            statistics = (await client.call_tool("call_tool", {"name": "asset_statistics", "arguments": {}})).structured_content
            assert statistics["totals"]["asset_count"] == 0
            assert statistics["groups"] == []

            await failure(client, "call_tool", {"name": "asset_search", "arguments": {"limit": "10"}}, "INVALID_REQUEST")
            for args in ({"paths": []}, {"images": []}, {"paths": ["test.fit"], "name": "one", "names": []}):
                await failure(
                    client, "call_tool", {"name": "asset_import_preview", "arguments": {"media_type": "image", **args}}, "INVALID_REQUEST"
                )
            await failure(client, "call_tool", {"name": "asset_get", "arguments": {"name": "missing"}}, "RESOURCE_NOT_FOUND")
            await failure(client, "call_tool", {"name": "asset_delete", "arguments": {"asset_id": 1}}, "INVALID_REQUEST")

    asyncio.run(exercise())


def test_search_default_limit_and_sort_across_pages(tmp_path):
    from astrophoto.database.models.assets import MediaAssetRecord

    async def exercise():
        async with application(tmp_path) as app, Client(create_server(build_catalog(app))) as client:
            with (
                app.storage.acquire_library_service_binding() as binding,
                binding.active_library_services.library_media_runtime.database_transaction_manager.open_write_transaction() as tx,
            ):
                for i in range(11):
                    name = f"frame-{i:02}"
                    tx.database_write_session.add(
                        MediaAssetRecord(
                            media_asset_name=name,
                            asset_name_key=name,
                            asset_media_type="image",
                            media_asset_role="capture",
                            media_asset_origin="imported",
                        )
                    )
                tx.database_write_session.flush()
                row = tx.database_write_session.query(MediaAssetRecord).filter_by(media_asset_name="frame-00").one()
                row.asset_exposure_seconds, row.media_asset_gain, row.sensor_temperature_celsius, row.sensor_binning_factor = (
                    0.05,
                    0,
                    -10,
                    2,
                )
            filters = {"gain": 0, "temperature_c": -10, "exposure_s": 0.05, "bin": 2}
            for operation in ("asset_search", "asset_statistics"):
                args = filters if operation == "asset_statistics" else {**filters, "sort": "gain", "view": "summary"}
                data = (await client.call_tool("call_tool", {"name": operation, "arguments": args})).structured_content
                if operation == "asset_search":
                    assert data["total"] == 1 and data["items"][0]["gain"] == 0
                else:
                    assert data["totals"]["asset_count"] == 1
            args = {"sort": "name", "direction": "asc"}
            first = (await client.call_tool("call_tool", {"name": "asset_search", "arguments": args})).structured_content
            assert len(first["items"]) == 10 and first["next_cursor"]
            args["after"] = first["next_cursor"]
            args["view"] = "summary"
            last = (await client.call_tool("call_tool", {"name": "asset_search", "arguments": args})).structured_content
            assert [row["name"] for row in first["items"] + last["items"]] == [f"frame-{i:02}" for i in range(11)]
            assert last["next_cursor"] is None
            assert "captured_at" in last["items"][0]

    asyncio.run(exercise())


def test_equipment_names_use_one_read_and_reject_duplicates_before_lookup(tmp_path, monkeypatch):
    from astrophoto.database.connection.transactions import DatabaseTransactionManager
    from astrophoto.database.models import EquipmentProfileRecord, EquipmentSetupRecord
    from astrophoto.mcp.operations.media import FlatMediaImportInput
    from astrophoto.schemas.assets import AssetQuery, AssetStatisticsQuery

    async def exercise():
        async with application(tmp_path) as app, Client(create_server(build_catalog(app))) as client:
            with (
                app.storage.acquire_library_service_binding() as binding,
                binding.active_library_services.asset_record_service.database_transaction_manager.open_write_transaction() as tx,
            ):
                for key, role in (("cam", "camera"), ("scope", "primary_optics"), ("ha", "filter"), ("o3", "filter")):
                    tx.database_write_session.add(
                        EquipmentProfileRecord(
                            equipment_profile_name=key,
                            equipment_name_key=key,
                            equipment_profile_equipment_type=role,
                            equipment_profile_product_name=key,
                        )
                    )
                tx.database_write_session.add(EquipmentSetupRecord(equipment_profile_name="rig", equipment_name_key="rig"))

            reads = []
            read = DatabaseTransactionManager.open_read_session

            def counted(database):
                reads.append(database)
                return read(database)

            monkeypatch.setattr(DatabaseTransactionManager, "open_read_session", counted)
            for name in ("asset_search", "asset_statistics"):
                await failure(client, "call_tool", {"name": name, "arguments": {"filters": ["Ha", "ha"]}}, "INVALID_REQUEST")
            assert not reads
            names = {"camera": "CAM", "primary_optics": "scope", "equipment_setup": "rig"}
            with app.storage.acquire_library_service_binding() as binding:
                services = binding.active_library_services
                query = asset_operations.SearchArguments(**names, filters=["O3", "Ha"]).resolved(services, AssetQuery)
                assert len(reads) == 1
                assert query == AssetQuery(camera_id=1, primary_optics_id=2, equipment_setup_id=1, filter_id=[4, 3], limit=10)
                imported = FlatMediaImportInput(**names, filter="Ha", paths=["test.fit"], media_type="image").to_shared(services)
                assert len(reads) == 2
                assert imported.filter_id == 3
                direct = asset_operations.StatisticsArguments(camera_id=1)
                assert direct.resolved(services, AssetStatisticsQuery) is direct
                assert len(reads) == 2

    asyncio.run(exercise())
