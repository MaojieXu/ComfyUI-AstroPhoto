"""Mock-only checks for the Pi smoke harness; no model or host is started."""
import importlib.util
from pathlib import Path
from uuid import uuid4

import httpx
import pytest

spec = importlib.util.spec_from_file_location('pi_astrophoto', Path(__file__).with_name('pi_astrophoto.py'))
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def test_isolated_host_rejects_external_workspace(tmp_path, monkeypatch):
    monkeypatch.setattr(module, 'TEST_ROOT', tmp_path)
    root = tmp_path / 'data'
    root.mkdir()
    (root / '.pi-test-root').touch()
    identity = str(uuid4())
    def handler(request):
        if request.url.path.endswith('/status'):
            return httpx.Response(200, json={'data_home': str(root), 'storage_instance_id': identity,
                'storage': {'status': 'ready'}, 'extension': {'id': 'ComfyUI_AstroPhoto'}})
        return httpx.Response(200, json={'status': 'ready', 'storage_instance_id': identity,
            'workspaces': [{'root_path': str(tmp_path.parent / 'outside')}], 'cache': {'path': str(root / 'cache')}})
    with httpx.Client(base_url='http://127.0.0.1', transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(RuntimeError, match='workspaces and cache'):
            module.isolated_host(client, root)


def test_cleanup_requires_matching_receipt_and_checks_absence():
    asset_id = str(uuid4())
    exists = [True]
    calls = []
    def handler(request):
        calls.append((request.method, request.url.path))
        if request.url.path.endswith('/deletion-impact'):
            return httpx.Response(200, json={'has_associations': False, 'impact_revision': 'rev'})
        if request.method == 'DELETE':
            exists[0] = False
            return httpx.Response(200, json={'deleted': True})
        return httpx.Response(200, json={'items': [{'id': asset_id, 'name': 'test', 'revision': 1}] if exists[0] else [], 'next': None})
    with httpx.Client(base_url='http://127.0.0.1', transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(RuntimeError, match='Cannot prove'):
            module.clean_asset(client, 'test', {'receipt': {'catalog_id': str(uuid4()), 'catalog_name': 'test'}})
        assert not any(method == 'DELETE' for method, _ in calls)
        assert module.clean_asset(client, 'test', {'receipt': {'catalog_id': asset_id, 'catalog_name': 'test'}})
        assert not exists[0]


def test_terminal_receipt_is_correlated_with_unique_name_and_event(tmp_path):
    operation = str(uuid4())
    path = tmp_path / 'events.jsonl'
    path.write_text(__import__('json').dumps({'type': 'tool_execution_start',
        'toolName': 'mcp__astrophoto__call_tool', 'args': {'name': 'library_import', 'operation_id': operation}}), encoding='utf-8')
    assert module.pi_import_requested(path)
    assert module.event_tokens(path) == {operation}
    def handler(request):
        return httpx.Response(200, json={'phase': 'completed', 'status': 'completed',
            'receipt': {'catalog_name': 'unique', 'catalog_id': str(uuid4()), 'copied': 1}})
    with httpx.Client(base_url='http://127.0.0.1', transport=httpx.MockTransport(handler)) as client:
        assert module.wait_for_receipt(client, {operation}, 'unique', timeout=1)['status'] == 'completed'


def test_isolated_host_requires_marker_and_accepts_only_isolated_locations(tmp_path, monkeypatch):
    monkeypatch.setattr(module, 'TEST_ROOT', tmp_path)
    root = tmp_path / 'data'
    root.mkdir()
    identity = str(uuid4())
    def handler(request):
        if request.url.path.endswith('/status'):
            return httpx.Response(200, json={'data_home': str(root), 'storage_instance_id': identity,
                'storage': {'status': 'ready'}, 'extension': {'id': 'ComfyUI_AstroPhoto'}})
        assert request.headers['X-AstroPhoto-Agent'] == '0'
        assert request.headers['X-AstroPhoto-Local'] == '1'
        return httpx.Response(200, json={'status': 'ready', 'storage_instance_id': identity,
            'workspaces': [{'root_path': str(root / 'workspace')}], 'cache': {'path': str(root / 'cache')}})
    with httpx.Client(base_url='http://127.0.0.1', transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(RuntimeError, match='contain .pi-test-root'):
            module.isolated_host(client, root)
        (root / '.pi-test-root').touch()
        module.isolated_host(client, root)
        assert client.headers['X-AstroPhoto-Instance-ID'] == identity


def test_main_preserves_source_when_cleanup_is_unconfirmed(tmp_path, monkeypatch):
    from types import SimpleNamespace
    monkeypatch.setattr(module, 'ROOT', tmp_path)
    monkeypatch.setattr(module, 'TEST_ROOT', tmp_path / 'isolated')
    monkeypatch.setattr(module.sys, 'argv', ['pi_astrophoto.py', '--data-root', str(tmp_path / 'isolated')])
    monkeypatch.setattr(module.shutil, 'which', lambda _name: 'mock-pi')
    monkeypatch.setattr(module.subprocess, 'run', lambda *args, **kwargs: SimpleNamespace(returncode=0, stdout='test'))
    monkeypatch.setattr(module, 'isolated_host', lambda client, root: {'data_home': str(root)})
    monkeypatch.setattr(module, 'find_asset', lambda client, name: None)
    async def baseline():
        return [], SimpleNamespace(is_error=False, data={'storage_status': 'ready', 'address': module.HOST_URL})
    monkeypatch.setattr(module, 'baseline', baseline)
    assert module.main() == 1
    run, = (tmp_path / '.artifact' / 'pi-astrophoto-smoke').iterdir()
    result = __import__('json').loads((run / 'result.json').read_text(encoding='utf-8'))
    assert result['cleanup'] == 'unconfirmed'
    assert (run / 'synthetic-stars.fits').is_file()
