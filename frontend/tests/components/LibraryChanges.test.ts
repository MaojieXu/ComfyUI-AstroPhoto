import { expect, test, vi } from 'vitest';
import { subscribeLibraryChanges } from '../../src/host/libraryChanges';
import { startWorkflowCache, workflowCache } from '../../src/host/workflowCache';
import { app } from '../host';

test('library changes refresh only while storage is ready', async () => {
  vi.useFakeTimers();
  startWorkflowCache(app);
  const cache = workflowCache(app)!;
  const refresh = vi.fn();
  const stop = subscribeLibraryChanges(refresh);
  const changed = () => app.api.dispatchEvent(new Event('astrophoto.library_changed'));
  try {
    changed();
    app.api.dispatchEvent(new Event('reconnected'));
    await vi.advanceTimersByTimeAsync(250);
    expect(refresh).not.toHaveBeenCalled();

    cache.setStorageReady(true);
    changed();
    cache.setStorageReady(false);
    cache.setStorageReady(true);
    await vi.advanceTimersByTimeAsync(250);
    expect(refresh).not.toHaveBeenCalled();

    changed();
    changed();
    await vi.advanceTimersByTimeAsync(250);
    expect(refresh).toHaveBeenCalledTimes(1);
    stop();
    changed();
    await vi.advanceTimersByTimeAsync(250);
    expect(refresh).toHaveBeenCalledTimes(1);
  } finally {
    stop();
    cache.setStorageReady(false);
    vi.useRealTimers();
  }
});
