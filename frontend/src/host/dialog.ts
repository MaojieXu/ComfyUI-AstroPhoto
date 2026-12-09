import { app } from './comfy';
import { reportComponentErrors } from '../api/failureReporting';
import { createApp, defineComponent, h, type VNodeChild } from 'vue';
import { buttonVariants } from '@comfyorg/design-system/button.variants';

type DetailAction = { label: string; run: () => void };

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
                            additional?: DetailAction) {
  const actions = [action, alternate, additional].filter((entry): entry is DetailAction => entry !== undefined);
  const dialog = app.extensionManager.dialog.showExtensionDialog({
    key: 'extension-astrophoto.diagnostics.' + crypto.randomUUID(),
    title,
    component: defineComponent(() => () => h('div', [
      h('ul', { style: { overflowWrap: 'anywhere' } }, lines.map((line, index) => h('li', { key: index }, line))),
      // ComfyUI renders this component with its own Vue runtime. Use HTML
      // controls here so the actions do not depend on extension Vue slots.
      actions.length > 0 && h('div', { class: 'mt-4 flex flex-wrap gap-2' }, actions.map(entry =>
        h('button', { type: 'button', class: buttonVariants({ variant: 'secondary', size: 'md' }),
          onClick: entry.run, key: entry.label }, entry.label))),
    ])),
  });
  return dialog?.closeDialog;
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
