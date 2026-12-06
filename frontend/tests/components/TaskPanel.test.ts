import { mount } from '@vue/test-utils';
import { nextTick } from 'vue';
import { expect, test, vi } from 'vitest';
import TaskPanel from '../../src/features/tasks/TaskPanel.vue';
import { clearTaskError, reportTaskError, stopTaskTracking, taskReceipts } from '../../src/features/tasks/taskState';
import { createFrontendI18n } from '../../src/i18n';
import { app } from '../host';

test('tracks import and migration across views, restores state and clears only finished entries', async () => {
  sessionStorage.clear();
  const success = vi.fn();
  const error = vi.fn();
  Object.assign(app.extensionManager, { toast: { success, error, warning: vi.fn() } });
  const migration = { operation_id: 'migration-test', kind: 'migration', phase: 'copying',
    error: null, receipt: { processed: 1, total: 3 } };
  const imported = { operation_id: 'import-test', kind: 'import', phase: 'importing',
    error: null, receipt: { processed: 2, total: 4, direct_import: true } };
  let operations = [migration, imported];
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
  await panel.get('.ap-task-retry').trigger('click');
  expect(panel.emitted('resume')).toEqual([['import-test']]);
  reportTaskError('import-test', 'SOURCE_CHANGED', 'Asset import encountered an error.');
  await nextTick();
  expect(panel.text()).toContain('SOURCE_CHANGED');
  expect(error).toHaveBeenCalledTimes(1);
  clearTaskError('import-test');
  panel.unmount();
  operations = [{ ...migration, phase: 'completed', receipt: { processed: 3, total: 3 } }, imported];
  await expect.poll(() => success.mock.calls.length, { timeout: 5000 }).toBe(1);
  const reopened = mount(TaskPanel, options);
  await nextTick();
  expect(reopened.get('.ap-task-toggle').attributes('aria-expanded')).toBe('true');
  expect(reopened.text()).toContain('Data migration');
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
    expect(panel.get('li').text()).toContain('#2');
    expect(panel.findAll('.ap-task-dismiss')).toHaveLength(1);
    await panel.get('.ap-task-retry').trigger('click');
    expect(panel.emitted('resume')).toEqual([['paused-test']]);
    operations = [{ ...operation, phase: 'cancelled' }];
    await expect.poll(() => panel.findAll('.ap-task-retry'), { timeout: 5000 }).toHaveLength(0);
    expect(panel.get('li').text()).toContain('#2');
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
    await expect.poll(() => app.extensionManager.toast.error.mock.calls.map(([title]) => title)).toContain('Unable to update task status. Retrying.');
    expect(panel.findAll('.ap-task-item')).toHaveLength(0);
    available = true;
    await expect.poll(() => panel.find('.ap-task-panel').exists(), { timeout: 5000 }).toBe(false);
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
    await expect.poll(() => app.extensionManager.toast.error.mock.calls.map(([title]) => title)).toContain('Unable to update task status. Retrying.');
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

test('page suspension aborts polling and restores one tracker without stale responses', async () => {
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
  let mounted = true;
  try {
    await expect.poll(() => !!firstSignal).toBe(true);
    panel.unmount(); // Tracking intentionally survives sidebar destruction.
    mounted = false;
    window.dispatchEvent(new PageTransitionEvent('pagehide', { persisted: true }));
    expect(firstSignal!.aborted).toBe(true);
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
    if (mounted) panel.unmount();
    stopTaskTracking();
    sessionStorage.clear();
  }
});
