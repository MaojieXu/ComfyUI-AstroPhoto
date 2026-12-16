/** Opt-in only. Creates one managed result in the isolated development library. */
import assert from 'node:assert/strict';
import { randomUUID } from 'node:crypto';
import { setTimeout as delay } from 'node:timers/promises';
import { tool, url } from './canvas-client.mjs';
import { multiply, withDraft } from './canvas-drafts.mjs';

await withDraft(async ({page, canvas_id, replace, read}) => {
  page.on('pageerror', error => console.error(error));
  page.on('response', response => {
    if (response.status() >= 400) console.warn(response.status(), new URL(response.url()).pathname);
  });
  const request_id = randomUUID();
  const name = 'Basic Nodes ' + request_id;
  const catalog = JSON.stringify({catalog:{kind:'image_result', name}});
  const nodes = multiply().slice(0, 2);
  await replace([...nodes, [15, 'AstroPhotoCollectResult', {catalog}, {source:[12,0]}]]);
  const {revision} = await read();
  const receipt = await tool('workflow_run', {canvas_id, revision, request_id});
  assert.equal(receipt.task_id, request_id, JSON.stringify(receipt));
  let task;
  for (let i = 0; i < 90; i++) {
    const response = await fetch(new URL('/history/' + request_id, url), {signal: AbortSignal.timeout(5000)});
    assert(response.ok, 'History HTTP ' + response.status);
    const run = (await response.json())[request_id];
    if (run) {
      assert.equal(run.status.status_str, 'success', JSON.stringify(run.status));
      [task] = run.outputs['15'].astrophoto_import_task;
      break;
    }
    await delay(500);
  }
  assert(task, 'Missing import receipt for ' + request_id);
  for (let i = 0; i < 90; i++) {
    const result = await tool('library_import_status', {task});
    if (result.phase === 'completed') {
      assert.equal(result.imported, 1, JSON.stringify(result));
      console.log({request_id, task, name, imported:result.imported});
      return;
    }
    assert.notEqual(result.phase, 'failed', JSON.stringify(result));
    await delay(500);
  }
  throw new Error('Import did not finish for ' + task);
});
