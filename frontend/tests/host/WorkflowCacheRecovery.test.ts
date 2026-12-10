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
