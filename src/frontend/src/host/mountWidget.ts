import { createApp, type Component } from 'vue';
import { reportComponentErrors } from '../api/failureReporting';
import type { FrontendBundle } from '../bundles/types';
import { createFrontendI18n } from '../i18n';
import type { ComfyApp } from './comfy';
import { watchLocale } from './locale';

export function mountWidget(host: ComfyApp, content: HTMLElement, view: Component,
  props: Record<string, unknown>, bundles: readonly FrontendBundle[] = []) {
  const i18n = createFrontendI18n(bundles);
  const stop = watchLocale(host, content, locale => { i18n.global.locale.value = locale; });
  const root = createApp(view, props);
  reportComponentErrors(root, 'nodes');
  // Vue handles setup/render failures internally. Report them as usual, then let
  // the node owner roll back the initial mount and offer a fresh attempt.
  const report = root.config.errorHandler;
  let failure: { error: unknown } | undefined;
  root.config.errorHandler = (error, instance, info) => {
    failure ??= { error };
    report?.(error, instance, info);
  };
  try {
    root.use(i18n).mount(content);
  } catch (error) {
    stop();
    throw error;
  } finally {
    root.config.errorHandler = report;
  }
  const dispose = () => { stop(); root.unmount(); };
  if (failure) {
    dispose();
    throw failure.error;
  }
  return dispose;
}
