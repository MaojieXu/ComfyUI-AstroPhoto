import { createApp, defineComponent, h } from 'vue';
import { reportComponentErrors } from '../../../api/failureReporting';
import type { FrontendBundle } from '../../../bundles/types';
import { app } from '../../../host/comfy';
import { createFrontendI18n, normalizeLocale } from '../../../i18n';
import { watchLocale } from '../../../host/locale';
import { openDiagnostics } from '../../diagnostics/open';
import { NodeErrorDialog } from './NodeErrorDialog';
import type { NodeErrorRecord } from './state';
import { diagnosticsWindow } from './state';

/** Open a host-owned dialog and mount AstroPhoto's localized content inside it. */
export function openNodeErrorDialog(error: NodeErrorRecord, bundles: readonly FrontendBundle[] = []) {
  const trigger = document.activeElement;
  let closeDialog = () => {};
  const i18n = createFrontendI18n(bundles);
  i18n.global.locale.value = normalizeLocale(app.extensionManager.setting.get('Comfy.Locale') || navigator.language);
  let stopLocale: (() => void) | undefined;
  const content = createApp(NodeErrorDialog, {
    error,
    onClose: () => closeDialog(),
    onExport: () => {
      closeDialog();
      const range = diagnosticsWindow(error.timestamp);
      openDiagnostics({
        selector: error.promptId
          ? { kind: 'prompt_id', id: error.promptId, node_id: error.executionNodeId || undefined }
          : undefined,
        since: range.since,
        until: range.until,
      });
    },
  });
  reportComponentErrors(content, 'nodes');
  content.use(i18n);
  const dialog = app.extensionManager.dialog.showExtensionDialog({
    key: 'extension-astrophoto.node-error.' + crypto.randomUUID(),
    title: i18n.global.t('nodeErrors.title'),
    component: defineComponent(() => () => h('div', {
      onVnodeMounted: vnode => {
        const element = vnode.el as Element;
        stopLocale = watchLocale(app, element as HTMLElement, value => { i18n.global.locale.value = value; });
        content.mount(element);
      },
      onVnodeBeforeUnmount: () => {
        stopLocale?.();
        stopLocale = undefined;
        content.unmount();
        if (trigger instanceof HTMLElement && trigger.isConnected) trigger.focus();
      },
    })),
  });
  closeDialog = () => dialog?.closeDialog();
  return closeDialog;
}
