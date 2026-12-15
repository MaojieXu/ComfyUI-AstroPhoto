import { watch } from 'vue';
import { app } from './comfy';
import { workflowCache } from './workflowCache';

/** Coalesce library changes while the current storage is ready. */
export function subscribeLibraryChanges(callback: () => void, scope: 'equipment' | 'library' = 'library') {
  const event = scope === 'library' ? 'astrophoto.library_changed' : 'astrophoto.equipment_changed';
  let timer: ReturnType<typeof setTimeout> | undefined;
  const ready = workflowCache(app)?.storageReady;
  const stopWatching = ready && watch(ready, value => {
    if (!value) clearTimeout(timer);
  }, { flush: 'sync' });
  const changed = () => {
    clearTimeout(timer);
    if (!ready?.value) return;
    timer = setTimeout(() => {
      if (ready.value) callback();
    }, 250);
  };
  const events: EventTarget = app.api;
  events.addEventListener(event, changed);
  return () => {
    clearTimeout(timer);
    stopWatching?.();
    events.removeEventListener(event, changed);
  };
}
