"""Inspect registered HTTP definitions and MCP schemas without business calls."""
import argparse
import ast
import asyncio
from functools import partial
import inspect
import json
from pathlib import Path
import sys
from types import SimpleNamespace
from typing import get_origin
from urllib.parse import quote

from aiohttp.web import RouteTableDef
from fastmcp import Client
from pydantic import TypeAdapter

ROOT = Path(__file__).resolve().parents[1]
for _package_root in (ROOT / "src", ROOT / "mcp" / "src"):
    if str(_package_root) not in sys.path:
        sys.path.insert(0, str(_package_root))

from astrophoto.api.routes import BASE, register_routes
from astrophoto_mcp.server import create_server
from astrophoto_software.siril.bundle import SirilBundle


def registered_routes(bundle=None):
    table = RouteTableDef()
    register_routes(table, SimpleNamespace(processing_bundle=bundle))
    return table


def model_reference(model, slot, spec, action, adapters):
    mode = 'serialization' if slot == 'response' else 'validation'
    if get_origin(model) is None and hasattr(model, '__name__'):
        qualified = f'{model.__module__}.{model.__name__}'
    else:
        # An Annotated/union alias has no Python name and its repr can contain memory addresses.
        # Named domain contracts use their exported name. An inline type belongs to its endpoint.
        schema_module = sys.modules.get(action.__module__.rpartition('.')[0] + '.schemas')
        aliases = vars(schema_module) if schema_module else {}
        alias = next((key for key, value in aliases.items() if value is model and not key.startswith('_')), None)
        qualified = (f'{schema_module.__name__}.{alias}' if alias else
                     f'{action.__module__}.{action.__qualname__}.{slot} {spec.method} {spec.path}')
    name = f'{mode}.{qualified}'
    if name not in adapters:
        adapters[name] = (name, mode, TypeAdapter(model))
    pointer = name.replace('~', '~0').replace('/', '~1')
    return {'$ref': f'#/http_schemas/models/{quote(pointer, safe="~")}'}


def order_schema_enums(value):
    # JSON Schema enum membership is unordered. Python can reuse equivalent Literal unions
    # declared in a different order by the independently installed host and MCP packages.
    if isinstance(value, dict):
        if isinstance(value.get('enum'), list):
            value['enum'].sort(key=lambda option: json.dumps(option, sort_keys=True))
        for child in value.values():
            order_schema_enums(child)
    elif isinstance(value, list):
        for child in value:
            order_schema_enums(child)


def http_inventory():
    groups = {}
    adapters = {}
    for route in registered_routes(SirilBundle()):
        spec = route.handler.astrophoto_route
        if (route.method, route.path) != (spec.method, BASE + spec.path):
            raise ValueError(f'Registered route and contract disagree for {route.method} {route.path}')
        action = spec.action.func if isinstance(spec.action, partial) else spec.action
        source = Path(inspect.getfile(action)).resolve().relative_to(ROOT)
        row = {'method': route.method, 'path': spec.path, 'status': spec.status,
               'source': source.as_posix(), 'handler': action.__qualname__.replace('.<locals>.', '.')}
        if spec.typed:
            row['auth'] = spec.auth
            if spec.caller:
                row['caller'] = spec.caller
            row['request_body'] = 'json' if spec.body_model else 'stream' if spec.raw else 'none'
            if row['request_body'] == 'json':
                row['json_limit'] = spec.json_limit
            row['schemas'] = {}
            for slot in ('path', 'query', 'body', 'response'):
                model = getattr(spec, slot + '_model')
                if model is not None:
                    row['schemas'][slot] = model_reference(model, slot, spec, action, adapters)
        groups.setdefault(spec.group, []).append(row)
    references, definitions = TypeAdapter.json_schemas(
        adapters.values(), ref_template='#/http_schemas/$defs/{model}',
    )
    registry = {'models': {name: schema for (name, _), schema in references.items()}, **definitions}
    order_schema_enums(registry)
    return {'http': groups, 'http_schemas': registry}


async def schemas():
    modes = {'local': 'http://127.0.0.1:8188'}
    definitions = {}
    for source in sorted((ROOT / 'mcp/src/astrophoto_mcp/tools').rglob('*.py')):
        for node in ast.walk(ast.parse(source.read_text(encoding='utf-8'))):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                definitions[node.name] = {'source': source.relative_to(ROOT).as_posix(), 'source_line': node.lineno}
    result = {}
    for mode, address in modes.items():
        server = create_server(address)
        async with Client(server) as client:
            discovered = (await client.call_tool('list_tool_categories', {})).data
            result[mode] = {}
            for category in discovered['categories']:
                name = category['name']
                tools = (await client.call_tool('list_category_tools', {'category': name})).data['tools']
                for tool in tools:
                    tool.update(definitions.get(tool['name'], {}))
                result[mode][name] = tools
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, required=True, help='Write JSON inventory to an explicit path')
    args = parser.parse_args()
    # Discover the independent MCP tool models before loading any host route models.
    mcp = asyncio.run(schemas())
    data = {**http_inventory(), 'mcp': mcp}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + '\n', encoding='utf-8')
    print(f"HTTP definitions: {sum(map(len, data['http'].values()))}; MCP local: "
          + str(sum(map(len, data['mcp']['local'].values()))))


if __name__ == '__main__':
    main()
