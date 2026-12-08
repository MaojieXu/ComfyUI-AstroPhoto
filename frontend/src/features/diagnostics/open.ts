import { createApp } from 'vue';
import { app } from '../../host/comfy';
import { createFrontendI18n } from '../../i18n';
import { watchLocale } from '../../host/locale';
import DiagnosticsDialog from './DiagnosticsDialog.vue';

let active: { root: ReturnType<typeof createApp>; element: HTMLElement } | undefined;

/** Mount one host-independent diagnostics dialog; callers do not own its lifetime. */
export function openDiagnostics(options: { operationId?: string; runId?: string; since?: string; until?: string; title?: string } = {}) {
  if (active) return;
  const element = document.createElement('div');
  element.className = 'astrophoto-ui';
  document.body.append(element);
  const i18n = createFrontendI18n();
  const stopLocale = watchLocale(app, element, value => { i18n.global.locale.value = value; });
  const root = createApp(DiagnosticsDialog, {
    open: true, operationId: options.operationId, runId: options.runId, since: options.since, until: options.until, title: options.title,
    'onUpdate:open': (value: boolean) => { if (!value) close(); },
  });
  const close = () => {
    stopLocale();
    root.unmount();
    element.remove();
    if (active?.element === element) active = undefined;
  };
  root.use(i18n);
  root.mount(element);
  active = { root, element };
}
