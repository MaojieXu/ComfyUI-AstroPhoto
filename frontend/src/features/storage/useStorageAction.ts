import { onScopeDispose, ref } from 'vue';
import { displayError } from '../../api/client';

export function useStorageAction() {
  const lifetime = new AbortController();
  const pending = ref(false);
  const error = ref('');
  const details = ref<Record<string, unknown>>();
  onScopeDispose(() => lifetime.abort());

  async function run(action: (signal: AbortSignal) => Promise<void>) {
    const { signal } = lifetime;
    if (signal.aborted || pending.value) return;

    pending.value = true;
    error.value = '';
    details.value = undefined;
    try {
      await action(signal);
    } catch (cause) {
      if (!signal.aborted) {
        const problem = displayError(cause);
        error.value = problem.code;
        details.value = problem.details;
      }
    } finally {
      if (!signal.aborted) pending.value = false;
    }
  }

  return { pending, error, details, run };
}
