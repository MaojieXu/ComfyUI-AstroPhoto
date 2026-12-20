import { onScopeDispose, ref, shallowRef } from 'vue';
import { ApiError, displayError } from '../api/client';

export function useMutation() {
  const controller = new AbortController();
  const pending = ref(false);
  const error = shallowRef<ApiError>();
  onScopeDispose(() => controller.abort());

  async function run(action: (signal: AbortSignal) => Promise<void>) {
    const { signal } = controller;
    if (signal.aborted || pending.value) return;
    pending.value = true;
    error.value = undefined;
    try {
      await action(signal);
    } catch (reason) {
      if (!signal.aborted) error.value = displayError(reason);
    } finally {
      if (!signal.aborted) pending.value = false;
    }
  }
  return { run, pending, error };
}
