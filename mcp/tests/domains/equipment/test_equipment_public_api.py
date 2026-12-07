import asyncio

from aiohttp import web
from aiohttp.test_utils import TestServer
from fastmcp import Client, FastMCP

from astrophoto.api.routes import register_routes
from astrophoto.core.config import AppConfig
from astrophoto.host.bootstrap import bootstrap, initialize_storage_runtime
from astrophoto_mcp.api.equipment.client import EquipmentAPI
from astrophoto_mcp.tools.equipment import register_equipment
from astrophoto_mcp.tools.equipment_groups import register_equipment_groups


def test_equipment_tools_against_public_api(tmp_path, monkeypatch):
    async def exercise():
        runtime = bootstrap(lambda: True, AppConfig('ComfyUI_AstroPhoto', '0.0.1', tmp_path / 'data'))
        initialize_storage_runtime(runtime)
        runtime.trusted_local = True
        routes = web.RouteTableDef()
        register_routes(routes, runtime)
        app = web.Application()
        app.add_routes(routes)
        try:
            async with TestServer(app) as host:
                url = str(host.make_url('/')).rstrip('/')
                instance = runtime.storage.workspaces.instance_id
                async def target(_api):
                    return [url, instance]
                monkeypatch.setattr('astrophoto_mcp.api.status.target_binding', target)
                api = EquipmentAPI(url)
                server = FastMCP('test')
                register_equipment(server, api)
                register_equipment_groups(server, api)
                async with Client(server) as client:
                    await client.call_tool('equipment_create', {'equipment_type': 'camera', 'name': 'Camera',
                        'product_name': 'Model', 'technical_fields': {'pixel_size_um': 3.76}})
                    item = (await client.call_tool('equipment_get', {'name': 'camera'})).data
                    assert item['pixel_size_um'] == 3.76
                    updated = (await client.call_tool('equipment_update', {'name': 'Camera',
                        'technical_fields': {'sensor_model': 'Sensor'}})).data
                    assert updated['changed'] == ['sensor_model']
                    preset = (await client.call_tool('equipment_preset_create', {'camera': 'Camera',
                        'parameters': {'temperature_c': -10}})).data
                    assert preset['created'] is True
                    preset_id = preset['preset']['id']
                    preview = (await client.call_tool('equipment_preset_deletion_impact',
                        {'camera': 'Camera', 'preset_id': preset_id})).data
                    await client.call_tool('equipment_preset_delete', {'camera': 'Camera', 'preset_id': preset_id,
                        'confirmation': preview['confirmation'], 'confirmed': True})
                    assert (await client.call_tool('equipment_preset_list', {'camera': 'Camera'})).data['items'] == []
                    await client.call_tool('optical_train_create', {'name': 'Group', 'camera': 'Camera'})
                    impact = (await client.call_tool('equipment_deletion_impact', {'name': 'Camera'})).data
                    assert impact['references']['trains'][0]['name'] == 'Group'
                    group_update = (await client.call_tool('optical_train_update',
                        {'name': 'Group', 'notes': 'changed'})).data
                    assert group_update['changed'] == ['notes']
                    stale = await client.call_tool('equipment_delete', {'name': 'Camera',
                        'confirmation': impact['confirmation'], 'confirmed': True}, raise_on_error=False)
                    assert stale.is_error and 'VERSION_CONFLICT' in stale.content[0].text
                    impact = (await client.call_tool('equipment_deletion_impact', {'name': 'Camera'})).data
                    await client.call_tool('equipment_delete', {'name': 'Camera',
                        'confirmation': impact['confirmation'], 'confirmed': True})
                    group_impact = (await client.call_tool('optical_train_deletion_impact', {'name': 'Group'})).data
                    await client.call_tool('optical_train_delete', {'name': 'Group',
                        'confirmation': group_impact['confirmation'], 'confirmed': True})
        finally:
            runtime.storage.operations.pool.shutdown(wait=True)
            runtime.storage.db.engine.dispose()
    asyncio.run(exercise())

