import { app } from './comfy';
import { notifyHost } from './notify';
import { reportComponentErrors, reportFrontendError } from '../api/failureReporting';
import { displayError } from '../api/client';
import { downloadSessionLog } from '../api/diagnostics';
import { createApp, defineComponent, h, ref, type VNodeChild } from 'vue';
import { buttonVariants } from '@comfyorg/design-system/button.variants';

type DetailAction = { label: string; run: () => void };
type DetailCopy = { label: string; copied: string; failed: string };

/** Copy one dialog's business facts and ids; the clipboard is an independent path. */
async function copyDetails(title: string, lines: string[], labels: DetailCopy) {
  const clipboard = navigator.clipboard;
  try {
    if (!clipboard) throw new Error('Clipboard unavailable');
    await clipboard.writeText([title, ...lines].join('\n'));
    notifyHost('success', labels.copied, { duration: 4000 });
  } catch {
    reportFrontendError('clipboard_error', 'diagnostics', {
      failureDetail: clipboard ? 'clipboard_rejected' : 'clipboard_unavailable',
    });
    notifyHost('error', labels.failed, { duration: Infinity });
  }
}

/** Mount reactive extension content inside a host-owned dialog. */
export function showReactiveDialog(title: string, render: () => VNodeChild, onClose: () => void) {
  const trigger = document.activeElement;
  const content = createApp({ render });
  reportComponentErrors(content, 'sidebar');
  const dialog = app.extensionManager.dialog.showExtensionDialog({
    // Match the host's stored key so its close callback can find this dialog.
    key: 'extension-astrophoto.rebuild.' + crypto.randomUUID(),
    title,
    component: defineComponent(() => () => h('div', {
      onVnodeMounted: vnode => { content.mount(vnode.el as Element); },
      onVnodeBeforeUnmount: () => {
        content.unmount();
        onClose();
        if (trigger instanceof HTMLElement && trigger.isConnected) trigger.focus();
      },
    })),
  });
  return () => dialog?.closeDialog();
}

export function showDetails(title: string, lines: string[], action?: DetailAction, alternate?: DetailAction,
                            additional?: DetailAction, copy?: DetailCopy) {
  const actions = [action, alternate, additional].filter((entry): entry is DetailAction => entry !== undefined);
  if (copy) actions.push({ label: copy.label, run: () => { void copyDetails(title, lines, copy); } });
  const downloading = ref(false);
  const logError = ref('');
  const configuredLocale = app.extensionManager.setting.get('Comfy.Locale');
  const chinese = (typeof configuredLocale === 'string' ? configuredLocale : navigator.language).startsWith('zh');
  const downloadLabel = chinese ? '下载日志' : 'Download log';
  const downloadFailed = chinese ? '下载本次运行日志失败' : 'Could not download the current session log';
  async function downloadLog() {
    if (downloading.value) return;
    downloading.value = true;
    logError.value = '';
    try {
      await downloadSessionLog();
    } catch (error) {
      const failure = displayError(error);
      logError.value = `${downloadFailed} (${failure.reasonCode ?? failure.code})`;
    } finally {
      downloading.value = false;
    }
  }
  return showReactiveDialog(title, () => h('div', [
      h('ul', { style: { overflowWrap: 'anywhere' } }, lines.map((line, index) => h('li', { key: index }, line))),
      logError.value && h('p', { role: 'alert' }, logError.value),
      // ComfyUI renders this component with its own Vue runtime. Use HTML
      // controls here so the actions do not depend on extension Vue slots.
      h('div', { class: 'mt-4 flex flex-wrap gap-2' }, [
        h('button', { type: 'button', class: buttonVariants({ variant: 'secondary', size: 'md' }),
          disabled: downloading.value, onClick: downloadLog }, downloadLabel),
        ...actions.map(entry => h('button', {
          type: 'button', class: buttonVariants({ variant: 'secondary', size: 'md' }),
          onClick: entry.run, key: entry.label,
        }, entry.label)),
      ]),
    ]), () => {});
}

/** Host confirmation dialog; focus returns to the trigger after the dialog closes. */
export async function confirmAction(title: string, message: string, hint?: string | string[], type: 'default' | 'delete' = 'default') {
  const trigger = document.activeElement;
  try {
    return await app.extensionManager.dialog.confirm({ key: 'astrophoto.confirm.' + crypto.randomUUID(),
      title, message, type, ...(hint ? { itemList: Array.isArray(hint) ? hint : [hint] } : {}) });
  } finally {
    if (trigger instanceof HTMLElement && trigger.isConnected) trigger.focus();
  }
}
