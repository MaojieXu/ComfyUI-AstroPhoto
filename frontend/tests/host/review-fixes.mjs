import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { randomUUID } from 'node:crypto';
import { createInterface } from 'node:readline';
import { fileURLToPath } from 'node:url';
import { chromium } from 'playwright';

const url = process.env.COMFYUI_TEST_URL;
assert(url && ['localhost', '127.0.0.1'].includes(new URL(url).hostname));
const defaultPython = process.platform === 'win32' ? '../../../.venv/Scripts/python.exe' : '../../../.venv/bin/python';
const python = process.env.ASTROPHOTO_TEST_PYTHON || fileURLToPath(new URL(defaultPython, import.meta.url));
const mcp = spawn(python, ['-m', 'astrophoto_mcp', '--comfy-url', url], { stdio: ['pipe', 'pipe', 'inherit'] });
const pending = new Map();
let id = 0;
createInterface({ input: mcp.stdout }).on('line', line => {
  const reply = JSON.parse(line);
  pending.get(reply.id)?.(reply);
});
function rpc(method, params) {
  const requestId = ++id;
  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => reject(new Error(`${method} timed out`)), 20000);
    pending.set(requestId, reply => {
      clearTimeout(timer);
      pending.delete(requestId);
      if (reply.error) reject(new Error(JSON.stringify(reply.error)));
      else resolve(reply.result);
    });
    mcp.stdin.write(JSON.stringify({ jsonrpc: '2.0', id: requestId, method, params }) + '\n');
  });
}
async function tool(name, args = {}) {
  const result = await rpc('tools/call', { name: 'call_tool', arguments: { name, arguments: args } });
  if (result.isError) throw new Error(result.content[0]?.text);
  return result.structuredContent ?? JSON.parse(result.content[0].text);
}

let browser;
try {
  await rpc('initialize', { protocolVersion: '2025-11-25', capabilities: {}, clientInfo: { name: 'review-fixes', version: '1' } });
  mcp.stdin.write('{"jsonrpc":"2.0","method":"notifications/initialized"}\n');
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
  mcp.stdin.end();
  mcp.kill();
}
