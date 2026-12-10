import type { ToastId, ToastOptions } from '@comfyorg/comfyui-frontend-types';
import { app } from './comfy';

export type NotifyKind = 'success' | 'info' | 'warning' | 'error';
type NoticeOptions = ToastOptions & { detailsAction?: ToastOptions['action'] };

/** Host notification. Callers own business deduplication; the host owns delivery. */
export function notifyHost(kind: NotifyKind, title: string, { detailsAction, ...options }: NoticeOptions = {}): ToastId {
  const action = options.action;
  const configuredLocale = app.extensionManager.setting.get('Comfy.Locale');
  const chinese = (typeof configuredLocale === 'string' ? configuredLocale : navigator.language).startsWith('zh');
  const fallbackDetails = !detailsAction && kind === 'error' ? {
    label: chinese ? '查看详情' : 'View details',
    onClick: () => {
      void import('./dialog').then(({ showDetails }) => showDetails(
        title, typeof options.description === 'string' ? [options.description] : [],
        action ? { label: action.label, run: action.onClick } : undefined,
      ));
    },
  } : undefined;
  return app.extensionManager.toast[kind](title, {
    duration: kind === 'success' ? 4000 : kind === 'warning' ? 8000 : kind === 'error' ? Infinity : 4000,
    closable: true,
    ...options,
    ...((detailsAction ?? fallbackDetails) ? { action: detailsAction ?? fallbackDetails } : {}),
  });
}

export function dismissNotification(id: ToastId | undefined) {
  if (id !== undefined) app.extensionManager.toast.dismiss(id);
}
