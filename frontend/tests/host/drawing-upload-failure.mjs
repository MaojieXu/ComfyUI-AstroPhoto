import assert from 'node:assert/strict';
import { mkdir } from 'node:fs/promises';
import { resolve, join } from 'node:path';
import { chromium } from 'playwright';

const url = process.env.COMFYUI_TEST_URL;
const evidence = process.env.ASTROPHOTO_DRAWING_EVIDENCE;
assert(url && evidence && ['127.0.0.1', 'localhost'].includes(new URL(url).hostname),
  'Set a loopback COMFYUI_TEST_URL and ASTROPHOTO_DRAWING_EVIDENCE for an isolated host');
const output = resolve(evidence);
await mkdir(output, { recursive: true });
const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
const prompts = [];
let uploads = 0;
page.on('request', request => {
  if (request.method() === 'POST' && new URL(request.url()).pathname.endsWith('/prompt')) prompts.push(request);
});
await page.route('**/upload/image', async route => {
  uploads++;
  await route.fulfill({ status: 503, json: { error: 'injected upload failure' } });
});
try {
  await page.goto(url, { waitUntil: 'domcontentloaded' });
  await page.waitForFunction(() => window.comfyAPI?.app?.app?.isGraphReady && window.LiteGraph?.registered_node_types['vue-basic'],
    null, { timeout: 60000 });
  await page.waitForTimeout(2500);
  await page.keyboard.press('Escape');
  await page.evaluate(async () => {
    const app = window.comfyAPI.app.app;
    await app.extensionManager.setting.set('Comfy.Locale', 'en');
    await app.extensionManager.setting.set('Comfy.ColorPalette', 'dark');
    app.rootGraph.clear();
    const drawing = window.LiteGraph.createNode('vue-basic');
    const outputNode = window.LiteGraph.createNode('PreviewImage');
    drawing.pos = [100, 80]; outputNode.pos = [650, 80];
    app.rootGraph.add(drawing); app.rootGraph.add(outputNode); drawing.connect(0, outputNode, 0);
    app.canvas.ds.scale = 0.85;
    app.canvas.ds.offset = [80, 80];
    app.canvas.setDirty(true, true);
  });
  const canvas = page.locator('.drawing-board canvas').first();
  await canvas.waitFor({ timeout: 30000 });
  await canvas.evaluate(element => {
    const rect = element.getBoundingClientRect();
    for (const [type, offset] of [['mousedown', 90], ['mousemove', 120], ['mouseup', 120]])
      element.dispatchEvent(new MouseEvent(type, { bubbles: true, clientX: rect.left + offset, clientY: rect.top + offset }));
  });
  const pixels = await canvas.evaluate(element => element.toDataURL());
  const message = 'Image upload failed. Check the connection and try again.';
  const submission = await page.evaluate(async () => {
    try { await window.comfyAPI.app.app.queuePrompt(0, 1); return { thrown: false }; }
    catch (error) { return { thrown: true, message: String(error?.message ?? error) }; }
  });
  if (submission.thrown) assert.match(submission.message, /Image upload failed/);
  const alert = page.locator('.astrophoto-drawing-widget [role="alert"]');
  await alert.filter({ hasText: message }).waitFor({ timeout: 15000 });
  assert.equal(uploads, 1);
  assert.equal(prompts.length, 0, 'host must not send a prompt after upload failure');
  assert.equal(await canvas.evaluate(element => element.toDataURL()), pixels, 'drawing pixels must remain');
  assert((await page.getByText(message, { exact: true }).count()) >= 2, 'node error and host notification must both be present');
  const layout = await page.evaluate(() => {
    const app = window.comfyAPI.app.app;
    const node = app.rootGraph.nodes.find(item => item.type === 'vue-basic');
    const bounds = document.querySelector('.drawing-board canvas').getBoundingClientRect();
    return { bottom: bounds.bottom, nodeBottom: app.canvas.canvas.getBoundingClientRect().top +
      (node.pos[1] + app.canvas.ds.offset[1] + node.size[1]) * app.canvas.ds.scale };
  });
  assert(layout.bottom <= layout.nodeBottom + 1, 'drawing must remain inside the node');
  await page.screenshot({ path: join(output, 'drawing-upload-failure.png') });
  await page.evaluate(async () => {
    const settings = window.comfyAPI.app.app.extensionManager.setting;
    await settings.set('Comfy.Locale', 'zh');
    await settings.set('Comfy.ColorPalette', 'light');
    window.dispatchEvent(new Event('focus'));
  });
  await alert.filter({ hasText: '图像上传失败，请检查连接后重试。' }).waitFor({ timeout: 15000 });
  assert.equal(await canvas.evaluate(element => element.toDataURL()), pixels, 'locale change must preserve drawing pixels');
  const lightLayout = await page.evaluate(() => {
    const app = window.comfyAPI.app.app;
    const node = app.rootGraph.nodes.find(item => item.type === 'vue-basic');
    return { bottom: document.querySelector('.drawing-board canvas').getBoundingClientRect().bottom,
      nodeBottom: app.canvas.canvas.getBoundingClientRect().top +
        (node.pos[1] + app.canvas.ds.offset[1] + node.size[1]) * app.canvas.ds.scale };
  });
  assert(lightLayout.bottom <= lightLayout.nodeBottom + 1, 'drawing must remain inside the node in light mode');
  await page.screenshot({ path: join(output, 'drawing-upload-failure-light-zh.png') });
  await page.unroute('**/upload/image');
  const submitted = page.waitForResponse(response => new URL(response.url()).pathname.endsWith('/prompt') && response.request().method() === 'POST',
    { timeout: 30000 });
  await page.evaluate(async () => { await window.comfyAPI.app.app.queuePrompt(0, 1); });
  const response = await submitted;
  assert.equal(response.status(), 200, 'retry submission must be accepted');
  const { prompt_id } = await response.json();
  assert(prompt_id, 'host must return a task identifier');
  let terminal;
  for (let attempt = 0; attempt < 60; attempt++) {
    const result = await page.request.get(new URL(`/api/jobs/${prompt_id}`, url).toString());
    if (result.ok()) {
      const job = await result.json();
      if (['completed', 'failed', 'cancelled'].includes(job.status)) { terminal = job; break; }
    }
    await page.waitForTimeout(250);
  }
  assert(terminal, 'host task must finish');
  assert.equal(terminal.status, 'completed', JSON.stringify(terminal.execution_error));
  assert(Object.values(terminal.outputs).some(value => Array.isArray(value.images) && value.images.length),
    'PreviewImage output must exist');
  await alert.waitFor({ state: 'hidden', timeout: 15000 });
  assert.equal(prompts.length, 1);
  process.stdout.write(JSON.stringify({ uploadFailureBlockedSubmission: true, pixelsPreserved: true,
    hostNotification: true, retryExecution: terminal.status }));
} finally {
  await browser.close();
}
