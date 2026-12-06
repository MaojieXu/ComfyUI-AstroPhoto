"""Camera capture presets."""

from ...api import status
from ...api.equipment.client import resolve


async def list_presets(client, *, camera):
    target = await status.target_binding(client)
    item = await resolve(client, 'equipment', camera, expected_instance=target[1])
    return await client.request('GET', f'equipment/{item["id"]}/presets', 'presets', expected_instance=target[1])


async def create_preset(client, *, camera, parameters):
    target = await status.target_binding(client)
    item = await resolve(client, 'equipment', camera, expected_instance=target[1])
    return await client.request('POST', f'equipment/{item["id"]}/presets', 'preset_result',
                                body=parameters.model_dump(exclude_unset=True), expected_instance=target[1])
