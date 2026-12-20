import { ref, shallowRef, watch } from 'vue';
import { displayError } from '@/api/client';
import { fetchStorageLifecycle, openPanelStorage, type StorageLifecycle } from '@/api/status';
import type { ComfyApp } from '@/host/comfy';
import { workflowCache } from '@/host/workflowCache';
import { getPreviewSettings, invalidatePreviewSettings } from '@/node_components/preview/settings';

const sessions = new WeakMap<ComfyApp, ReturnType<typeof createSession>>();

export function startStorageSession(host: ComfyApp) {
  let session = sessions.get(host);
  if (!session) {
    session = createSession(host);
    sessions.set(host, session);
  }
  return session;
}

export function storageSession(host: ComfyApp) {
  return sessions.get(host);
}

function createSession(host: ComfyApp) {
  const cache = workflowCache(host);
  const lifecycle = shallowRef<StorageLifecycle | null>(null);
  const failure = shallowRef<ReturnType<typeof displayError>>();
  const settingsFailure = shallowRef<ReturnType<typeof displayError>>();
  const ready = ref(false);
  const foreground = ref(!document.hidden);
  let connected = true;
  let timer: ReturnType<typeof setTimeout> | undefined;
  let request: AbortController | undefined;
  let resetting = false;

  function pause() {
    clearTimeout(timer);
    request?.abort();
    request = undefined;
  }

  function invalidate() {
    pause();
    ready.value = false;
    invalidatePreviewSettings();
    cache?.setStorageReady(false);
  }

  async function refresh(retry = false) {
    if (resetting || !connected || document.hidden) return;
    pause();
    const { signal } = request = new AbortController();
    let delay = 1000;
    try {
      let state = await fetchStorageLifecycle(signal);
      if (signal.aborted) return;
      if (retry && ['waiting_retry','waiting_user','not_open'].includes(state.lifecycle_status)) {
        await openPanelStorage(signal);
        state = await fetchStorageLifecycle(signal);
        if (signal.aborted) return;
      }
      failure.value = undefined;
      lifecycle.value = state;
      const phase = state.lifecycle_status;
      ready.value = phase === 'ready';
      if (!ready.value) {
        invalidatePreviewSettings();
        cache?.setStorageReady(false);
      }
      delay = phase === 'waiting_retry' ? 5000 : ['ready','waiting_user'].includes(phase) ? 10000 : 1000;
      if (ready.value && (!cache?.storageReady.value || !foreground.value)) {
        try {
          await getPreviewSettings(signal);
          if (signal.aborted) return;
          settingsFailure.value = undefined;
          cache?.setStorageReady(true);
        } catch (error) {
          if (signal.aborted) return;
          settingsFailure.value = displayError(error);
          cache?.setStorageReady(false);
          delay = 5000;
        }
      }
    } catch (error) {
      if (signal.aborted) return;
      ready.value = false;
      cache?.setStorageReady(false);
      failure.value = displayError(error);
    } finally {
      if (!signal.aborted) {
        request = undefined;
        foreground.value = !document.hidden;
        if (lifecycle.value?.lifecycle_status !== 'closed' || failure.value)
          timer = setTimeout(() => void refresh(), delay);
      }
    }
  }

  function hide() {
    foreground.value = false;
    pause();
  }
  function resume() { if (!document.hidden) void refresh(); }
  const events = new AbortController();
  const visibility = () => document.hidden ? hide() : resume();
  const disconnect = () => { connected = false; invalidate(); };
  const reconnect = () => { connected = true; invalidate(); resume(); };
  document.addEventListener('visibilitychange', visibility, events);
  window.addEventListener('pagehide', hide, events);
  window.addEventListener('pageshow', event => { if (event.persisted) resume(); }, events);
  host.api.addEventListener('reconnecting', disconnect);
  host.api.addEventListener('reconnected', reconnect);
  const unwatch = cache && watch(cache.connected, online => {
    if (!online) { invalidate(); resume(); }
  }, { flush: 'sync' });
  resume();
  return { lifecycle, ready, foreground, failure, settingsFailure, refresh,
    dispose() {
      pause();
      events.abort();
      unwatch?.();
      host.api.removeEventListener('reconnecting',disconnect);
      host.api.removeEventListener('reconnected',reconnect);
      sessions.delete(host);
    },
    beginReset() { resetting = true; invalidate(); },
    endReset() { resetting = false; resume(); },
  };
}
