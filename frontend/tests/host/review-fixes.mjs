import assert from 'node:assert/strict';
import { randomUUID } from 'node:crypto';
import { chromium } from 'playwright';

const url = process.env.COMFYUI_TEST_URL;
assert(url && ['localhost', '127.0.0.1'].includes(new URL(url).hostname));
const mcpUrl = process.env.ASTROPHOTO_TEST_MCP_URL || 'http://127.0.0.1:8765/mcp';
assert.equal(new URL(mcpUrl).hostname, '127.0.0.1');
let sessionId;
let next = 0;
async function rpc(method, params, notification = false) {
  const id = notification ? undefined : ++next;
  const response = await fetch(mcpUrl, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Accept: 'application/json, text/event-stream',
      ...(sessionId ? { 'Mcp-Session-Id': sessionId } : {}),
      'MCP-Protocol-Version': '2025-11-25',
    },
    body: JSON.stringify({ jsonrpc: '2.0', ...(id === undefined ? {} : { id }), method, params }),
    signal: AbortSignal.timeout(20000),
  });
  if (!response.ok) throw new Error(`${method}: HTTP ${response.status}`);
  sessionId = response.headers.get('mcp-session-id') || sessionId;
  if (notification) return;
  const text = await response.text();
  const payload = response.headers.get('content-type')?.includes('text/event-stream')
    ? text.split(/\r?\n/).filter(line => line.startsWith('data:')).map(line => line.slice(5).trim()).join('\n')
    : text;
  const reply = JSON.parse(payload);
  if (reply.id !== id) throw new Error(`${method}: unexpected response id`);
  if (reply.error) throw new Error(JSON.stringify(reply.error));
  return reply.result;
}
async function closeMcp() {
  if (sessionId) {
    const response = await fetch(mcpUrl, { method: 'DELETE', headers: {
      'Mcp-Session-Id': sessionId, 'MCP-Protocol-Version': '2025-11-25',
    }, signal: AbortSignal.timeout(5000) });
    if (!response.ok) throw new Error(`MCP disconnect: HTTP ${response.status}`);
  }
}
async function tool(name, args = {}) {
  const result = await rpc('tools/call', { name: 'call_tool', arguments: { name, arguments: args } });
  if (result.isError) throw new Error(result.content[0]?.text);
  return result.structuredContent ?? JSON.parse(result.content[0].text);
}

let browser;
try {
  await rpc('initialize', { protocolVersion: '2025-11-25', capabilities: {}, clientInfo: { name: 'review-fixes', version: '1' } });
  await rpc('notifications/initialized', {}, true);
  const bound = await tool('connection_status');
  const hostOrigin = value => {
    const parsed = new URL(value);
    if (parsed.hostname === 'localhost') parsed.hostname = '127.0.0.1';
    return parsed.origin;
  };
  assert(bound.reachable && bound.astrophoto_loaded, 'MCP bound host is unavailable');
  assert.equal(hostOrigin(bound.address), hostOrigin(url), 'MCP is bound to a different ComfyUI host');
  browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1440, height: 960 } });
  await page.goto(url);
  await page.waitForFunction(() => window.comfyAPI?.app?.app?.isGraphReady);
  await page.keyboard.press('Escape');
  await page.getByTestId('astrophoto.sidebar-tab-button').evaluate(button => button.click());
  const nodes = page.getByRole('tab', { name: /^(Nodes|节点)$/ });
  await nodes.click();
  const folder = page.locator('.ap-node-tree [role=treeitem][aria-expanded]').first();
  await folder.waitFor();
  await folder.focus();
  const initial = await folder.getAttribute('aria-expanded');
  await page.keyboard.press('Enter');
  await page.waitForFunction(([el, previous]) => el.getAttribute('aria-expanded') !== previous, [await folder.elementHandle(), initial]);
  await page.keyboard.press('Space');
  assert.equal(await folder.getAttribute('aria-expanded'), initial);
  console.log('PASS real host category Enter/Space');

  let sessions;
  for (let attempt = 0; attempt < 40; attempt++) {
    sessions = await tool('canvas_list_sessions');
    if (sessions.sessions.some(item => item.state === 'completed')) break;
    await new Promise(resolve => setTimeout(resolve, 250));
  }
  const session = sessions.sessions.find(item => item.state === 'completed');
  assert(session);
  const workflow = { version: 0.4, nodes: [], links: [] };
  const good = await tool('workflow_import', { session_id: session.session_id, path: `good-${randomUUID()}.json`, workflow, request_id: randomUUID() });
  assert.equal(good.state, 'completed', JSON.stringify(good));
  await page.evaluate(() => {
    const api = window.comfyAPI.app.app.api;
    window.__originalListUserDataFullInfo = api.listUserDataFullInfo;
    api.listUserDataFullInfo = async () => { throw new Error('simulated workflow listing failure'); };
  });
  const failed = await tool('workflow_import', { session_id: session.session_id, path: `failed-${randomUUID()}.json`, workflow, request_id: randomUUID() });
  assert.equal(failed.state, 'partial', JSON.stringify(failed));
  assert.equal(failed.error, 'WORKFLOW_SYNC_FAILED');
  console.log('PASS real host workflow sync success and simulated listing failure');
} finally {
  await browser?.close();
  await closeMcp();
}
