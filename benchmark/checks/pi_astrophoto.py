"""Pi import integration check against an explicitly isolated local AstroPhoto host.

The host must already be running with its data root beneath
``.artifact/pi-test-data`` and a ``.pi-test-root`` marker in that root.
This script never starts the host or resets its data root.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID, uuid4

import httpx
import numpy as np
from astropy.io import fits
from fastmcp import Client

ROOT = Path(__file__).resolve().parents[2]
TEST_ROOT = ROOT / '.artifact' / 'pi-test-data'
MCP_URL = 'http://127.0.0.1:8765/mcp'
HOST_URL = 'http://127.0.0.1:8188'
PREFIX = '/astrophoto/v1/'
TERMINAL = {'completed', 'failed', 'cancelled', 'partial'}
TOKEN = re.compile(r'(?<![A-Za-z0-9])(?:IMP-[A-F0-9]{8}|[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})(?![A-Za-z0-9])')


def request(client, method, path, **kwargs):
    response = client.request(method, PREFIX + path, **kwargs)
    response.raise_for_status()
    value = response.json()
    if not isinstance(value, dict):
        raise RuntimeError('Unexpected AstroPhoto response')
    return value


def isolated_host(client, expected_root):
    expected = expected_root.resolve(strict=True)
    if not expected.is_relative_to(TEST_ROOT.resolve()) or not (expected / '.pi-test-root').is_file():
        raise RuntimeError('Data root must be under .artifact/pi-test-data and contain .pi-test-root')
    status = request(client, 'GET', 'status')
    actual = status.get('data_home')
    if (not actual or Path(actual).resolve() != expected or status.get('storage', {}).get('status') != 'ready'
            or status.get('extension', {}).get('id') != 'ComfyUI_AstroPhoto'):
        raise RuntimeError('Host is not using the specified ready isolated data root')
    storage = request(client, 'GET', 'storage', headers={'X-AstroPhoto-Agent': '0', 'X-AstroPhoto-Local': '1'})
    workspaces = storage.get('workspaces')
    cache = storage.get('cache', {}).get('path')
    if (storage.get('status') != 'ready' or not isinstance(workspaces, list) or not workspaces or not cache
            or any(not Path(row.get('root_path', '')).resolve().is_relative_to(TEST_ROOT.resolve()) for row in workspaces)
            or not Path(cache).resolve().is_relative_to(TEST_ROOT.resolve())):
        raise RuntimeError('All host workspaces and cache must be inside .artifact/pi-test-data')
    identity = status.get('storage_instance_id')
    if not identity or storage.get('storage_instance_id') != identity:
        raise RuntimeError('Cannot confirm the isolated storage identity')
    client.headers['X-AstroPhoto-Instance-ID'] = identity
    return status


def find_asset(client, name):
    page = request(client, 'GET', 'catalog/image_result', params={'exact_name': name, 'limit': 10})
    rows = [row for row in page.get('items', []) if row.get('name') == name]
    if len(rows) > 1 or page.get('next'):
        raise RuntimeError('Ambiguous test asset; automatic cleanup is unsafe')
    return rows[0] if rows else None


def pi_import_requested(path):
    if not path.exists():
        return False
    for line in path.read_text(encoding='utf-8-sig').splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if event.get('type') != 'tool_execution_start':
            continue
        tool = event.get('toolName', '')
        arguments = event.get('args') or {}
        if tool.endswith('__library_import') or (tool.endswith('__call_tool') and arguments.get('name') == 'library_import'):
            return True
    return False


def event_tokens(path):
    if not path.exists():
        return set()
    tokens = set()
    for line in path.read_text(encoding='utf-8-sig').splitlines():
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            continue
        if item.get('type') in {'tool_execution_start', 'tool_execution_end'}:
            tokens.update(TOKEN.findall(json.dumps(item, ensure_ascii=False)))
    return tokens


def wait_for_receipt(client, tokens, name, timeout=90):
    deadline = time.monotonic() + timeout
    observed = {}
    while time.monotonic() < deadline:
        for token in tokens:
            try:
                receipt = request(client, 'GET', 'library/catalog-import/' + token)
            except httpx.HTTPStatusError as exc:
                if exc.response.status_code == 404:
                    continue
                raise
            observed[token] = receipt
            data = receipt.get('receipt') or {}
            if data.get('catalog_name') == name and receipt.get('phase') in TERMINAL:
                return receipt
        time.sleep(1)
    return None


def clean_asset(client, name, receipt):
    row = find_asset(client, name)
    if row is None:
        return True
    data = receipt.get('receipt', {}) if receipt else {}
    if data.get('catalog_id') != row.get('id') or data.get('catalog_name') != name:
        raise RuntimeError('Cannot prove asset belongs to this test; cleanup is unconfirmed')
    asset_id = str(UUID(row['id']))
    route = 'catalog/image_result/' + asset_id
    impact = request(client, 'GET', route + '/deletion-impact')
    if impact.get('has_associations'):
        raise RuntimeError('Test asset has associations; automatic cleanup is unsafe')
    request(client, 'DELETE', route, json={'revision': row['revision'], 'impact_revision': impact['impact_revision']})
    return find_asset(client, name) is None


async def baseline():
    async with Client(MCP_URL, mode='legacy') as client:
        tools = [tool.name for tool in await client.list_tools()]
        result = await client.call_tool('call_tool', {'name': 'connection_status', 'arguments': {}}, raise_on_error=False)
        return tools, result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data-root', required=True, type=Path, help='Existing isolated test data root')
    args = parser.parse_args()
    run_id = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ') + '-' + uuid4().hex
    run = ROOT / '.artifact' / 'pi-astrophoto-smoke' / run_id
    sessions = run / 'sessions'
    sessions.mkdir(parents=True)
    config_dir = run / '.pi'
    config_dir.mkdir()
    (config_dir / 'mcp.json').write_text(json.dumps({'mcpServers': {'astrophoto': {
        'url': MCP_URL, 'exposure': 'direct'}}}, indent=2), encoding='utf-8')
    source = run / 'synthetic-stars.fits'
    name = 'pi-test-' + uuid4().hex
    report = {'run_id': run_id, 'status': 'failed', 'checks': {}, 'cleanup': 'not_started'}
    checks = report['checks']
    receipt = None
    attempted = False
    with httpx.Client(base_url=HOST_URL, headers={'X-AstroPhoto-Agent': '1'}, trust_env=False, timeout=10) as host:
        try:
            status = isolated_host(host, args.data_root)
            checks['data_home'] = status['data_home']
            if find_asset(host, name) is not None:
                raise RuntimeError('Generated test name already exists')
            pi = shutil.which('pi.cmd' if os.name == 'nt' else 'pi')
            if not pi:
                raise RuntimeError('Pi executable was not found')
            checks['pi_version'] = subprocess.run([pi, '--version'], capture_output=True, text=True,
                                                   timeout=20, check=True).stdout.strip()
            tools, connection = asyncio.run(baseline())
            if connection.is_error or connection.data.get('storage_status') != 'ready' or connection.data.get('address', '').rstrip('/') != HOST_URL:
                raise RuntimeError('MCP is not bound to the isolated ready host')
            checks['mcp_tools'] = tools
            image = np.zeros((32, 32), dtype=np.uint16)
            image[8, 11], image[18, 20], image[25, 4] = 50000, 35000, 20000
            fits.writeto(source, image, overwrite=False)
            prompt = (f'请把天文照片 {source} 导入 AstroPhoto 素材库，类型为 image_result，'
                      f'名称严格使用 {name}。请使用 library_import 并查询任务结果；不要修改其他素材。')
            command = [pi, '--mode', 'json', '--session-dir', str(sessions), '--approve', '--no-extensions',
                       '--extension', 'builtin:mcp', '--no-builtin-tools', '--no-skills', '--no-context-files', prompt]
            attempted = True
            with (run / 'events.jsonl').open('w', encoding='utf-8') as events, (run / 'stderr.log').open('w', encoding='utf-8') as errors:
                process = subprocess.run(command, cwd=run, stdout=events, stderr=errors, timeout=240, check=False)
            checks['pi_exit_code'] = process.returncode
            tokens = event_tokens(run / 'events.jsonl')
            checks['observed_task_ids'] = sorted(tokens)
            checks['pi_called_import'] = pi_import_requested(run / 'events.jsonl')
            receipt = wait_for_receipt(host, tokens, name) if tokens else None
            row = find_asset(host, name)
            checks['import_receipt'] = receipt
            checks['asset_id'] = row.get('id') if row else None
            if (process.returncode != 0 or not checks['pi_called_import'] or receipt is None
                    or receipt.get('phase') != 'completed' or receipt.get('status') != 'completed'
                    or receipt.get('receipt', {}).get('copied') != 1
                    or receipt.get('receipt', {}).get('catalog_id') != (row or {}).get('id')):
                raise RuntimeError('Pi import was not independently confirmed by the public API')
            report['status'] = 'passed'
        except (OSError, subprocess.SubprocessError, ValueError, RuntimeError, httpx.HTTPError) as exc:
            report['error'] = f'{type(exc).__name__}: {exc}'
        finally:
            if attempted:
                try:
                    if receipt is None:
                        tokens = event_tokens(run / 'events.jsonl')
                        receipt = wait_for_receipt(host, tokens, name) if tokens else None
                    if receipt is None:
                        report['cleanup'] = 'unconfirmed'
                        report['status'] = 'failed'
                    else:
                        report['cleanup'] = 'complete' if clean_asset(host, name, receipt) else 'unconfirmed'
                        if report['cleanup'] != 'complete':
                            report['status'] = 'failed'
                except (OSError, ValueError, RuntimeError, httpx.HTTPError) as exc:
                    report['cleanup'] = 'unconfirmed'
                    report['cleanup_error'] = f'{type(exc).__name__}: {exc}'
                    report['status'] = 'failed'
            if report['cleanup'] in {'complete', 'not_started'}:
                source.unlink(missing_ok=True)
    (run / 'result.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report['status'] == 'passed' else 1


if __name__ == '__main__':
    sys.exit(main())
