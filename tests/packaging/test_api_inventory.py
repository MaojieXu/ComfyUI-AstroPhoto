"""Detect route and runtime tool-schema drift in the API reference snapshot."""
import asyncio
import json
import re
from urllib.parse import unquote

from fastmcp import Client
from jsonschema import Draft202012Validator

from astrophoto_mcp.server import create_server

from scripts.api_inventory import BASE, ROOT, http_inventory, registered_routes, schemas


def test_registered_http_definitions_match_inventory():
    snapshot = json.loads((ROOT / 'docs/api/inventory.json').read_text(encoding='utf-8'))
    assert http_inventory() == {key: snapshot[key] for key in ('http', 'http_schemas')}


def test_siril_bundle_routes_are_listed_only_when_registered(extension):
    from importlib import import_module
    from types import SimpleNamespace

    from aiohttp.web import RouteTableDef

    package = extension.module.__name__
    bundle_module = import_module(f"{package}.extension.siril.bundle")
    host_registry = import_module(f"{package}.astrophoto.api.routes")
    base = {(row.method, row.path) for row in registered_routes()}
    host_routes = RouteTableDef()
    host_registry.register_routes(host_routes, SimpleNamespace(processing_bundle=bundle_module.SirilBundle()))
    complete = {(row.method, row.path) for row in host_routes}
    snapshot = json.loads((ROOT / 'docs/api/inventory.json').read_text(encoding='utf-8'))['http']
    expected = {(row['method'], BASE + row['path']) for group in snapshot.values() for row in group}
    optional = {(row['method'], BASE + row['path']) for row in snapshot['siril']}
    assert len(base) == len(expected - optional)
    assert len(complete) == len(expected)
    assert complete == expected
    assert base == expected - optional


def test_http_schema_coverage_and_references():
    snapshot = json.loads((ROOT / 'docs/api/inventory.json').read_text(encoding='utf-8'))
    scope = {'assets', 'library', 'direct-import', 'catalog', 'equipment'}
    scoped = [row for group, rows in snapshot['http'].items() if group in scope for row in rows]
    assert scoped
    registry = snapshot['http_schemas']
    referenced = set()
    for row in scoped:
        models = row['schemas']
        assert ('path' in models) == ('{' in row['path']), row
        assert ('body' in models) == (row['request_body'] == 'json'), row
        assert ('response' in models) == (row['status'] != 204), row
        for slot, model in models.items():
            mode = 'serialization' if slot == 'response' else 'validation'
            assert model['$ref'].startswith('#/http_schemas/models/' + mode + '.')
            referenced.add(unquote(model['$ref'].rsplit('/', 1)[1]).replace('~1', '/').replace('~0', '~'))
    assert referenced <= set(registry['models'])
    def check_refs(value):
        if isinstance(value, list):
            for member in value:
                check_refs(member)
        elif isinstance(value, dict):
            if '$ref' in value:
                pointer = value['$ref']
                assert pointer.startswith('#/http_schemas/$defs/'), pointer
                assert pointer.rsplit('/', 1)[1] in registry['$defs'], pointer
            for child in value.values():
                check_refs(child)
    check_refs(registry)
    for schema in registry['$defs'].values():
        Draft202012Validator.check_schema(schema)
    create = next(row for row in scoped if (row['method'], row['path']) == ('POST', '/equipment'))
    validator = Draft202012Validator({**create['schemas']['body'], 'http_schemas': registry})
    assert validator.is_valid({'equipment_type': 'camera', 'name': 'Guide camera', 'product_name': 'Camera'})
    assert not validator.is_valid({'equipment_type': 'camera'})

    projects = next(row for row in scoped if (row['method'], row['path']) == ('GET', '/catalog/projects'))
    query = Draft202012Validator({**projects['schemas']['query'], 'http_schemas': registry})
    assert query.is_valid({'name': 'M31'})
    assert query.is_valid({'q': 'M31'})
    assert not query.is_valid({'name': ''})


def test_mcp_tool_names_and_input_schemas_match_inventory(monkeypatch):
    snapshot = json.loads((ROOT / 'docs/api/inventory.json').read_text(encoding='utf-8'))
    monkeypatch.setenv('COMFYUI_URL', 'http://example.test')
    current = asyncio.run(schemas())
    def normalize_schema(value):
        if isinstance(value, dict):
            return {key: sorted(item, key=repr) if key == 'enum' else normalize_schema(item)
                    for key, item in value.items()}
        if isinstance(value, list):
            return [normalize_schema(item) for item in value]
        return value

    def normalize(modes):
        # source/source_line follow file moves; the advertised contract does not.
        frozen = ('description', 'title', 'annotations')
        return {mode: {category: {tool['name']: (normalize_schema(tool['inputSchema']), normalize_schema(tool.get('outputSchema')),
                                              *(tool.get(field) for field in frozen))
                                   for tool in tools}
                       for category, tools in categories.items()} for mode, categories in modes.items()}
    actual = normalize(current)
    expected = normalize(snapshot['mcp'])
    for mode in expected:
        assert actual[mode].keys() == expected[mode].keys(), mode
        for category in expected[mode]:
            assert actual[mode][category].keys() == expected[mode][category].keys(), (mode, category)
            for name in expected[mode][category]:
                assert actual[mode][category][name] == expected[mode][category][name], (mode, category, name)


def test_rendered_reference_contains_every_inventory_entry(tmp_path, monkeypatch):
    import sys

    from scripts import render_api_reference

    monkeypatch.setattr(sys, 'argv', ['render_api_reference', '--output', str(tmp_path)])
    render_api_reference.main()
    snapshot = json.loads((ROOT / 'docs/api/inventory.json').read_text(encoding='utf-8'))
    routes_page = (tmp_path / 'http/routes.md').read_text(encoding='utf-8')
    contracts = (ROOT / 'docs/api/http/contracts.md').read_text(encoding='utf-8')
    for group, rows in snapshot['http'].items():
        for row in rows:
            assert f"`{row['method']}` | `/astrophoto/v1{row['path']}`" in routes_page
            assert f"| `{row['method']} {row['path']}` |" in contracts
    mcp_contracts = (ROOT / 'docs/api/mcp/contracts.md').read_text(encoding='utf-8')
    for category, tools in snapshot['mcp']['local'].items():
        page = (tmp_path / 'mcp' / f'{category}.md').read_text(encoding='utf-8')
        for tool in tools:
            assert f"## `{tool['name']}`" in page
            assert json.dumps(tool['inputSchema'], ensure_ascii=False, indent=2, sort_keys=True) in page
            assert f"| `{tool['name']}` |" in mcp_contracts
            assert f"#{tool['name'].replace('_', '-')}" in page


def test_rendered_reference_is_stable_and_stays_out_of_docs(tmp_path, monkeypatch):
    import sys
    from urllib.parse import unquote

    from scripts import render_api_reference

    outputs = []
    for name in ('first', 'second'):
        output = tmp_path / name
        monkeypatch.setattr(sys, 'argv', ['render_api_reference', '--output', str(output)])
        render_api_reference.main()
        outputs.append(output)
    generated = sorted(path.relative_to(outputs[0]) for path in outputs[0].rglob('*.md'))
    assert generated == sorted(path.relative_to(outputs[1]) for path in outputs[1].rglob('*.md'))
    for relative in generated:
        assert (outputs[0] / relative).read_bytes() == (outputs[1] / relative).read_bytes(), relative
    assert not (ROOT / 'docs/api/http/routes.md').exists()
    for name in ('canvas', 'connection', 'equipment', 'equipment_groups', 'library', 'node', 'projects', 'workflow'):
        assert not (ROOT / 'docs/api/mcp' / f'{name}.md').exists(), name
    for page in outputs[0].rglob('*.md'):
        for target in re.findall(r'\]\(([^)#]+)(?:#[^)]*)?\)', page.read_text(encoding='utf-8')):
            if re.match(r'^(?:https?:|mailto:)', target):
                continue
            assert (page.parent / unquote(target)).exists(), (page.name, target)


def test_every_mcp_tool_has_an_example_validated_against_its_schema(monkeypatch):
    async def discover():
        async with Client(create_server('http://127.0.0.1:8188')) as client:
            return {tool.name: tool.input_schema for tool in await client.list_tools()}

    monkeypatch.delenv('COMFYUI_URL', raising=False)
    current = asyncio.run(schemas())
    tools = asyncio.run(discover())
    for categories in current.values():
        for entries in categories.values():
            tools.update({tool['name']: tool['inputSchema'] for tool in entries})
    page = (ROOT / 'docs/api/mcp/examples.md').read_text(encoding='utf-8')
    rows = re.findall(r'^### ([\w-]+)\n(?:(?!^#)[\s\S])*?^```json\n([\s\S]*?)\n^```', page, re.M)
    examples = {name.replace('-', '_'): json.loads(body) for name, body in rows}
    assert len(examples) == len(rows)
    assert examples.keys() == tools.keys()
    for name, arguments in examples.items():
        assert isinstance(arguments, dict), name
        errors = list(Draft202012Validator(tools[name]).iter_errors(arguments))
        assert not errors, (name, [error.message for error in errors])
