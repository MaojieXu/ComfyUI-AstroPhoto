import type { ToastId, ToastOptions } from '@comfyorg/comfyui-frontend-types';
import { app } from './comfy';
import { reportPresentedNotification, type NotificationEvidence } from '../api/notificationReporting';

export type NotifyKind = 'success' | 'info' | 'warning' | 'error';

/** Host notification. Callers own business deduplication; the host owns delivery. */
export function notifyHost(kind: NotifyKind, title: string, options: ToastOptions = {},
                            evidence?: NotificationEvidence): ToastId {
  const toast = app.extensionManager.toast[kind](title, {
    duration: kind === 'success' ? 4000 : kind === 'warning' ? 8000 : kind === 'error' ? Infinity : 4000,
    closable: true,
    ...options,
  });
  if (evidence) reportPresentedNotification(kind, evidence);
  return toast;
}

export function dismissNotification(id: ToastId | undefined) {
  if (id !== undefined) app.extensionManager.toast.dismiss(id);
}
