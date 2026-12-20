import { createApp, defineComponent, h } from 'vue';
import { reportComponentErrors } from '../../../api/failureReporting';
import type { FrontendBundle } from '../../../bundles/types';
import { app } from '../../../host/comfy';
import { createFrontendI18n, normalizeLocale } from '../../../i18n';
import { watchLocale } from '../../../host/locale';
import { downloadSessionLog } from '../../../api/diagnostics';
import { reportPresentedNotification } from '../../../api/notificationReporting';
import { NodeErrorDialog } from './NodeErrorDialog';
import type { NodeErrorRecord } from './state';

/** Open a host-owned dialog and mount AstroPhoto's localized content inside it. */
export function openNodeErrorDialog(error: NodeErrorRecord, bundles: readonly FrontendBundle[] = []) {
  const trigger = document.activeElement;
  if (!error.extractFailure && !error.failure) {
    reportPresentedNotification('error', {
      area: 'nodes',
      key: `node-error:${error.nodeType}:${error.promptId ?? ''}:${error.executionNodeId ?? ''}:${error.code}`,
      promptId: error.promptId, nodeId: error.executionNodeId, errorCode: error.code || undefined,
    });
  }
  let closeDialog = () => {};
  const i18n = createFrontendI18n(bundles);
  i18n.global.locale.value = normalizeLocale(app.extensionManager.setting.get('Comfy.Locale') || navigator.language);
  let stopLocale: (() => void) | undefined;
  let refreshTitle = () => {};
  const content = createApp(NodeErrorDialog, {
    error,
    onClose: () => closeDialog(),
    onExport: downloadSessionLog,
  });
  reportComponentErrors(content, 'nodes');
  content.use(i18n);
  const dialog = app.extensionManager.dialog.showExtensionDialog({
    key: 'extension-astrophoto.node-error.' + crypto.randomUUID(),
    title: i18n.global.t('nodeErrors.title'),
    component: defineComponent(() => () => h('div', {
      onVnodeMounted: vnode => {
        const element = vnode.el as Element;
        stopLocale = watchLocale(app, element as HTMLElement, value => {
          i18n.global.locale.value = value;
          refreshTitle();
        });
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
  refreshTitle = () => {
    if (dialog?.dialog) dialog.dialog.title = i18n.global.t('nodeErrors.title');
  };
  closeDialog = () => dialog?.closeDialog();
  return closeDialog;
}
