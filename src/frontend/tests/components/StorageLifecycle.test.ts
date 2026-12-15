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
  Object.defineProperty(document, 'hidden', { configurable:true, value:state==='hidden' });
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
  app.api.fetchApi.mockImplementation(async path => path.endsWith('/previews/settings') ? Response.json({revision:1,canvas:{width:480,max_height:320},canvas_min:64,canvas_max:4096,default_factor:4}) : Response.json(lifecycle('ready')));
  try {
    mountLifecycle();
    await flushRequest();
    expect(calls()).toBe(1);
    await vi.advanceTimersByTimeAsync(9980);
    expect(calls()).toBe(1);
    await vi.advanceTimersByTimeAsync(25);
    expect(calls()).toBe(2);

    window.dispatchEvent(new PageTransitionEvent('pagehide'));
    await vi.advanceTimersByTimeAsync(30000);
    expect(calls()).toBe(2);
    window.dispatchEvent(new PageTransitionEvent('pageshow',{persisted:true}));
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
      duration: Infinity, closable: true, action: expect.objectContaining({ label: 'Diagnostics', onClick: expect.any(Function) }),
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
    expect(calls()).toBe(1);
    await vi.advanceTimersByTimeAsync(9999);
    expect(calls()).toBe(1);
    await vi.advanceTimersByTimeAsync(1);
    expect(calls()).toBe(2);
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
    expect(calls()).toBe(1);
    await vi.advanceTimersByTimeAsync(10000);
    expect(calls()).toBe(2);
    setDocumentVisibility('hidden');
    await vi.advanceTimersByTimeAsync(40000);
    expect(calls()).toBe(2);
    setDocumentVisibility('visible');
    await flushRequest();
    expect(calls()).toBe(3);
    // flushRequest advances up to 6ms past the immediate check, so keep that slack
    // before expecting the next periodic check.
    await vi.advanceTimersByTimeAsync(9980);
    expect(calls()).toBe(3);
    await vi.advanceTimersByTimeAsync(30);
    expect(calls()).toBe(4);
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
    expect(calls()).toBe(1);
    await vi.advanceTimersByTimeAsync(4000);
    expect(calls()).toBe(1);
    void controller.refresh();
    await flushRequest();
    expect(calls()).toBe(2);
    // flushRequest moves up to 6ms past each check, so the canceled cycle would have
    // fired by 10006ms while the refreshed cycle cannot fire before 14000ms.
    await vi.advanceTimersByTimeAsync(9000);
    expect(calls()).toBe(2);
    await vi.advanceTimersByTimeAsync(1010);
    expect(calls()).toBe(3);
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
    expect(calls()).toBe(2);
    expect(error).toHaveBeenCalledTimes(1);
    state = lifecycle('ready');
    await vi.advanceTimersByTimeAsync(10000);
    await flushRequest();
    expect(calls()).toBe(3);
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
    await flushRequest();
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
    await flushRequest();
    expect(error).toHaveBeenCalledWith('The AstroPhoto data directory could not be opened.', expect.objectContaining({
      action: expect.objectContaining({ label: 'Diagnostics', onClick: expect.any(Function) }),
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

test('failure details require confirmation before rebuilding beside the data directory', async () => {
  const state = lifecycle('waiting_user', { code: 'RECOVERY_REQUIRED', message: 'Invalid settings.', details: { config_invalid: true } });
  app.api.fetchApi.mockImplementation(async path => Response.json(path.endsWith('/reset') ? {} : state));
  const dialog = app.extensionManager.dialog.showExtensionDialog as ReturnType<typeof vi.fn>;
  const close = vi.fn();
  dialog.mockReturnValue({ closeDialog: close });
  const wrapper = mountLifecycle();
  await expect.poll(() => app.extensionManager.toast.error.mock.calls.length).toBeGreaterThan(0);
  const notice = app.extensionManager.toast.error.mock.calls.at(-1)![1];
  expect(notice.action.label).toBe('Diagnostics');
  notice.action.onClick();
  const details = mount(dialog.mock.calls.at(-1)![0].component);
  expect(details.text()).toContain('Invalid settings.');
  await details.findAll('button').find(button => button.text() === 'Clean up and rebuild…')!.trigger('click');
  expect(dialog.mock.calls).toHaveLength(2);
  const rebuild = mount(dialog.mock.calls.at(-1)![0].component);
  expect(rebuild.text()).toContain(state.data_root.path + '.backup-N');
  expect(app.api.fetchApi.mock.calls.some(([path]) => path.endsWith('/reset'))).toBe(false);
  await rebuild.findAll('button').find(button => button.text() === 'Back up and rebuild')!.trigger('click');
  await expect.poll(() => app.api.fetchApi.mock.calls.some(([path]) => path.endsWith('/reset'))).toBe(true);
  const [, request] = app.api.fetchApi.mock.calls.find(([path]) => path.endsWith('/reset'))!;
  expect(JSON.parse(String(request.body))).toEqual({});
  expect(close).toHaveBeenCalledTimes(2);
  rebuild.unmount();
  details.unmount();
  wrapper.unmount();
});

test('open failure details list the latest unrecognized names on separate lines', async () => {
  vi.useFakeTimers();
  let state = lifecycle('waiting_user', { code: 'TARGET_NOT_EMPTY', message: 'Directory contains unrecognized items.',
    details: { path: 'C:/fixture', entries: ['first.fit', '旧目录'], request_id: '12345678-1234-1234-1234-123456789abc' } });
  app.api.fetchApi.mockImplementation(async () => Response.json(state));
  const error = app.extensionManager.toast.error as ReturnType<typeof vi.fn>;
  const dialog = app.extensionManager.dialog.showExtensionDialog as ReturnType<typeof vi.fn>;
  let wrapper: ReturnType<typeof mountLifecycle> | undefined;
  try {
    wrapper = mountLifecycle();
    await flushRequest();
    expect(error).toHaveBeenCalledTimes(1);
    state = lifecycle('waiting_user', { code: 'TARGET_NOT_EMPTY', message: 'Directory contains unrecognized items.',
      details: { path: 'C:/fixture', entries: ['new.fit', '目录'], request_id: '12345678-1234-1234-1234-123456789abc' } });
    await vi.advanceTimersByTimeAsync(10000);
    expect(error).toHaveBeenCalledTimes(1);
    error.mock.calls.at(-1)![1].action.onClick();
    const details = mount(dialog.mock.calls.at(-1)![0].component);
    const lines = details.findAll('li').map(line => line.text());
    const heading = lines.indexOf('Unrecognized files and folders');
    expect(heading).toBeGreaterThanOrEqual(0);
    expect(lines.slice(heading, heading + 3)).toEqual(['Unrecognized files and folders', 'new.fit', '目录']);
    expect(lines).toContain('Request ID 12345678-1234-1234-1234-123456789abc');
    expect(lines).not.toContain('first.fit');
    details.unmount();
  } finally {
    wrapper?.unmount();
    vi.useRealTimers();
  }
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

test('open failure details show the latest reason without stacking notifications', async () => {
  let state = lifecycle('waiting_user', { code: 'DATABASE_INVALID', message: 'Settings could not be read.',
    details: { path: 'C:/fixture', config_invalid: true, database_recovery_available: false }, diagnostic_id: 'reason-one' });
  app.api.fetchApi.mockImplementation(async () => Response.json(state));
  const error = app.extensionManager.toast.error as ReturnType<typeof vi.fn>;
  const dialog = app.extensionManager.dialog.showExtensionDialog as ReturnType<typeof vi.fn>;
  error.mockReturnValueOnce(51).mockReturnValue(52);
  const wrapper = mountLifecycle();
  await expect.poll(() => error.mock.calls.length).toBe(1);
  const notice = error.mock.calls.at(-1)![1];
  expect(notice.description).toBeUndefined();
  notice.action.onClick();
  const first = mount(dialog.mock.calls.at(-1)![0].component);
  expect(first.text()).toContain('The data directory settings could not be read or validated.');
  first.unmount();
  state = lifecycle('waiting_user', { code: 'DATABASE_INVALID', message: 'Database could not be read.',
    details: { path: 'C:/fixture', config_invalid: false, database_recovery_available: false },
    diagnostic_id: 'reason-two' });
  let checked = calls();
  window.dispatchEvent(new PageTransitionEvent('pagehide'));
  window.dispatchEvent(new PageTransitionEvent('pageshow',{persisted:true}));
  await expect.poll(() => calls()).toBeGreaterThan(checked);
  await new Promise(resolve => setTimeout(resolve, 20));
  expect(error).toHaveBeenCalledTimes(1);
  notice.action.onClick();
  const latest = mount(dialog.mock.calls.at(-1)![0].component);
  expect(latest.text()).toContain('The asset database could not be opened.');
  expect(latest.text()).not.toContain('The data directory settings could not be read or validated.');
  latest.unmount();
  state = lifecycle('waiting_user', { code: 'DATABASE_INVALID', message: 'Database still unreadable.',
    details: { path: 'C:/fixture', config_invalid: false, database_recovery_available: false },
    diagnostic_id: 'reason-three' });
  checked = calls();
  window.dispatchEvent(new PageTransitionEvent('pagehide'));
  window.dispatchEvent(new PageTransitionEvent('pageshow',{persisted:true}));
  await expect.poll(() => calls()).toBeGreaterThan(checked);
  expect(error).toHaveBeenCalledTimes(1);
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
  expect(confirm.text()).toContain('AstroPhoto renames the entire data directory as a backup');
  await confirm.findAll('button').find(button => button.text() === 'Back up and rebuild')!.trigger('click');
  await expect.poll(() => app.api.fetchApi.mock.calls.filter(([path]) => path.endsWith('/reset')).length).toBe(1);
  const [, request] = app.api.fetchApi.mock.calls.find(([path]) => path.endsWith('/reset'))!;
  expect(JSON.parse(String(request.body))).toEqual({});
  await expect.poll(() => error.mock.calls.filter(([title]) => title === 'AstroPhoto data rebuild stopped.').length).toBe(1);
  const failure = error.mock.calls.find(([title]) => title === 'AstroPhoto data rebuild stopped.')![1];
  expect(failure.description).toBe('Another storage operation is active.');
  expect(failure.action.label).toBe('Diagnostics');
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
  expect(details.findAll('button').map(button => button.text())).toEqual(['Download log']);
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
    state = { ...lifecycle('ready'), reset: { step: 'failed', backup_path: 'D:/backups/localized', moved: [],
      error: { code: 'RECOVERY_REQUIRED', message: 'The original backup location is unavailable' } } };
    const errors = app.extensionManager.toast.error.mock.calls;
    await expect.poll(() => errors.at(-1)?.[1].description, { timeout: 4000 }).toBe(enSidebar.errors.RECOVERY_REQUIRED);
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
    expect(error.mock.calls[1][1].description).toBeUndefined();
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
