import type { FrontendBundle } from './types';

export function isNodeAvailable(bundles: readonly FrontendBundle[], available: Readonly<Record<string, boolean>>, id: string) {
  return bundles.every(bundle => !bundle.nodeAvailability?.owns(id) || available[bundle.id] === true);
}

export function checkNodeAvailability(bundles: readonly FrontendBundle[], signal: AbortSignal | undefined, ids?: readonly string[], timeoutMs = 3000) {
  return bundles.filter(bundle => bundle.nodeAvailability && (!ids || ids.some(type => bundle.nodeAvailability?.owns(type))))
    .map(async ({ id, nodeAvailability }) => {
      const deadline = AbortSignal.timeout(timeoutMs);
      const bounded = signal ? AbortSignal.any([signal, deadline]) : deadline;
      let stop: (() => void) | undefined;
      try {
        bounded.throwIfAborted();
        const timeout = new Promise<never>((_, reject) => {
          stop = () => reject(bounded.reason);
          bounded.addEventListener('abort', stop, { once: true });
        });
        const value = await Promise.race([nodeAvailability!.available(bounded), timeout]);
        return { id, value, error: undefined };
      } catch (error) {
        signal?.throwIfAborted();
        return { id, value: false, error: error ?? new Error('NODE_STATUS_FAILED') };
      } finally {
        if (stop) bounded.removeEventListener('abort', stop);
      }
    });
}
