import { createApp } from 'vue';
import { reportComponentErrors } from '../../api/failureReporting';
import { app } from '../../host/comfy';
import { createFrontendI18n } from '../../i18n';
import { watchLocale } from '../../host/locale';
import DiagnosticsDialog from './DiagnosticsDialog.vue';
import type { DiagnosticSelector } from '../../api/diagnostics';

let active: { root: ReturnType<typeof createApp>; element: HTMLElement } | undefined;

/** Mount one host-independent diagnostics dialog; callers do not own its lifetime. */
export function openDiagnostics(options: {
  selector?: DiagnosticSelector;
  since?: string;
  until?: string;
  title?: string;
} = {}) {
  if (active) return;
  const element = document.createElement('div');
  element.className = 'astrophoto-ui';
  document.body.append(element);
  const i18n = createFrontendI18n();
  const stopLocale = watchLocale(app, element, value => { i18n.global.locale.value = value; });
  const root = createApp(DiagnosticsDialog, {
    open: true, selector: options.selector ?? null, since: options.since, until: options.until, title: options.title,
    'onUpdate:open': (value: boolean) => { if (!value) close(); },
  });
  const close = () => {
    stopLocale();
    root.unmount();
    element.remove();
    if (active?.element === element) active = undefined;
  };
  reportComponentErrors(root, 'diagnostics');
  root.use(i18n);
  root.mount(element);
  active = { root, element };
}
