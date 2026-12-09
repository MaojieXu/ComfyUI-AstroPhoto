import { mount } from '@vue/test-utils';
import { defineComponent, h, nextTick } from 'vue';
import { expect, test, vi } from 'vitest';
import { useStorageLifecycle, type StorageLifecycleController } from '../../src/features/storage/useStorageLifecycle';
import StorageLifecyclePanel from '../../src/features/storage/StorageLifecyclePanel.vue';
import { createFrontendI18n } from '../../src/i18n';
import enSidebar from '../../src/i18n/locales/en/sidebar.json';
import zhSidebar from '../../src/i18n/locales/zh/sidebar.json';
import { app } from '../host';
import { storageStatus } from '../host/fixtures';

const lifecyclePath = '/astrophoto/v1/storage/lifecycle';
// advanceTimersByTimeAsync(0) does not settle the open request chain under fake timers.
async function flushRequest() {
  for (let i = 0; i < 6; i++) await vi.advanceTimersByTimeAsync(1);
}
function mountLifecycle(onReady?: (controller: StorageLifecycleController) => void) {
  const Host = defineComponent(() => {
    const lifecycle = useStorageLifecycle();
    onReady?.(lifecycle);
    return () => h('div', lifecycle.phase.value);
  });
  return mount(Host, { global: { plugins: [createFrontendI18n()] } });
}
function setDocumentVisibility(state: 'visible' | 'hidden') {
  Object.defineProperty(document, 'visibilityState', { configurable: true, value: state });
  document.dispatchEvent(new Event('visibilitychange'));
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
    await flushRequest();
    expect(error).toHaveBeenCalledTimes(1);
    expect(error).toHaveBeenCalledWith('The AstroPhoto data directory could not be opened.', expect.objectContaining({
      duration: Infinity, closable: true, action: expect.objectContaining({ label: 'View recovery options', onClick: expect.any(Function) }),
    }));
    await vi.advanceTimersByTimeAsync(5000);
    await flushRequest();
    expect(error).toHaveBeenCalledTimes(1);
    state = lifecycle('waiting_retry', { code: 'STORAGE_BUSY', message: 'Retry attempt 2 failed.', details: { path: 'C:/denied' }, diagnostic_id: 'two' });
    await vi.advanceTimersByTimeAsync(5000);
    await flushRequest();
    expect(error).toHaveBeenCalledTimes(1);
    state = lifecycle('ready');
    await vi.advanceTimersByTimeAsync(5000);
    await flushRequest();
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

test('waiting_user stops checking while hidden and checks at once when visible', async () => {
  vi.useFakeTimers();
  app.api.fetchApi.mockImplementation(async () => Response.json(lifecycle('waiting_user')));
  const wrapper = mountLifecycle();
  try {
    await flushRequest();
    expect(calls()).toBe(2);
    await vi.advanceTimersByTimeAsync(10000);
    expect(calls()).toBe(3);
    setDocumentVisibility('hidden');
    await vi.advanceTimersByTimeAsync(40000);
    expect(calls()).toBe(3);
    setDocumentVisibility('visible');
    await flushRequest();
    expect(calls()).toBe(4);
    // flushRequest advances up to 6ms past the immediate check, so keep that slack
    // before expecting the next periodic check.
    await vi.advanceTimersByTimeAsync(9980);
    expect(calls()).toBe(4);
    await vi.advanceTimersByTimeAsync(30);
    expect(calls()).toBe(5);
  } finally {
    Reflect.deleteProperty(document, 'visibilityState');
    wrapper.unmount();
    vi.useRealTimers();
  }
});

test('an explicit refresh mid-cycle checks at once and restarts the waiting period', async () => {
  vi.useFakeTimers();
  app.api.fetchApi.mockImplementation(async () => Response.json(lifecycle('waiting_user')));
  let controller!: StorageLifecycleController;
  const wrapper = mountLifecycle(value => { controller = value; });
  try {
    await flushRequest();
    expect(calls()).toBe(2);
    await vi.advanceTimersByTimeAsync(4000);
    expect(calls()).toBe(2);
    void controller.refresh();
    await flushRequest();
    expect(calls()).toBe(3);
    // flushRequest moves up to 6ms past each check, so the canceled cycle would have
    // fired by 10006ms while the refreshed cycle cannot fire before 14000ms.
    await vi.advanceTimersByTimeAsync(9000);
    expect(calls()).toBe(3);
    await vi.advanceTimersByTimeAsync(1010);
    expect(calls()).toBe(4);
  } finally {
    wrapper.unmount();
    vi.useRealTimers();
  }
});

test('waiting_user keeps one failure notification and withdraws it after recovery', async () => {
  vi.useFakeTimers();
  const failure = (diagnostic_id: string, message: string) => ({ code: 'DATABASE_INVALID', message,
    details: { path: 'C:/waiting-user-recovery' }, diagnostic_id });
  let state = lifecycle('waiting_user', failure('one', 'Restore the database.'));
  app.api.fetchApi.mockImplementation(async () => Response.json(state));
  const error = app.extensionManager.toast.error as ReturnType<typeof vi.fn>;
  const dismiss = app.extensionManager.toast.dismiss as ReturnType<typeof vi.fn>;
  error.mockReturnValue(61);
  const wrapper = mountLifecycle();
  try {
    await flushRequest();
    expect(error).toHaveBeenCalledTimes(1);
    state = lifecycle('waiting_user', failure('two', 'Retry attempt 2 failed.'));
    await vi.advanceTimersByTimeAsync(10000);
    await flushRequest();
    expect(calls()).toBe(3);
    expect(error).toHaveBeenCalledTimes(1);
    state = lifecycle('ready');
    await vi.advanceTimersByTimeAsync(10000);
    await flushRequest();
    expect(calls()).toBe(4);
    expect(dismiss).toHaveBeenCalledWith(61);
    expect(error).toHaveBeenCalledTimes(1);
  } finally {
    wrapper.unmount();
    vi.useRealTimers();
  }
});

test('a ready periodic check shows state and notice changes made by another page', async () => {
  vi.useFakeTimers();
  let state = lifecycle('ready');
  app.api.fetchApi.mockImplementation(async () => Response.json(state));
  const info = app.extensionManager.toast.info as ReturnType<typeof vi.fn>;
  info.mockReturnValue(71);
  const wrapper = mountLifecycle();
  try {
    await vi.advanceTimersByTimeAsync(0);
    expect(wrapper.text()).toBe('ready');
    expect(info).not.toHaveBeenCalled();
    state = lifecycle('waiting_user',
      { code: 'DATABASE_INVALID', message: 'Restore the database.', details: { path: 'C:/fixture' }, diagnostic_id: 'remote' },
      [{ id: 'notice-from-other-page', type: 'recovered' }]);
    await vi.advanceTimersByTimeAsync(10000);
    await flushRequest();
    expect(wrapper.text()).toBe('waiting_user');
    expect(info).toHaveBeenCalledTimes(1);
    expect(info.mock.calls[0][0]).toBe('Data directory notices');
  } finally {
    wrapper.unmount();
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
  let completed = false;
  app.api.fetchApi.mockImplementation(async (path: string) => {
    if (path.endsWith('/native-picker')) return Response.json({ status: 'unavailable', path: null });
    if (path.endsWith('/reset')) {
      submitted = true;
      return Response.json({});
    }
    if (completed) return Response.json({ ...lifecycle('ready'),
      reset: { step: 'completed', backup_path: 'D:/User backups/backup', moved: [] },
    });
    return Response.json(submitted ? {
      ...lifecycle('resetting'),
      reset: { step: 'backing_up', backup_path: 'D:/User backups/backup', moved: [], copied_bytes: 25, total_bytes: 100 },
    } : state);
  });
  const dialog = app.extensionManager.dialog.showExtensionDialog as ReturnType<typeof vi.fn>;
  const close = vi.fn();
  dialog.mockImplementation(({ key }: { key: string }) => {
    // ComfyUI stores a prefixed key but closes using the key supplied by the extension.
    const stored = key.startsWith('extension-') ? key : `extension-${key}`;
    return { closeDialog: () => { if (key === stored) close(key); } };
  });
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
  expect(button.children).toBe('Clean up and rebuild…');
  await recovery.get('button').trigger('click');
  await expect.poll(() => dialog.mock.calls.length).toBe(2);
  expect(close).toHaveBeenCalled();
  const rebuild = mount(dialog.mock.calls.at(-1)![0].component);
  expect(rebuild.text()).not.toContain('Delete');
  const start = rebuild.findAll('button').find(button => button.text() === 'Back up and rebuild')!;
  expect(start.attributes('disabled')).toBeUndefined();
  expect(app.api.fetchApi.mock.calls.some(([path]) => path.endsWith('/native-picker'))).toBe(false);
  await rebuild.findAll('button').find(item => item.text() === 'Change backup location…')!.trigger('click');
  await rebuild.findAll('button').find(item => item.text() === 'Choose folder')!.trigger('click');
  await expect.poll(() => rebuild.text()).toContain('Enter a folder path on the host computer.');
  await rebuild.get('input').setValue('D:/User backups');
  expect(rebuild.text()).toContain('D:/User backups/AstroPhoto-backup-');
  expect(app.api.fetchApi.mock.calls.some(([path]) => path.endsWith('/reset'))).toBe(false);
  await start.trigger('click');
  await expect.poll(() => app.api.fetchApi.mock.calls.some(([path]) => path.endsWith('/reset'))).toBe(true);
  await expect.poll(() => rebuild.get('progress').attributes('value')).toBe('25');
  expect(rebuild.get('progress').attributes('max')).toBe('100');
  completed = true;
  await expect.poll(() => rebuild.text(), { timeout: 4000 }).toContain('AstroPhoto data rebuilt.');
  await rebuild.findAll('button').find(item => item.text() === 'Close')!.trigger('click');
  expect(close).toHaveBeenLastCalledWith(dialog.mock.calls.at(-1)![0].key);
  rebuild.unmount();
  recovery.unmount();
  wrapper.unmount();
});

test('a configuration error opens one confirmation with the default backup location', async () => {
  const state = lifecycle('waiting_user', { code: 'RECOVERY_REQUIRED', message: 'Invalid settings.', details: { config_invalid: true } });
  app.api.fetchApi.mockImplementation(async (path: string) => Response.json(path.endsWith('/reset') ? {} : state));
  const dialog = app.extensionManager.dialog.showExtensionDialog as ReturnType<typeof vi.fn>;
  dialog.mockReturnValue({ closeDialog: vi.fn() });
  const wrapper = mountLifecycle();
  await expect.poll(() => app.extensionManager.toast.error.mock.calls.length).toBeGreaterThan(0);
  const notice = app.extensionManager.toast.error.mock.calls.at(-1)![1];
  expect(notice.action.label).toBe('Clean up and rebuild…');
  notice.action.onClick();
  expect(dialog.mock.calls).toHaveLength(1);
  const rebuild = mount(dialog.mock.calls.at(-1)![0].component);
  const preview = rebuild.text().match(/C:\/AstroPhoto Backups\/AstroPhoto-backup-([a-f0-9-]+)/);
  expect(preview).not.toBeNull();
  expect(rebuild.get('summary').text()).toBe('Diagnostics');
  expect(rebuild.find('input').exists()).toBe(false);
  expect(app.api.fetchApi.mock.calls.some(([path]) => path.endsWith('/reset'))).toBe(false);
  await rebuild.findAll('button').find(button => button.text() === 'Back up and rebuild')!.trigger('click');
  await expect.poll(() => app.api.fetchApi.mock.calls.some(([path]) => path.endsWith('/reset'))).toBe(true);
  const [, request] = app.api.fetchApi.mock.calls.find(([path]) => path.endsWith('/reset'))!;
  expect(JSON.parse(String(request.body))).toEqual({ backup_id: preview?.[1] });
  rebuild.unmount();
  wrapper.unmount();
});

test('open failure details list the latest unrecognized names on separate lines', async () => {
  vi.useFakeTimers();
  let state = lifecycle('waiting_user', { code: 'TARGET_NOT_EMPTY', message: 'Directory contains unrecognized items.',
    details: { path: 'C:/fixture', entries: ['first.fit', '旧目录'] }, event_id: '12345678-1234-1234-1234-123456789abc' });
  app.api.fetchApi.mockImplementation(async () => Response.json(state));
  const error = app.extensionManager.toast.error as ReturnType<typeof vi.fn>;
  const dialog = app.extensionManager.dialog.showExtensionDialog as ReturnType<typeof vi.fn>;
  let wrapper: ReturnType<typeof mountLifecycle> | undefined;
  try {
    wrapper = mountLifecycle();
    await flushRequest();
    expect(error).toHaveBeenCalledTimes(1);
    state = lifecycle('waiting_user', { code: 'TARGET_NOT_EMPTY', message: 'Directory contains unrecognized items.',
      details: { path: 'C:/fixture', entries: ['new.fit', '目录'] }, event_id: '12345678-1234-1234-1234-123456789abc' });
    await vi.advanceTimersByTimeAsync(10000);
    expect(error).toHaveBeenCalledTimes(1);
    error.mock.calls.at(-1)![1].action.onClick();
    const details = mount(dialog.mock.calls.at(-1)![0].component);
    const lines = details.findAll('li').map(line => line.text());
    const heading = lines.indexOf('Unrecognized files and folders');
    expect(heading).toBeGreaterThanOrEqual(0);
    expect(lines.slice(heading, heading + 3)).toEqual(['Unrecognized files and folders', 'new.fit', '目录']);
    expect(lines).toContain('Diagnostic ID: 12345678-1234-1234-1234-123456789abc');
    expect(lines).not.toContain('first.fit');
    details.unmount();
  } finally {
    wrapper?.unmount();
    vi.useRealTimers();
  }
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
    expect(success.mock.calls.at(-1)![1]).toEqual(expect.objectContaining({ duration: 4000 }));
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

test('a changed open failure reason updates the resident notification without stacking', async () => {
  let state = lifecycle('waiting_user', { code: 'DATABASE_INVALID', message: 'Settings could not be read.',
    details: { path: 'C:/fixture', config_invalid: true, database_recovery_available: false }, diagnostic_id: 'reason-one' });
  app.api.fetchApi.mockImplementation(async () => Response.json(state));
  const error = app.extensionManager.toast.error as ReturnType<typeof vi.fn>;
  const dismiss = app.extensionManager.toast.dismiss as ReturnType<typeof vi.fn>;
  error.mockReturnValueOnce(51).mockReturnValue(52);
  const wrapper = mountLifecycle();
  await expect.poll(() => error.mock.calls.length).toBe(1);
  expect(error.mock.calls.at(-1)![1].description).toBe('The data directory settings could not be read or validated.');
  state = lifecycle('waiting_user', { code: 'DATABASE_INVALID', message: 'Database could not be read.',
    details: { path: 'C:/fixture', config_invalid: false, database_recovery_available: false },
    diagnostic_id: 'reason-two' });
  let checked = calls();
  window.dispatchEvent(new PageTransitionEvent('pagehide'));
  window.dispatchEvent(new PageTransitionEvent('pageshow'));
  await expect.poll(() => error.mock.calls.length).toBe(2);
  await expect.poll(() => calls()).toBeGreaterThan(checked);
  expect(dismiss.mock.calls.filter(([id]) => id === 51)).toHaveLength(1);
  expect(error.mock.calls.at(-1)![1]).toEqual(expect.objectContaining({
    description: 'The asset database could not be opened.', duration: Infinity,
  }));
  state = lifecycle('waiting_user', { code: 'DATABASE_INVALID', message: 'Database still unreadable.',
    details: { path: 'C:/fixture', config_invalid: false, database_recovery_available: false },
    diagnostic_id: 'reason-three' });
  checked = calls();
  window.dispatchEvent(new PageTransitionEvent('pagehide'));
  window.dispatchEvent(new PageTransitionEvent('pageshow'));
  await expect.poll(() => calls()).toBeGreaterThan(checked);
  expect(error).toHaveBeenCalledTimes(2);
  wrapper.unmount();
});

function mountPanel() {
  const Host = defineComponent(() => {
    const lifecycle = useStorageLifecycle();
    return () => h(StorageLifecyclePanel, { controller: lifecycle });
  });
  return mount(Host, { global: { plugins: [createFrontendI18n()] } });
}

test('the settings entry shares the rebuild confirmation and reports a refused rebuild', async () => {
  app.api.fetchApi.mockImplementation(async (path: string) => {
    if (path.endsWith('/native-picker')) return Response.json({ status: 'selected', path: 'D:/User backups' });
    if (path.endsWith('/reset')) return Response.json({ error: { code: 'STORAGE_BUSY' } }, { status: 423 });
    return Response.json(lifecycle('ready'));
  });
  const dialog = app.extensionManager.dialog.showExtensionDialog as ReturnType<typeof vi.fn>;
  dialog.mockReturnValue({ closeDialog: vi.fn() });
  const error = app.extensionManager.toast.error as ReturnType<typeof vi.fn>;
  const wrapper = mountPanel();
  await expect.poll(() => wrapper.find('.ap-storage-actions button').exists()).toBe(true);
  await wrapper.get('.ap-storage-actions button').trigger('click');
  await expect.poll(() => dialog.mock.calls.length).toBe(1);
  const confirm = mount(dialog.mock.calls.at(-1)![0].component);
  expect(confirm.text()).toContain('AstroPhoto backs up and verifies the current settings and database');
  expect(confirm.text()).toContain('Keeps stored media and original import files.');
  await confirm.findAll('button').find(button => button.text() === 'Change backup location…')!.trigger('click');
  await confirm.get('input').setValue('D:/User backups');
  expect(confirm.text()).toContain('D:/User backups/AstroPhoto-backup-');
  await confirm.findAll('button').find(button => button.text() === 'Back up and rebuild')!.trigger('click');
  await expect.poll(() => app.api.fetchApi.mock.calls.filter(([path]) => path.endsWith('/reset')).length).toBe(1);
  const [, request] = app.api.fetchApi.mock.calls.find(([path]) => path.endsWith('/reset'))!;
  expect(JSON.parse(String(request.body))).toEqual({ backup_directory: 'D:/User backups', backup_id: expect.any(String) });
  await expect.poll(() => error.mock.calls.filter(([title]) => title === 'AstroPhoto data rebuild stopped.').length).toBe(1);
  const failure = error.mock.calls.find(([title]) => title === 'AstroPhoto data rebuild stopped.')![1];
  expect(failure.description).toBe('Another storage operation is active.');
  expect(failure.action.label).toBe('View recovery options');
  expect(confirm.text()).toContain('Another storage operation is active.');
  await confirm.findAll('button').find(button => button.text() === 'Change backup location…')!.trigger('click');
  expect(confirm.find('input').exists()).toBe(true);
  expect(app.api.fetchApi.mock.calls.filter(([path]) => path.endsWith('/reset'))).toHaveLength(1);
  confirm.unmount();
  wrapper.unmount();
});

test('a running rebuild disables the entry and keeps one resident progress notification', async () => {
  const backup = { step: 'backing_up', backup_path: 'D:/User backups/rebuild-3', moved: [],
    copied_bytes: 10, total_bytes: 40 };
  let state: Record<string, unknown> = lifecycle('ready');
  app.api.fetchApi.mockImplementation(async (path: string) => {
    if (path.endsWith('/native-picker')) return Response.json({ status: 'selected', path: 'D:/User backups' });
    if (path.endsWith('/reset')) {
      state = { ...lifecycle('resetting'), reset: backup };
      return Response.json(state);
    }
    return Response.json(state);
  });
  const dialog = app.extensionManager.dialog.showExtensionDialog as ReturnType<typeof vi.fn>;
  dialog.mockReturnValue({ closeDialog: vi.fn() });
  const info = app.extensionManager.toast.info as ReturnType<typeof vi.fn>;
  info.mockReturnValue(93);
  const wrapper = mountPanel();
  await expect.poll(() => wrapper.find('.ap-storage-actions button').exists()).toBe(true);
  await wrapper.get('.ap-storage-actions button').trigger('click');
  await expect.poll(() => dialog.mock.calls.length).toBe(1);
  const rebuild = mount(dialog.mock.calls.at(-1)![0].component);
  await rebuild.findAll('button').find(button => button.text() === 'Back up and rebuild')!.trigger('click');
  await expect.poll(() => rebuild.text()).toContain('Backing up settings and the database…');
  expect(rebuild.get('progress').attributes('value')).toBe('10');
  expect(rebuild.get('progress').attributes('max')).toBe('40');
  // The resident progress notification appears once the confirmation dialog is closed.
  rebuild.unmount();
  await expect.poll(() => info.mock.calls.filter(([title]) => title === 'Resetting AstroPhoto data…').length,
    { timeout: 4000 }).toBe(1);
  const progress = info.mock.calls.filter(([title]) => title === 'Resetting AstroPhoto data…');
  expect(progress[0][1]).toMatchObject({ duration: Infinity });
  await new Promise(resolve => setTimeout(resolve, 1100));
  const button = wrapper.get('.ap-storage-actions button');
  expect(button.attributes('disabled')).toBeDefined();
  await button.trigger('click');
  expect(dialog).toHaveBeenCalledTimes(1);
  expect(app.api.fetchApi.mock.calls.filter(([path]) => path.endsWith('/reset'))).toHaveLength(1);
  expect(info.mock.calls.filter(([title]) => title === 'Resetting AstroPhoto data…')).toHaveLength(1);
  wrapper.unmount();
});

test('the completed rebuild receipt opens diagnostics without a rebuild entry', async () => {
  app.api.fetchApi.mockImplementation(async () => Response.json({ ...lifecycle('ready'),
    reset: { step: 'completed', backup_path: 'D:/backups/unique-receipt', moved: [], workspace_path: 'D:/media' } }));
  const success = app.extensionManager.toast.success as ReturnType<typeof vi.fn>;
  const dialog = app.extensionManager.dialog.showExtensionDialog as ReturnType<typeof vi.fn>;
  success.mockReturnValue(94);
  dialog.mockReturnValue({ closeDialog: vi.fn() });
  const wrapper = mountLifecycle();
  await expect.poll(() => success.mock.calls.length).toBe(1);
  success.mock.calls.at(-1)![1].action.onClick();
  const details = mount(dialog.mock.calls.at(-1)![0].component);
  expect(details.findAll('li').map(line => line.text())).toContain('Backup location: D:/backups/unique-receipt');
  expect(details.findAll('button')).toHaveLength(0);
  details.unmount();
  wrapper.unmount();
});

test('a background rebuild failure shows the localized reason instead of the backend message', async () => {
  let state: Record<string, unknown> = lifecycle('ready');
  app.api.fetchApi.mockImplementation(async (path: string) => {
    if (path.endsWith('/native-picker')) return Response.json({ status: 'selected', path: 'D:/User backups' });
    if (path.endsWith('/reset')) {
      state = { ...lifecycle('resetting'),
        reset: { step: 'backing_up', backup_path: 'D:/backups/localized', moved: [], copied_bytes: 5, total_bytes: 10 } };
      return Response.json(state);
    }
    return Response.json(state);
  });
  const dialog = app.extensionManager.dialog.showExtensionDialog as ReturnType<typeof vi.fn>;
  dialog.mockReturnValue({ closeDialog: vi.fn() });
  const wrapper = mountPanel();
  try {
    await expect.poll(() => wrapper.find('.ap-storage-actions button').exists()).toBe(true);
    await wrapper.get('.ap-storage-actions button').trigger('click');
    await expect.poll(() => dialog.mock.calls.length).toBe(1);
    const rebuild = mount(dialog.mock.calls.at(-1)![0].component);
    await rebuild.findAll('button').find(button => button.text() === 'Back up and rebuild')!.trigger('click');
    await expect.poll(() => rebuild.text()).toContain('Backing up settings and the database…');
    state = { ...lifecycle('ready'), reset: { step: 'failed', backup_path: 'D:/backups/localized', moved: [],
      error: { code: 'RECOVERY_REQUIRED', message: 'The original backup location is unavailable' } } };
    await expect.poll(() => rebuild.find('[role="alert"]').exists(), { timeout: 4000 }).toBe(true);
    expect(rebuild.get('[role="alert"]').text()).toBe(enSidebar.errors.RECOVERY_REQUIRED);
    expect(rebuild.text()).not.toContain('The original backup location is unavailable');
    rebuild.unmount();
  } finally {
    wrapper.unmount();
  }
});

test('the resident open failure notification is rebuilt in the current language', async () => {
  vi.useFakeTimers();
  app.api.fetchApi.mockImplementation(async () => Response.json(lifecycle('waiting_user',
    { code: 'DATABASE_INVALID', message: 'Restore the database.', details: { path: 'C:/language' }, diagnostic_id: 'one' })));
  const error = app.extensionManager.toast.error as ReturnType<typeof vi.fn>;
  const dismiss = app.extensionManager.toast.dismiss as ReturnType<typeof vi.fn>;
  error.mockReturnValue(83);
  const i18n = createFrontendI18n();
  const Host = defineComponent(() => {
    const current = useStorageLifecycle();
    return () => h('div', current.phase.value);
  });
  const wrapper = mount(Host, { global: { plugins: [i18n] } });
  try {
    await flushRequest();
    expect(error).toHaveBeenCalledTimes(1);
    i18n.global.locale.value = 'zh';
    await nextTick();
    expect(dismiss).toHaveBeenCalledWith(83);
    expect(error).toHaveBeenCalledTimes(2);
    expect(error.mock.calls[1][0]).not.toBe(error.mock.calls[0][0]);
    expect(error.mock.calls[1][1].description).not.toBe(error.mock.calls[0][1].description);
  } finally {
    wrapper.unmount();
    vi.useRealTimers();
  }
});

test('a resident data directory notice is rebuilt in the current language', async () => {
  vi.useFakeTimers();
  const notices = [{ id: 'notice-locale', type: 'created' }];
  app.api.fetchApi.mockImplementation(async () => Response.json(lifecycle('ready', null, notices)));
  const info = app.extensionManager.toast.info as ReturnType<typeof vi.fn>;
  const dismiss = app.extensionManager.toast.dismiss as ReturnType<typeof vi.fn>;
  info.mockReturnValueOnce(78).mockReturnValue(79);
  const i18n = createFrontendI18n();
  const Host = defineComponent(() => {
    const current = useStorageLifecycle();
    return () => h('div', current.phase.value);
  });
  const wrapper = mount(Host, { global: { plugins: [i18n] } });
  try {
    await flushRequest();
    expect(info).toHaveBeenCalledTimes(1);
    expect(info.mock.calls[0][1].description).toBe(enSidebar.storageLifecycle.created);
    i18n.global.locale.value = 'zh';
    await nextTick();
    expect(dismiss).toHaveBeenCalledWith(78);
    expect(info).toHaveBeenCalledTimes(2);
    expect(info.mock.calls[1][1].description).toBe(zhSidebar.storageLifecycle.created);
  } finally {
    wrapper.unmount();
    vi.useRealTimers();
  }
});

test('a failed refresh keeps its resident notification after a language switch', async () => {
  vi.useFakeTimers();
  app.api.fetchApi.mockImplementation(async () => { throw new TypeError('offline'); });
  const error = app.extensionManager.toast.error as ReturnType<typeof vi.fn>;
  const dismiss = app.extensionManager.toast.dismiss as ReturnType<typeof vi.fn>;
  error.mockReturnValueOnce(84).mockReturnValue(85);
  const i18n = createFrontendI18n();
  const Host = defineComponent(() => {
    const current = useStorageLifecycle();
    return () => h('div', current.phase.value);
  });
  const wrapper = mount(Host, { global: { plugins: [i18n] } });
  try {
    await flushRequest();
    expect(error).toHaveBeenCalledTimes(1);
    expect(error.mock.calls[0][1].description).toBe(enSidebar.errors.network);
    i18n.global.locale.value = 'zh';
    await nextTick();
    expect(dismiss).toHaveBeenCalledWith(84);
    expect(error).toHaveBeenCalledTimes(2);
    expect(error.mock.calls[1][0]).toBe(zhSidebar.storageLifecycle.error);
    expect(error.mock.calls[1][1].description).toBe(zhSidebar.errors.network);
  } finally {
    wrapper.unmount();
    vi.useRealTimers();
  }
});
