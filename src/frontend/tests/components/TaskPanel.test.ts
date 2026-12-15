import { bindTaskTracking } from '../../src/features/tasks/taskState';
import { beforeEach } from 'vitest';
import { effectScope } from 'vue';

let i18n: ReturnType<typeof createFrontendI18n>;
beforeEach(() => {
  const scope = effectScope();
  i18n = createFrontendI18n();
  const {global} = i18n;
  scope.run(()=>bindTaskTracking(ref(true),ref(true),(key,values,fallback)=>global.t(key,values??{},fallback??'')));
  return () => scope.stop();
});
import { mount } from '@vue/test-utils';
import { nextTick, ref, shallowRef } from 'vue';
import { expect, test, vi } from 'vitest';
import TaskPanel from '../../src/features/tasks/TaskPanel.vue';
import { clearTaskError, reportTaskError, stopTaskTracking, taskReceipts } from '../../src/features/tasks/taskState';
import { createFrontendI18n } from '../../src/i18n';
import enSidebar from '../../src/i18n/locales/en/sidebar.json';
import zhSidebar from '../../src/i18n/locales/zh/sidebar.json';
import { app } from '../host';

test('tracks imports across views, restores state and clears only finished entries', async () => {
  sessionStorage.clear();
  const success = vi.fn();
  const error = vi.fn();
  Object.assign(app.extensionManager, { toast: { success, error, warning: vi.fn() } });
  const backgroundImport = { operation_id: 'other-import', kind: 'import', phase: 'importing', status: 'running',
    error: null, receipt: { processed: 1, total: 3 } };
  const imported = { operation_id: 'import-test', kind: 'import', phase: 'paused',
    error: null, receipt: { processed: 2, total: 4, direct_import: true } };
  let operations = [backgroundImport, imported];
  app.api.fetchApi.mockImplementation(async (path: string) => {
    expect(path).toBe('/astrophoto/v1/storage/operations');
    return Response.json({ operations });
  });
  const options = { attachTo: document.body, global: { plugins: [createFrontendI18n()] } };
  const panel = mount(TaskPanel, options);
  await expect.poll(() => panel.findAll('.ap-task-item')).toHaveLength(2);
  expect(panel.get('.ap-task-toggle').attributes('aria-expanded')).toBe('false');
  await panel.get('.ap-task-toggle').trigger('click');
  expect(panel.findAll('progress').map(item => item.attributes('value'))).toEqual(['1', '2']);
  expect(panel.findAll('.ap-task-dismiss')).toHaveLength(0);
  await panel.get('.ap-task-primary').trigger('click');
  expect(panel.emitted('resume')).toEqual([['import-test']]);
  reportTaskError('import-test', 'SOURCE_CHANGED', 'Asset import encountered an error.');
  await nextTick();
  expect(panel.text()).toContain('The source file changed during this operation.');
  expect(error).toHaveBeenCalledTimes(1);
  clearTaskError('import-test');
  panel.unmount();
  operations = [{ ...backgroundImport, status: 'completed', phase: 'completed', receipt: { processed: 3, total: 3 } }, imported];
  const reopened = mount(TaskPanel, options);
  await expect.poll(() => reopened.findAll('.ap-task-dismiss')).toHaveLength(1);
  expect(reopened.get('.ap-task-toggle').attributes('aria-expanded')).toBe('true');
  expect(reopened.text()).toContain('Asset import');
  await reopened.get('.ap-task-dismiss').trigger('click');
  expect(reopened.findAll('.ap-task-item')).toHaveLength(1);
  reopened.unmount();
  stopTaskTracking();
  taskReceipts.value = [];
  sessionStorage.clear();
});

test('paused direct imports can resume or dismiss and cancelled imports retain frame errors', async () => {
  sessionStorage.clear();
  const operation = { operation_id: 'paused-test', kind: 'import', phase: 'paused',
    error: null, receipt: { processed: 1, total: 2, direct_import: true,
      errors: [{ entry: 2, code: 'SOURCE_CHANGED' }] } };
  let operations = [operation];
  app.api.fetchApi.mockImplementation(async () => Response.json({ operations }));
  const panel = mount(TaskPanel, { attachTo: document.body, global: { plugins: [createFrontendI18n()] } });
  try {
    await expect.poll(() => panel.findAll('.ap-task-item')).toHaveLength(1);
    await panel.get('.ap-task-toggle').trigger('click');
    expect(panel.text()).toContain('Waiting to resume');
    expect(panel.get('.ap-task-error').text()).toContain('#2');
    expect(panel.findAll('.ap-task-dismiss')).toHaveLength(0);
    await panel.get('.ap-task-primary').trigger('click');
    expect(panel.emitted('resume')).toEqual([['paused-test']]);
    operations = [{ ...operation, phase: 'cancelled' }];
    await expect.poll(() => panel.findAll('.ap-task-primary'), { timeout: 5000 }).toHaveLength(0);
    expect(panel.findAll('.ap-task-error').some(item => item.text().includes('#2'))).toBe(true);
    await panel.get('.ap-task-dismiss').trigger('click');
    expect(panel.find('.ap-task-item').exists()).toBe(false);
  } finally {
    panel.unmount();
    stopTaskTracking();
    sessionStorage.clear();
  }
});

test.each([true, false])('completed import with binding failure is partial (direct: %s)', async direct => {
  sessionStorage.clear();
  const success = vi.fn();
  const warning = vi.fn();
  Object.assign(app.extensionManager, { toast: { success, error: vi.fn(), warning } });
  let operations: Array<Record<string, unknown>> = [{ operation_id: 'binding-test', kind: 'import', phase: 'importing',
    error: null, ...(direct ? {} : { status: 'running' }),
    receipt: { processed: 0, total: 1, ...(direct ? { direct_import: true } : {}) } }];
  app.api.fetchApi.mockImplementation(async () => Response.json({ operations }));
  const panel = mount(TaskPanel, { attachTo: document.body, global: { plugins: [createFrontendI18n()] } });
  try {
    await expect.poll(() => panel.findAll('.ap-task-item')).toHaveLength(1);
    operations = [{ ...operations[0], phase: 'completed', ...(direct ? {} : { status: 'partial' }),
      receipt: { processed: 1, total: 1, ...(direct ? { direct_import: true } : {}),
        binding_error: { code: 'LIBRARY_RECORD_NOT_FOUND' } } }];
    await expect.poll(() => warning.mock.calls.length, { timeout: 5000 }).toBe(1);
    await panel.get('.ap-task-toggle').trigger('click');
    expect(panel.text()).toContain('Partially completed');
    expect(panel.text()).toContain('Assets imported. Calibration binding failed.');
    expect(success).not.toHaveBeenCalled();
    expect(panel.find('.ap-task-retry').exists()).toBe(false);
  } finally {
    panel.unmount();
    stopTaskTracking();
    sessionStorage.clear();
  }
});

test.each([
  { binding_error: {} },
  { binding_error: { code: '' } },
  { errors: [{ entry: 0, code: 'SOURCE_CHANGED' }] },
  { errors: [{ entry: 1, code: '' }] },
])('invalid failure data does not appear as a successful task: %j', async invalid => {
  sessionStorage.clear();
  app.api.fetchApi.mockImplementation(async () => Response.json({ operations: [{
    operation_id: 'invalid-binding', kind: 'import', phase: 'completed', status: 'partial', error: null,
    receipt: { processed: 1, total: 1, ...invalid },
  }] }));
  const panel = mount(TaskPanel, { attachTo: document.body, global: { plugins: [createFrontendI18n()] } });
  try {
    await expect.poll(() => panel.text()).toContain('Unable to load tasks');
    expect(panel.findAll('.ap-task-item')).toHaveLength(0);
  } finally {
    panel.unmount();
    stopTaskTracking();
    sessionStorage.clear();
  }
});

test('first poll failure is visible and clears when the empty list loads', async () => {
  sessionStorage.clear();
  let available = false;
  app.api.fetchApi.mockImplementation(async () => {
    if (!available) throw new TypeError('offline');
    return Response.json({ operations: [] });
  });
  const panel = mount(TaskPanel, { attachTo: document.body, global: { plugins: [createFrontendI18n()] } });
  try {
    await expect.poll(() => panel.text()).toContain('Unable to load tasks');
    await panel.get('.ap-task-toggle').trigger('click');
    await expect.poll(() => app.extensionManager.toast.error.mock.calls.map(([title]) => title)).toContain(enSidebar.taskPanel.updateFailed);
    expect(panel.findAll('.ap-task-item')).toHaveLength(0);
    available = true;
    await expect.poll(() => panel.text(), { timeout: 5000 }).toContain('No tasks');
    expect(panel.find('.ap-task-item').exists()).toBe(false);
  } finally {
    panel.unmount();
    stopTaskTracking();
    sessionStorage.clear();
  }
});

test('poll failure retains previous tasks and marks them as potentially stale', async () => {
  sessionStorage.clear();
  const operation = { operation_id: 'active-test', kind: 'import', phase: 'importing', status: 'running',
    error: null, receipt: { processed: 1, total: 2 } };
  let available = true;
  app.api.fetchApi.mockImplementation(async () => {
    if (!available) throw new TypeError('offline');
    return Response.json({ operations: [operation] });
  });
  const panel = mount(TaskPanel, { attachTo: document.body, global: { plugins: [createFrontendI18n()] } });
  try {
    await expect.poll(() => panel.findAll('.ap-task-item')).toHaveLength(1);
    available = false;
    await expect.poll(() => panel.text(), { timeout: 5000 }).toContain('Status may be out of date');
    await panel.get('.ap-task-toggle').trigger('click');
    await expect.poll(() => app.extensionManager.toast.error.mock.calls.map(([title]) => title)).toContain(enSidebar.taskPanel.updateFailed);
    expect(panel.findAll('.ap-task-item')).toHaveLength(1);
    available = true;
    await expect.poll(() => panel.text(), { timeout: 5000 }).not.toContain('Status may be out of date');
    expect(panel.findAll('.ap-task-item')).toHaveLength(1);
  } finally {
    panel.unmount();
    stopTaskTracking();
    sessionStorage.clear();
  }
});

test('closing the task panel aborts polling and reopening ignores stale responses', async () => {
  sessionStorage.clear();
  let firstSignal: AbortSignal | undefined;
  let releaseFirst!: (response: Response) => void;
  const first = new Promise<Response>(resolve => { releaseFirst = resolve; });
  const job = { operation_id: 'current', kind: 'import', phase: 'importing', status: 'running',
    error: null, receipt: { processed: 1, total: 2 } };
  app.api.fetchApi.mockImplementation((_path: string, options: RequestInit) => {
    if (!firstSignal) { firstSignal = options.signal as AbortSignal; return first; }
    return Promise.resolve(Response.json({ operations: [job] }));
  });
  const panel = mount(TaskPanel, { attachTo: document.body, global: { plugins: [createFrontendI18n()] } });
  let reopened: ReturnType<typeof mount> | undefined;
  try {
    await expect.poll(() => !!firstSignal).toBe(true);
    panel.unmount();
    await nextTick();
    expect(firstSignal!.aborted).toBe(true);
    reopened = mount(TaskPanel, { attachTo: document.body, global: { plugins: [createFrontendI18n()] } });
    window.dispatchEvent(new PageTransitionEvent('pageshow', { persisted: true }));
    window.dispatchEvent(new PageTransitionEvent('pageshow', { persisted: true }));
    await expect.poll(() => taskReceipts.value[0]?.operation_id).toBe('current');
    expect(app.api.fetchApi).toHaveBeenCalledTimes(2);
    releaseFirst(Response.json({ operations: [] }));
    await new Promise(resolve => setTimeout(resolve, 50));
    expect(taskReceipts.value[0]?.operation_id).toBe('current');
    stopTaskTracking();
    window.dispatchEvent(new PageTransitionEvent('pageshow', { persisted: true }));
    expect(app.api.fetchApi).toHaveBeenCalledTimes(2);
  } finally {
    releaseFirst(Response.json({ operations: [] }));
    if (reopened) reopened.unmount();
    else panel.unmount();
    stopTaskTracking();
    sessionStorage.clear();
  }
});

function lifecycleController(state: Record<string, unknown>) {
  const lifecycle = shallowRef(state);
  const controller = {
    lifecycle,
    ready: ref(state.lifecycle_status === 'ready'),
    recoveryBusy: ref(false),
    phase: shallowRef(state.lifecycle_status),
    canReset: shallowRef(false),
    canRecoverDatabase: shallowRef(false),
    confirmingReset: shallowRef(false),
    refresh: vi.fn(),
    confirmReset: vi.fn(),
    stop: vi.fn(),
  };
  return { lifecycle, controller };
}

test('opening steps appear in the task list without loading business tasks', async () => {
  sessionStorage.clear();
  const { lifecycle, controller } = lifecycleController({
    status: 'opening', lifecycle_status: 'opening', step: 'preparing_database',
    data_root: { path: 'C:/data' }, error: null, next_retry_at: null, notices: [],
  });
  const panel = mount(TaskPanel, { props: { lifecycle: controller as never, enabled: false },
    attachTo: document.body, global: { plugins: [createFrontendI18n()] } });
  try {
    await panel.get('.ap-task-toggle').trigger('click');
    expect(panel.text()).toContain('Opening data directory');
    expect(panel.text()).toContain('Preparing database…');
    expect(panel.find('progress').exists()).toBe(false);
    lifecycle.value = { ...lifecycle.value, step: 'finalizing' };
    await nextTick();
    expect(panel.text()).toContain('Finishing initialization…');
    lifecycle.value = { ...lifecycle.value, step: null };
    await nextTick();
    expect(panel.text()).toContain('Initializing data directory…');
    expect(panel.text()).not.toContain('Finishing initialization');
    expect(app.api.fetchApi).not.toHaveBeenCalled();
  } finally { panel.unmount(); sessionStorage.clear(); }
});

test('opening ends the task entry when storage becomes ready or the attempt fails', async () => {
  sessionStorage.clear();
  const { lifecycle, controller } = lifecycleController({
    status: 'opening', lifecycle_status: 'opening', step: 'checking_directory',
    data_root: { path: 'C:/data' }, error: null, next_retry_at: null, notices: [],
  });
  const panel = mount(TaskPanel, { props: { lifecycle: controller as never, enabled: false },
    attachTo: document.body, global: { plugins: [createFrontendI18n()] } });
  try {
    await panel.get('.ap-task-toggle').trigger('click');
    expect(panel.text()).toContain('Checking data directory…');
    expect(panel.find('.ap-task-primary').exists()).toBe(false);
    expect(panel.find('.ap-task-more').exists()).toBe(false);
    lifecycle.value = { ...lifecycle.value, status: 'ready', lifecycle_status: 'ready', step: null };
    await nextTick();
    expect(panel.findAll('.ap-task-item')).toHaveLength(0);
    lifecycle.value = { ...lifecycle.value, status: 'waiting_user', lifecycle_status: 'waiting_user',
      step: 'preparing_database', error: { code: 'DATABASE_INVALID', message: 'DATABASE_INVALID' } };
    await nextTick();
    expect(panel.findAll('.ap-task-item')).toHaveLength(0);
    expect(app.api.fetchApi).not.toHaveBeenCalled();
  } finally { panel.unmount(); sessionStorage.clear(); }
});

test('data reset still reports its own step and progress in the shared list', async () => {
  sessionStorage.clear();
  const { controller } = lifecycleController({
    status: 'resetting', lifecycle_status: 'resetting', step: null, data_root: { path: 'C:/data' },
    error: null, next_retry_at: null, notices: [],
    reset: { step: 'backing_up', backup_path: 'D:/backup', moved: [], copied_bytes: 512, total_bytes: 2048 },
  });
  const panel = mount(TaskPanel, { props: { lifecycle: controller as never, enabled: false },
    attachTo: document.body, global: { plugins: [createFrontendI18n()] } });
  try {
    await panel.get('.ap-task-toggle').trigger('click');
    expect(panel.text()).toContain('Rebuilding AstroPhoto data');
    expect(panel.text()).toContain('Backing up the data directory…');
    expect(panel.get('progress').attributes('value')).toBe('512');
    expect(app.api.fetchApi).not.toHaveBeenCalled();
  } finally { panel.unmount(); sessionStorage.clear(); }
});

test('only offers cancellation that the backend advertises and confirms it', async () => {
  sessionStorage.clear();
  const job = { operation_id: 'cancel-test', kind: 'import', phase: 'importing', status: 'running',
    origin: 'browser', cancellable: true, cancel_requested: false, error: null,
    receipt: { processed: 1, total: 4 } };
  const cancel = vi.fn(async () => Response.json({ request_id: 'request-1' }));
  app.api.fetchApi.mockImplementation(async (path: string) => {
    if (path.endsWith('/storage/operations')) return Response.json({ operations: [job] });
    if (path.endsWith('/assets/imports/cancel-test/cancel')) return cancel();
    throw new Error(path);
  });
  app.extensionManager.dialog.confirm.mockResolvedValue(true);
  const panel = mount(TaskPanel, { attachTo: document.body, global: { plugins: [createFrontendI18n()] } });
  try {
    await expect.poll(() => panel.findAll('.ap-task-item')).toHaveLength(1);
    await panel.get('.ap-task-toggle').trigger('click');
    await panel.get('.ap-task-primary').trigger('click');
    await expect.poll(() => cancel.mock.calls.length).toBe(1);
  } finally { panel.unmount(); sessionStorage.clear(); }
});

test('agent success is only announced after the open panel observed the task change', async () => {
  sessionStorage.clear();
  const success = vi.fn();
  Object.assign(app.extensionManager, { toast: { success, error: vi.fn(), warning: vi.fn() } });
  const job = { operation_id: 'agent-task', kind: 'import', phase: 'importing', status: 'running',
    origin: 'agent', cancellable: false, cancel_requested: false, error: null,
    receipt: { processed: 1, total: 2 } };
  let operations = [job];
  app.api.fetchApi.mockImplementation(async () => Response.json({ operations }));
  const panel = mount(TaskPanel, { attachTo: document.body, global: { plugins: [createFrontendI18n()] } });
  try {
    await expect.poll(() => panel.findAll('.ap-task-item')).toHaveLength(1);
    operations = [{ ...job, phase: 'completed', status: 'completed', receipt: { processed: 2, total: 2 } }];
    await expect.poll(() => success.mock.calls.length, { timeout: 5000 }).toBe(1);
    panel.unmount();
    const reopened = mount(TaskPanel, { attachTo: document.body, global: { plugins: [createFrontendI18n()] } });
    await nextTick();
    await new Promise(resolve => setTimeout(resolve, 100));
    expect(success).toHaveBeenCalledTimes(1);
    reopened.unmount();
  } finally { stopTaskTracking(); sessionStorage.clear(); }
});

test('a resident task failure notification is rebuilt in the current language', async () => {
  sessionStorage.clear();
  const error = vi.fn().mockReturnValue(91);
  const dismiss = vi.fn();
  Object.assign(app.extensionManager, { toast: { success: vi.fn(), error, warning: vi.fn(), dismiss } });
  const running = { operation_id: 'locale-task', kind: 'import', phase: 'importing', status: 'running',
    error: null, receipt: { processed: 1, total: 2 } };
  const failed = { ...running, phase: 'failed', status: 'failed', error: { code: 'SOURCE_CHANGED' } };
  let operations = [running];
  app.api.fetchApi.mockImplementation(async () => Response.json({ operations }));

  const panel = mount(TaskPanel, { attachTo: document.body, global: { plugins: [i18n] } });
  try {
    await expect.poll(() => panel.findAll('.ap-task-item').length).toBe(1);
    operations = [failed];
    await expect.poll(() => error.mock.calls.length, { timeout: 5000 }).toBe(1);
    expect(error.mock.calls[0][0])
      .toBe(enSidebar.taskPanel.failedTitle.replace('{name}', enSidebar.taskPanel.import));
    expect(error.mock.calls[0][1].description).toBe(enSidebar.errors.SOURCE_CHANGED);
    i18n.global.locale.value = 'zh';
    await nextTick();
    expect(dismiss).toHaveBeenCalledWith(91);
    expect(error.mock.calls.length).toBe(2);
    expect(error.mock.calls[1][0])
      .toBe(zhSidebar.taskPanel.failedTitle.replace('{name}', zhSidebar.taskPanel.import));
    expect(error.mock.calls[1][1].description).toBe(zhSidebar.errors.SOURCE_CHANGED);
  } finally {
    panel.unmount();
    stopTaskTracking();
    taskReceipts.value = [];
    sessionStorage.clear();
  }
});

test('an unrecognized receipt code uses the generic error text', async () => {
  sessionStorage.clear();
  const error = vi.fn();
  Object.assign(app.extensionManager, { toast: { success: vi.fn(), error, warning: vi.fn() } });
  const running = { operation_id: 'unknown-code', kind: 'import', phase: 'importing', status: 'running',
    error: null, receipt: { processed: 1, total: 2 } };
  const failed = { ...running, phase: 'failed', status: 'failed', error: { code: 'SOMETHING_NEW' } };
  let operations = [running];
  app.api.fetchApi.mockImplementation(async () => Response.json({ operations }));
  const panel = mount(TaskPanel, { attachTo: document.body, global: { plugins: [createFrontendI18n()] } });
  try {
    await expect.poll(() => panel.findAll('.ap-task-item').length).toBe(1);
    operations = [failed];
    await expect.poll(() => error.mock.calls.length, { timeout: 5000 }).toBe(1);
    expect(error.mock.calls[0][1].description).toBe(enSidebar.errors.unregistered
      .replace('{stage}', enSidebar.errors.factMissing).replace('{reason}', enSidebar.errors.factMissing));
    expect(error.mock.calls[0][1].description).not.toContain('SOMETHING_NEW');
  } finally {
    panel.unmount();
    stopTaskTracking();
    taskReceipts.value = [];
    sessionStorage.clear();
  }
});

test('a client-side task failure keeps one notification in the new language', async () => {
  sessionStorage.clear();
  const error = vi.fn().mockReturnValue(95);
  const dismiss = vi.fn();
  Object.assign(app.extensionManager, { toast: { success: vi.fn(), error, warning: vi.fn(), dismiss } });
  const running = { operation_id: 'local-error', kind: 'import', phase: 'importing', status: 'running',
    error: null, receipt: { processed: 1, total: 2 } };
  app.api.fetchApi.mockImplementation(async () => Response.json({ operations: [running] }));

  const panel = mount(TaskPanel, { attachTo: document.body, global: { plugins: [i18n] } });
  try {
    await expect.poll(() => panel.findAll('.ap-task-item').length).toBe(1);
    reportTaskError('local-error', 'SOURCE_CHANGED',
      enSidebar.taskPanel.failedTitle.replace('{name}', enSidebar.taskPanel.import), enSidebar.taskPanel.failedHint);
    await nextTick();
    expect(error).toHaveBeenCalledTimes(1);
    i18n.global.locale.value = 'zh';
    await nextTick();
    expect(dismiss).toHaveBeenCalledWith(95);
    expect(error).toHaveBeenCalledTimes(2);
    expect(error.mock.calls[1][1].description).toBe(zhSidebar.taskPanel.failedHint);
  } finally {
    panel.unmount();
    stopTaskTracking();
    taskReceipts.value = [];
    sessionStorage.clear();
  }
});

test('an unopened store suppresses task polling and notices', async () => {
  sessionStorage.clear();
  const error = vi.fn();
  Object.assign(app.extensionManager, { toast: { success: vi.fn(), error, warning: vi.fn() } });
  app.api.fetchApi.mockImplementation(async () => Response.json({
    error: { code: 'STORAGE_NOT_OPEN', stage: 'dispatch_handler', reason_code: 'handler_exception' },
    request_id: crypto.randomUUID(),
  }, { status: 503 }));
  const { controller } = lifecycleController({
    status: 'waiting_user', lifecycle_status: 'waiting_user', step: 'preparing_database',
    data_root: { path: 'C:/data' }, error: { code: 'RECOVERY_REQUIRED', message: 'RECOVERY_REQUIRED' },
    next_retry_at: null, notices: [],
  });
  const panel = mount(TaskPanel, { props: { lifecycle: controller as never },
    global: { plugins: [createFrontendI18n()] } });
  try {
    await nextTick();
    expect(app.api.fetchApi).not.toHaveBeenCalled();
    expect(error).not.toHaveBeenCalled();
  } finally {
    panel.unmount();
    stopTaskTracking();
    taskReceipts.value = [];
    sessionStorage.clear();
  }
});

test('a standalone poll failure names the action and keeps the failure facts', async () => {
  sessionStorage.clear();
  const error = vi.fn();
  Object.assign(app.extensionManager, { toast: { success: vi.fn(), error, warning: vi.fn() } });
  const requestId = crypto.randomUUID();
  app.api.fetchApi.mockImplementation(async () => Response.json({
    error: { code: 'STORAGE_NOT_OPEN', stage: 'dispatch_handler', reason_code: 'handler_exception' },
    request_id: requestId,
  }, { status: 503 }));
  const panel = mount(TaskPanel, { global: { plugins: [createFrontendI18n()] } });
  try {
    await expect.poll(() => error.mock.calls.length, { timeout: 5000 }).toBe(1);
    const [title, options] = error.mock.calls[0];
    expect(title).toBe(enSidebar.taskPanel.updateFailed);
    expect(options.description).toBe(enSidebar.taskPanel.updateFailedHint
      .replace('{reason}', enSidebar.errors.STORAGE_NOT_OPEN));
    expect(options.action.label).toBe(enSidebar.storageLifecycle.diagnostics);
  } finally {
    panel.unmount();
    stopTaskTracking();
    taskReceipts.value = [];
    sessionStorage.clear();
  }
});
