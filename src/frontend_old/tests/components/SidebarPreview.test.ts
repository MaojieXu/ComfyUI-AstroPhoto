import { mount } from '@vue/test-utils';
import { defineComponent } from 'vue';
import { expect, test, vi } from 'vitest';
import { useStorageLifecycle } from '../../src/features/storage/useStorageLifecycle';
import { startWorkflowCache, workflowCache } from '../../src/host/workflowCache';
import { app, mountOptions } from '../host';
import { storageStatus } from '../host/fixtures';

test('closing and reopening the sidebar preserves a ready canvas until actual disconnect', async () => {
  Object.assign(app.extensionManager.workflow, { openWorkflows: [] });
  startWorkflowCache(app);
  const cache = workflowCache(app)!;
  cache.setConnection({ readyState: WebSocket.CONNECTING } as WebSocket);
  app.api.fetchApi.mockImplementation(async (path: string) => Response.json(path.endsWith('/previews/settings')
    ? { canvas: { width: 480, max_height: 320 }, canvas_min: 64, canvas_max: 4096, revision: 1, default_factor: 2 }
    : { ...storageStatus('ready'), lifecycle_status: 'ready', notices: [] }));
  const panel = defineComponent(() => {
    const storage = useStorageLifecycle();
    return () => String(storage.ready.value);
  });
  try {
    const first = mount(panel, mountOptions());
    await vi.waitFor(() => expect(first.text()).toBe('true'));
    const generation = cache.generation.value;
    first.unmount();
    expect(cache.storageReady.value).toBe(true);
    const second = mount(panel, mountOptions());
    await vi.waitFor(() => expect(second.text()).toBe('true'));
    expect(cache.generation.value).toBe(generation);
    second.unmount();
  } finally {
    cache.setConnection();
    Reflect.deleteProperty(app.extensionManager.workflow, 'openWorkflows');
  }
  expect(cache.storageReady.value).toBe(false);
});
