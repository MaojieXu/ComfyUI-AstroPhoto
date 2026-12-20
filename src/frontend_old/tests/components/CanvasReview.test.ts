import { expect, test, vi } from 'vitest';
import { resolvePatch } from '../../src/host/workflowDocument';
import * as preflight from '../../src/host/importPreflight';
import { runCanvas } from '../../src/host/canvasRun';
import type { ComfyApp } from '../../src/host/comfy';

test('disconnect and change a widget atomically on a detached draft', () => {
  const before = {version:0.4,nodes:[{id:1,type:'Scale',pos:[0,0],inputs:[{name:'width',type:'INT',link:1}],
    widgets_values:[64]}],links:[[1,2,0,1,0,'INT']]};
  const patch = [{op:'remove',path:'/links/0'}, {op:'replace',path:'/nodes/0/inputs/0/link',value:null},
    {op:'replace',path:'/nodes/0/widgets_values/0',value:96}];
  expect(resolvePatch(before,[...patch,{op:'remove',path:'/nodes/2'}])).toMatchObject({state:'rejected',failed_index:3});
  expect(resolvePatch(before,patch)).toMatchObject({state:'ready',graph:{links:[],nodes:[{inputs:[{link:null}],widgets_values:[96]}]}});
  expect(before.nodes[0].widgets_values).toEqual([64]);
  expect(before.links).toHaveLength(1);
});

vi.mock('../../src/host/importPreflight', { spy: true });

test.each(['native','edit','switch'])('promoted callbacks and preflight boundary %s', async mode => {
  let active = true;
  let observed = 0;
  const check = vi.mocked(preflight.checkImports).mockImplementation(async output=>{
    observed = Number(output['1'].inputs.factor);
    if (mode==='switch') active=false;
    else promotedValue=20;
  });
  let promotedValue = 11;
  const transmitted: Record<string, unknown>[] = [];
  const api = {
    fetchApi: vi.fn(async (path: string, options?: RequestInit) => {
      if (path.startsWith('/jobs/')) return new Response(null, { status: 404 });
      transmitted.push(JSON.parse(String(options?.body)));
      return Response.json({ prompt_id: 'request-1' });
    }),
    async queuePrompt(_number: number, data: { output: unknown }) {
      return (await this.fetchApi('/prompt', { method: 'POST',
        body: JSON.stringify({ prompt: data.output }) })).json();
    },
  };
  const host = {
    api, processingQueue: false, queueItems: [] as { requestId: number; batchCount: number }[], nextQueueRequestId: 1,
    rootGraph: { serialize: () => ({}) },
    graphToPrompt: vi.fn(async () => ({ output: mode==='native' ? { value: promotedValue } :
      {'1':{class_type:'AstroPhotoCollectResult',inputs:{factor:promotedValue}}}, workflow: {} })),
    queuePrompt: vi.fn(async function (this: { queueItems: { requestId: number; batchCount: number }[];
      nextQueueRequestId: number; graphToPrompt: () => Promise<{ output: unknown }> }) {
      this.queueItems.push({ requestId: this.nextQueueRequestId++, batchCount: 1 });
      this.queueItems.pop();
      // Model the native queue's promoted-widget before/after phases.
      promotedValue++;
      const prompt = await this.graphToPrompt();
      await api.queuePrompt(0, prompt);
      promotedValue++;
      return true;
    }),
  } as unknown as ComfyApp;
  const original=host.api.queuePrompt;
  const submit=runCanvas(host,'request-1',()=>{if (!active) throw new Error('CANVAS_TARGET_CHANGED');});
  try {
    if (mode==='switch') {
      await expect(submit).rejects.toThrow('CANVAS_TARGET_CHANGED');
      expect(transmitted).toEqual([]);
      return;
    }
    const receipt=await submit;
    if (mode==='edit') {
      // P1-02 characterization: preflight currently forwards the already converted graph.
      expect(observed).toBe(12);
      expect(promotedValue).toBe(21);
      expect(transmitted).toEqual([{prompt:{'1':{class_type:'AstroPhotoCollectResult',inputs:{factor:12}}},prompt_id:'request-1'}]);
      return;
    }
    expect(receipt).toEqual({ state: 'completed', task_id: 'request-1' });
    expect(transmitted).toEqual([{ prompt: { value: 12 }, prompt_id: 'request-1' }]);
    expect(promotedValue).toBe(13);
    expect(host.queuePrompt).toHaveBeenCalledOnce();
  } finally {
    check.mockRestore();
    expect(host.api.queuePrompt).toBe(original);
  }
});

test('a later native run retains its own ID when the host processes its queue LIFO', async () => {
  let release!: () => void;
  const authentication = new Promise<void>(resolve => { release = resolve; });
  const transmitted: { prompt_id?: string; prompt: number }[] = [];
  const api = {
    fetchApi: vi.fn(async (path: string, options?: RequestInit) => {
      if (path.startsWith('/jobs/')) return new Response(null, { status: 404 });
      const body = JSON.parse(String(options?.body));
      transmitted.push(body);
      return Response.json({ prompt_id: body.prompt_id || 'native-id' });
    }),
    async queuePrompt(_number: number, data: { output: number }) {
      return (await this.fetchApi('/prompt', { method: 'POST',
        body: JSON.stringify({ prompt: data.output }) })).json();
    },
  };
  let currentRequest = 0;
  const host = {
    api, processingQueue: false, queueItems: [] as { requestId: number; batchCount: number }[], nextQueueRequestId: 1,
    rootGraph: { serialize: () => ({}) },
    graphToPrompt: vi.fn(async () => ({ output: currentRequest, workflow: {} })),
    async queuePrompt() {
      this.queueItems.push({ requestId: this.nextQueueRequestId++, batchCount: 1 });
      if (this.processingQueue) return false;
      this.processingQueue = true;
      await authentication;
      while (this.queueItems.length) {
        const item = this.queueItems.pop()!;
        if (!item.batchCount) continue;
        currentRequest = item.requestId;
        const prompt = await this.graphToPrompt();
        await api.queuePrompt(0, prompt);
      }
      this.processingQueue = false;
      return true;
    },
  };
  const run = runCanvas(host as unknown as ComfyApp, 'mcp-id', vi.fn());
  await vi.waitFor(() => expect(host.processingQueue).toBe(true));
  await host.queuePrompt();
  release();
  expect(await run).toEqual({ state: 'completed', task_id: 'mcp-id' });
  expect(transmitted).toEqual([{ prompt: 2 }, { prompt: 1, prompt_id: 'mcp-id' }]);
});

test('a changed graph is rejected before the target queue item runs its callbacks', async () => {
  let release!: () => void;
  const authentication = new Promise<void>(resolve => { release = resolve; });
  let revision = 1;
  let callbacks = 0;
  const api = { fetchApi: vi.fn(async () => new Response(null, { status: 404 })) };
  const host = {
    api, processingQueue: false, queueItems: [] as { requestId: number; batchCount: number }[], nextQueueRequestId: 1,
    rootGraph: { serialize: () => ({ revision }) },
    graphToPrompt: vi.fn(async () => ({})),
    async queuePrompt() {
      this.queueItems.push({ requestId: this.nextQueueRequestId++, batchCount: 1 });
      this.processingQueue = true;
      await authentication;
      const item = this.queueItems.pop()!;
      if (item.batchCount) callbacks++;
      this.processingQueue = false;
      return true;
    },
  };
  const guard = (check = true) => { if (check && revision !== 1) throw new Error('GRAPH_CONFLICT'); };
  const run = runCanvas(host as unknown as ComfyApp, 'mcp-id', guard);
  await vi.waitFor(() => expect(host.processingQueue).toBe(true));
  revision = 2;
  release();
  expect(await run).toEqual({ state: 'rejected', error: 'GRAPH_CONFLICT' });
  expect(callbacks).toBe(0);
});

test('a direct host submission during serialization does not receive the MCP task ID', async () => {
  let release!: () => void;
  const gate = new Promise<void>(resolve => { release = resolve; });
  const transmitted: { prompt: string; prompt_id?: string }[] = [];
  const api = {
    fetchApi: vi.fn(async (path: string, options?: RequestInit) => {
      if (path.startsWith('/jobs/')) return new Response(null, { status: 404 });
      const body = JSON.parse(String(options?.body));
      transmitted.push(body);
      return Response.json({ prompt_id: body.prompt_id || 'other-id' });
    }),
    async queuePrompt(_number: number, data: { output: string }) {
      return (await this.fetchApi('/prompt', { method: 'POST',
        body: JSON.stringify({ prompt: data.output }) })).json();
    },
  };
  let serializing = false;
  const host = {
    api, processingQueue: false, queueItems: [] as { requestId: number; batchCount: number }[], nextQueueRequestId: 1,
    rootGraph: { serialize: () => ({}) },
    async graphToPrompt() { serializing = true; await gate; return { output: 'mcp', workflow: {} }; },
    async queuePrompt() {
      this.queueItems.push({ requestId: this.nextQueueRequestId++, batchCount: 1 });
      this.processingQueue = true;
      this.queueItems.pop();
      const prompt = await this.graphToPrompt();
      await api.queuePrompt(0, prompt);
      this.processingQueue = false;
      return true;
    },
  };
  const run = runCanvas(host as unknown as ComfyApp, 'mcp-id', vi.fn());
  await vi.waitFor(() => expect(serializing).toBe(true));
  await api.queuePrompt(0, { output: 'other' });
  release();
  expect(await run).toEqual({ state: 'completed', task_id: 'mcp-id' });
  expect(transmitted).toEqual([{ prompt: 'other' }, { prompt: 'mcp', prompt_id: 'mcp-id' }]);
});

test('a graph edit during asynchronous serialization prevents submission', async () => {
  let release!: () => void;
  const gate = new Promise<void>(resolve => { release = resolve; });
  let revision = 1;
  let serializing = false;
  const api = { fetchApi: vi.fn(async () => new Response(null, { status: 404 })), queuePrompt: vi.fn() };
  const host = {
    api, processingQueue: false, queueItems: [] as { requestId: number; batchCount: number }[], nextQueueRequestId: 1,
    rootGraph: { serialize: () => ({ revision }) },
    async graphToPrompt() { serializing = true; await gate; return { output: {}, workflow: {} }; },
    async queuePrompt() {
      this.queueItems.push({ requestId: this.nextQueueRequestId++, batchCount: 1 });
      this.processingQueue = true;
      this.queueItems.pop();
      await this.graphToPrompt();
      await api.queuePrompt();
      return true;
    },
  };
  const run = runCanvas(host as unknown as ComfyApp, 'mcp-id', vi.fn());
  await vi.waitFor(() => expect(serializing).toBe(true));
  revision = 2;
  release();
  await expect(run).rejects.toThrow('GRAPH_CONFLICT');
  expect(api.queuePrompt).not.toHaveBeenCalled();
});

test('a replay whose host job exists keeps the original task ID', async () => {
  const host = { api: { fetchApi: vi.fn(async () => Response.json({ id: 'mcp-id', status: 'completed' })) } };
  expect(await runCanvas(host as unknown as ComfyApp, 'mcp-id', vi.fn()))
    .toEqual({ state: 'completed', task_id: 'mcp-id', reused: true });
});

test.each(['network', 'after-receipt', 'rejected'])('host failure %s preserves submission semantics', async failure => {
  const api = {
    fetchApi: vi.fn(async (path: string, _options?: RequestInit) => {
      if (path.startsWith('/jobs/')) return new Response(null, { status: 404 });
      if (failure === 'network') throw new TypeError('connection lost after send');
      return Response.json({ prompt_id: 'mcp-id' });
    }),
    async queuePrompt(_number: number, data: { output: unknown }) {
      if (failure === 'rejected') {
        await this.fetchApi('/prompt', { method: 'POST', body: JSON.stringify({ prompt: data.output }) });
        throw { status: 400, response: { node_errors: { '1': { errors: [] } } } };
      }
      return (await this.fetchApi('/prompt', { method: 'POST', body: JSON.stringify({ prompt: data.output }) })).json();
    },
  };
  const host = {
    api, processingQueue: false, queueItems: [] as { requestId: number; batchCount: number }[], nextQueueRequestId: 1,
    rootGraph: { serialize: () => ({}) },
    async graphToPrompt() { return { output: {}, workflow: {} }; },
    async queuePrompt() {
      this.queueItems.push({ requestId: this.nextQueueRequestId++, batchCount: 1 });
      this.queueItems.pop();
      const prompt = await this.graphToPrompt();
      await api.queuePrompt(0, prompt);
      throw new Error('host failed after receipt');
    },
  };
  const result = await runCanvas(host as unknown as ComfyApp, 'mcp-id', vi.fn());
  expect(result).toEqual(failure === 'network' ? { state: 'unconfirmed' }
    : failure === 'rejected' ? { state: 'rejected', error: 'PROMPT_REJECTED', node_errors: { '1': { errors: [] } } }
      : { state: 'completed', task_id: 'mcp-id' });
});
