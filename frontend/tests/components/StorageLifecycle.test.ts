import { mount } from '@vue/test-utils';
import { defineComponent, h } from 'vue';
import { expect, test, vi } from 'vitest';
import { useStorageLifecycle } from '../../src/features/storage/useStorageLifecycle';
import { createFrontendI18n } from '../../src/i18n';
import { app } from '../host';
import { storageStatus } from '../host/fixtures';

const lifecyclePath = '/astrophoto/v1/storage/lifecycle';
function mountLifecycle() {
  const Host = defineComponent(() => {
    const lifecycle = useStorageLifecycle();
    return () => h('div', lifecycle.phase.value);
  });
  return mount(Host, { global: { plugins: [createFrontendI18n()] } });
}
function lifecycle(phase: string, error: Record<string, unknown> | null = null, notices: unknown[] = []) {
  return { ...storageStatus('ready'), lifecycle_status: phase, status: phase, step: phase === 'opening' ? 'preparing_storage' : null,
    next_retry_at: null, notices, error, notice_error: null };
}
const calls = () => app.api.fetchApi.mock.calls.filter(([path]) => path === lifecyclePath).length;

test('ready uses low-frequency checks and refreshes immediately after page restore', async () => {
  vi.useFakeTimers();
  app.api.fetchApi.mockImplementation(async () => Response.json(lifecycle('ready')));
  try {
    mountLifecycle();
    await vi.advanceTimersByTimeAsync(0);
    expect(calls()).toBe(1);
    await vi.advanceTimersByTimeAsync(9999);
    expect(calls()).toBe(1);
    await vi.advanceTimersByTimeAsync(1);
    expect(calls()).toBe(2);

    window.dispatchEvent(new PageTransitionEvent('pagehide'));
    await vi.advanceTimersByTimeAsync(30000);
    expect(calls()).toBe(2);
    window.dispatchEvent(new PageTransitionEvent('pageshow'));
    await vi.advanceTimersByTimeAsync(0);
    expect(calls()).toBe(3);
  } finally {
    vi.useRealTimers();
  }
});

test('a waiting-retry failure notifies once across automatic checks and clears when ready', async () => {
  vi.useFakeTimers();
  let state = lifecycle('waiting_retry', { code: 'STORAGE_BUSY', message: 'Another instance is open.', details: { path: 'C:/denied' }, diagnostic_id: 'one' });
  app.api.fetchApi.mockImplementation(async () => Response.json(state));
  const error = app.extensionManager.toast.error as ReturnType<typeof vi.fn>;
  error.mockReturnValue(41);
  try {
    mountLifecycle();
    await vi.advanceTimersByTimeAsync(0);
    expect(error).toHaveBeenCalledTimes(1);
    expect(error).toHaveBeenCalledWith('The AstroPhoto data directory could not be opened.', expect.objectContaining({
      duration: Infinity, closable: true, action: expect.objectContaining({ label: 'View recovery options', onClick: expect.any(Function) }),
    }));
    await vi.advanceTimersByTimeAsync(10000);
    expect(error).toHaveBeenCalledTimes(1);
    state = lifecycle('ready');
    await vi.advanceTimersByTimeAsync(5000);
    expect(app.extensionManager.toast.dismiss).toHaveBeenCalled();
  } finally {
    vi.useRealTimers();
  }
});

test('waiting_user uses low-frequency checks', async () => {
  vi.useFakeTimers();
  app.api.fetchApi.mockImplementation(async () => Response.json(lifecycle('waiting_user',
    { code: 'DATABASE_INVALID', message: 'Restore the database.', details: { path: 'C:/fixture' }, diagnostic_id: 'two' })));
  try {
    mountLifecycle();
    await vi.advanceTimersByTimeAsync(0);
    expect(calls()).toBe(2);
    await vi.advanceTimersByTimeAsync(9999);
    expect(calls()).toBe(2);
    await vi.advanceTimersByTimeAsync(1);
    expect(calls()).toBe(3);
  } finally {
    vi.useRealTimers();
  }
});

test('reopening the panel does not repeat the same open failure', async () => {
  vi.useFakeTimers();
  app.api.fetchApi.mockImplementation(async () => Response.json(lifecycle('waiting_retry',
    { code: 'STORAGE_BUSY', message: 'Instance still busy after reopening.', details: null, diagnostic_id: 'three' })));
  const error = app.extensionManager.toast.error as ReturnType<typeof vi.fn>;
  error.mockReturnValue(42);
  try {
    const first = mountLifecycle();
    await vi.advanceTimersByTimeAsync(0);
    expect(error).toHaveBeenCalledWith('The AstroPhoto data directory could not be opened.', expect.objectContaining({
      action: expect.objectContaining({ label: 'View recovery options', onClick: expect.any(Function) }),
    }));
    expect(error).toHaveBeenCalledTimes(1);
    first.unmount();
    const second = mountLifecycle();
    await vi.advanceTimersByTimeAsync(0);
    expect(error).toHaveBeenCalledTimes(1);
    second.unmount();
  } finally {
    vi.useRealTimers();
  }
});

test('failure recovery opens diagnostics and requires confirmation before rebuilding', async () => {
  const state = lifecycle('waiting_user', { code: 'DATABASE_INVALID', message: 'Restore the database.', details: null });
  let submitted = false;
  app.api.fetchApi.mockImplementation(async (path: string) => {
    if (path.endsWith('/native-picker')) return Response.json({ status: 'selected', path: 'D:/User backups' });
    if (path.endsWith('/reset')) {
      submitted = true;
      return Response.json({});
    }
    return Response.json(submitted ? {
      ...lifecycle('resetting'),
      reset: { step: 'backing_up', backup_path: 'D:/User backups/backup', moved: [], copied_bytes: 25, total_bytes: 100 },
    } : state);
  });
  const dialog = app.extensionManager.dialog.showExtensionDialog as ReturnType<typeof vi.fn>;
  const close = vi.fn();
  dialog.mockReturnValue({ closeDialog: close });
  const wrapper = mountLifecycle();
  await expect.poll(() => app.extensionManager.toast.error.mock.calls.length).toBeGreaterThan(0);
  const options = app.extensionManager.toast.error.mock.calls.at(-1)![1];
  options.action.onClick();
  const recovery = mount(dialog.mock.calls.at(-1)![0].component);
  expect(recovery.text()).toContain('Restore the database.');
  expect(recovery.text()).not.toContain('Select original database…');
  // The host mounts the dialog with a separate Vue runtime, so the action
  // must be an HTML vnode and must not need an extension Vue slot.
  const render = dialog.mock.calls.at(-1)![0].component.setup();
  const button = render().children[1].children[0];
  expect(button.type).toBe('button');
  expect(button.children).toBe('Rebuild AstroPhoto data…');
  await recovery.get('button').trigger('click');
  await expect.poll(() => dialog.mock.calls.length).toBe(2);
  expect(close).toHaveBeenCalled();
  const rebuild = mount(dialog.mock.calls.at(-1)![0].component);
  expect(rebuild.text()).toContain('D:/User backups/AstroPhoto-backup-');
  expect(rebuild.text()).not.toContain('Delete');
  const start = rebuild.findAll('button').find(button => button.text() === 'Start rebuild')!;
  expect(app.api.fetchApi.mock.calls.some(([path]) => path.endsWith('/reset'))).toBe(false);
  await start.trigger('click');
  await expect.poll(() => app.api.fetchApi.mock.calls.some(([path]) => path.endsWith('/reset'))).toBe(true);
  await expect.poll(() => rebuild.get('progress').attributes('value')).toBe('25');
  expect(rebuild.get('progress').attributes('max')).toBe('100');
  rebuild.unmount();
  recovery.unmount();
  wrapper.unmount();
});


test('waiting_user can select an original database when recovery is available', async () => {
  const state = lifecycle('waiting_user', { code: 'DATABASE_INVALID', message: 'Restore the database.',
    details: { path: 'C:/fixture', database_recovery_available: true } });
  app.api.fetchApi.mockImplementation(async (path: string) => {
    if (path.endsWith('/native-picker')) return Response.json({ status: 'selected', path: 'D:/old/assets.db' });
    if (path.endsWith('/recovery/database')) return Response.json({ status: 'opening' }, { status: 202 });
    return Response.json(state);
  });
  const dialog = app.extensionManager.dialog.showExtensionDialog as ReturnType<typeof vi.fn>;
  const close = vi.fn();
  dialog.mockReturnValue({ closeDialog: close });
  const wrapper = mountLifecycle();
  await expect.poll(() => app.extensionManager.toast.error.mock.calls.length).toBeGreaterThan(0);
  const options = app.extensionManager.toast.error.mock.calls.at(-1)![1];
  options.action.onClick();
  const recovery = mount(dialog.mock.calls.at(-1)![0].component);
  const select = recovery.findAll('button').find(button => button.text() === 'Select original database…')!;
  expect(select).toBeTruthy();
  await select.trigger('click');
  await expect.poll(() => app.api.fetchApi.mock.calls.some(([path]) => path.endsWith('/recovery/database'))).toBe(true);
  const [, request] = app.api.fetchApi.mock.calls.find(([path]) => path.endsWith('/recovery/database'))!;
  expect(JSON.parse(String(request.body))).toEqual({ source_path: 'D:/old/assets.db' });
  expect(close).toHaveBeenCalled();
  recovery.unmount();
  wrapper.unmount();
});

test('failed database recovery reports the host reason', async () => {
  const state = lifecycle('waiting_user', { code: 'DATABASE_INVALID', message: 'Restore the database.',
    details: { path: 'C:/fixture-failure', database_recovery_available: true } });
  app.api.fetchApi.mockImplementation(async (path: string) => {
    if (path.endsWith('/native-picker')) return Response.json({ status: 'selected', path: 'D:/old/assets.db' });
    if (path.endsWith('/recovery/database')) return Response.json({ error: { code: 'TARGET_NOT_EMPTY' } }, { status: 409 });
    return Response.json(state);
  });
  const dialog = app.extensionManager.dialog.showExtensionDialog as ReturnType<typeof vi.fn>;
  dialog.mockReturnValue({ closeDialog: vi.fn() });
  const error = app.extensionManager.toast.error as ReturnType<typeof vi.fn>;
  const wrapper = mountLifecycle();
  await expect.poll(() => error.mock.calls.length).toBe(1);
  error.mock.calls.at(-1)![1].action.onClick();
  const recovery = mount(dialog.mock.calls.at(-1)![0].component);
  await recovery.findAll('button').find(button => button.text() === 'Select original database…')!.trigger('click');
  await expect.poll(() => error.mock.calls.length).toBe(2);
  expect(error.mock.calls.at(-1)![0]).toBe('Could not restore from the selected database.');
  expect(error.mock.calls.at(-1)![1].description).toBe('The destination is already occupied.');
  recovery.unmount();
  wrapper.unmount();
});

test('a completed rebuild notification expires and is not repeated across panels', async () => {
  vi.useFakeTimers();
  let state = { ...lifecycle('ready'), reset: { step: 'completed', backup_path: 'D:/backups/unique-rebuild',
    moved: [], workspace_path: 'D:/media', workspace_created: false } };
  app.api.fetchApi.mockImplementation(async () => Response.json(state));
  const success = app.extensionManager.toast.success as ReturnType<typeof vi.fn>;
  success.mockReturnValue(88);
  try {
    const first = mountLifecycle();
    await vi.advanceTimersByTimeAsync(0);
    await expect.poll(() => success.mock.calls.length).toBe(1);
    expect(success.mock.calls.at(-1)![1]).toEqual(expect.objectContaining({ duration: 8000 }));
    await vi.advanceTimersByTimeAsync(10000);
    expect(success).toHaveBeenCalledTimes(1);
    first.unmount();
    const second = mountLifecycle();
    await vi.advanceTimersByTimeAsync(0);
    await expect.poll(() => success.mock.calls.length).toBe(1);
    second.unmount();
  } finally {
    vi.useRealTimers();
  }
});

test('acknowledging create or restore notices stops the resident notification', async () => {
  vi.useFakeTimers();
  let notices: { id: string; type: string }[] = [{ id: 'notice-resident-1', type: 'created' }];
  app.api.fetchApi.mockImplementation(async (path: string) => {
    if (path.endsWith('/storage/notices/acknowledge')) {
      notices = [];
      return Response.json({ acknowledged: ['notice-resident-1'] });
    }
    return Response.json(lifecycle('ready', null, notices));
  });
  const info = app.extensionManager.toast.info as ReturnType<typeof vi.fn>;
  info.mockReturnValue(77);
  try {
    mountLifecycle();
    await vi.advanceTimersByTimeAsync(0);
    await expect.poll(() => info.mock.calls.length).toBe(1);
    const [, notice] = info.mock.calls.at(-1)!;
    await notice.action.onClick();
    await vi.advanceTimersByTimeAsync(0);
    expect(app.extensionManager.toast.dismiss).toHaveBeenCalledWith(77);
  } finally {
    vi.useRealTimers();
  }
});
