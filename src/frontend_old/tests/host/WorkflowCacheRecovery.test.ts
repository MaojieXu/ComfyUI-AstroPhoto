import { reactive } from 'vue';
import { expect, test, vi } from 'vitest';
import type { ComfyApp } from '../../src/host/comfy';
import { startWorkflowCache, workflowCache } from '../../src/host/workflowCache';

test('a rejected cache snapshot wakes the preview when retry later succeeds', async () => {
  vi.useFakeTimers();
  const events = new EventTarget();
  const workflow = { instanceId: 'draft', activeState: null };
  const host = {
    extensionManager: { workflow: { openWorkflows: [workflow], activeWorkflow: workflow, isBusy: false } },
    api: events, isGraphReady: true, configuringGraph: false,
    rootGraphOrUndefined: { nodes: [], events: new EventTarget() },
  } as unknown as ComfyApp;
  const sent: { cache_snapshot: { revision: number } }[] = [];
  const socket = { readyState: WebSocket.OPEN, send: (value: string) => sent.push(JSON.parse(value)) } as WebSocket;
  try {
    startWorkflowCache(host);
    const cache = workflowCache(host)!;
    cache.setConnection(socket);
    expect(sent).toHaveLength(0);
    cache.setStorageReady(true);
    expect(sent).toHaveLength(1);
    const original = cache.generation.value;
    cache.acknowledge(socket, { revision: sent[0].cache_snapshot.revision, error: 'STORAGE_NOT_OPEN' });
    await vi.advanceTimersByTimeAsync(2501);
    await vi.advanceTimersByTimeAsync(300);
    expect(sent).toHaveLength(2);
    cache.acknowledge(socket, { revision: sent[1].cache_snapshot.revision, error: null });
    await vi.advanceTimersByTimeAsync(0);
    expect(cache.generation.value).toBe(original + 1);
    expect(await cache.tabId()).toBeTruthy();

    cache.setConnection();
    cache.setConnection(socket);
    await vi.advanceTimersByTimeAsync(300);
    expect(sent).toHaveLength(2);
    cache.setStorageReady(true);
    expect(sent).toHaveLength(3);
    cache.acknowledge(socket, { revision: sent[2].cache_snapshot.revision, error: null });
  } finally {
    vi.useRealTimers();
  }
});

test('same-name drafts survive switching and save-as but never inherit a closed tracker', () => {
  vi.useFakeTimers();
  try {
    const tab = (instanceId: string) => ({ instanceId, filename: 'same.json', activeState: null, changeTracker: {} });
    const workflow = reactive({ openWorkflows: [tab('a'), tab('b')], activeWorkflow: tab('a'), isBusy: false });
    workflow.activeWorkflow = workflow.openWorkflows[0];
    const host = { extensionManager: { workflow }, api: new EventTarget(), isGraphReady: true,
      rootGraphOrUndefined: { nodes: [], events: new EventTarget() } } as unknown as ComfyApp;
    startWorkflowCache(host);
    const cache = workflowCache(host)!;
    const ids = () => cache.canvases().map(c => c.canvas_id);
    const [a,b] = ids();
    expect(a).not.toBe(b);
    workflow.activeWorkflow = workflow.openWorkflows[1];
    expect(cache.canvases().map(c => c.active)).toEqual([false,true]);
    cache.beginLoad();
    expect(() => cache.canvases()).toThrow('CANVAS_BUSY');
    cache.endLoad();
    workflow.openWorkflows[0].filename = 'renamed.json';
    expect(ids()).toEqual([a,b]);
    workflow.openWorkflows.push(tab('saved'));
    const opened = host.extensionManager.workflow.openWorkflows;
    cache.rebind(opened[0], opened[2]);
    workflow.openWorkflows = [workflow.openWorkflows[2], workflow.openWorkflows[1]];
    expect(ids()).toEqual([a,b]);
    workflow.openWorkflows[0] = tab('saved');
    expect(ids()[0]).not.toBe(a);
    expect(ids()[1]).toBe(b);
  } finally { vi.clearAllTimers(); vi.useRealTimers(); }
});
