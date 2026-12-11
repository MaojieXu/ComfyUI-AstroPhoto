import { app } from '../host';
import { mount } from '@vue/test-utils';
import { effectScope } from 'vue';
import { expect, test, vi } from 'vitest';
import { ApiError, httpError } from '../../src/api/client';
import { useMutation } from '../../src/shared/useMutation';
import { EquipmentError } from '../../src/features/equipment/components/equipmentFields';
import { useStorageAction } from '../../src/features/storage/useStorageAction';
import StorageError from '../../src/features/storage/StorageError.vue';
import LibraryError from '../../src/features/assets/LibraryError.vue';
import { createFrontendI18n } from '../../src/i18n';
import { useResource } from '../../src/shared/useResource';
import { Feedback } from '../../src/shared/Feedback';
import enSidebar from '../../src/i18n/locales/en/sidebar.json';

test('the same poll error stays deduplicated until recovery and retry uses the latest request', async () => {
  const retry = vi.fn();
  const toast = app.extensionManager.toast.error;
  toast.mockReturnValue(42);
  const view = mount(Feedback, { props: { error: new ApiError('network'), retry },
    global: { plugins: [createFrontendI18n()] } });
  try {
    const [, notice] = toast.mock.calls.at(-1)!;
    expect(notice.duration).toBe(Infinity);
    const attempts = toast.mock.calls.length;
    // The host can dismiss the toast independently of the error state.
    app.extensionManager.toast.dismiss(42);
    await view.setProps({ error: new ApiError('network') });
    expect(toast.mock.calls.length).toBe(attempts);
    notice.action.onClick();
    const [dialog] = app.extensionManager.dialog.showExtensionDialog.mock.calls.at(-1)!;
    const details = mount(dialog.component);
    await details.findAll('button').find(button => button.text() === 'Retry')!.trigger('click');
    expect(retry).toHaveBeenCalledOnce();
    details.unmount();
    await view.setProps({ error: null });
    expect(app.extensionManager.toast.dismiss).toHaveBeenLastCalledWith(42);
    await view.setProps({ error: new ApiError('network') });
    expect(toast.mock.calls.length).toBe(attempts + 1);
  } finally {
    view.unmount();
  }
});

test('mutation and storage actions preserve network errors and diagnose unexpected exceptions', async () => {
  const log = vi.spyOn(console, 'error').mockImplementation(() => {});
  const scope = effectScope();
  const actions = scope.run(() => ({ mutation: useMutation(), storage: useStorageAction() }))!;
  const network = new ApiError('network');
  const failure = new Error('private internal failure');
  try {
    await actions.mutation.run(async () => { throw network; });
    expect(actions.mutation.error.value).toBe(network);
    expect(log).not.toHaveBeenCalled();
    await actions.mutation.run(async () => { throw failure; });
    expect(actions.mutation.error.value?.code).toBe('unexpected');
    expect(log).toHaveBeenCalledWith('AstroPhoto unexpected error', failure);
    await actions.storage.run(async () => { throw failure; });
    expect(actions.storage.error.value).toBe('unexpected');
    const displayed = mount(StorageError, { props: { code: actions.storage.error.value, notify: false },
      global: { plugins: [createFrontendI18n()] } });
    expect(displayed.text()).toContain(enSidebar.errors.unexpected);
    expect(displayed.text()).not.toContain('private internal failure');
    displayed.unmount();
    const equipment = mount(EquipmentError, { props: { error: actions.mutation.error.value },
      global: { plugins: [createFrontendI18n()] } });
    expect(app.extensionManager.toast.error).toHaveBeenCalledWith(enSidebar.errors.unexpected, expect.anything());
    expect(equipment.text()).not.toContain('Unable to connect to ComfyUI.');
    equipment.unmount();
    await actions.storage.run(async () => { throw network; });
    expect(actions.storage.error.value).toBe('network');
    const disconnected = mount(StorageError, { props: { code: actions.storage.error.value, notify: false },
      global: { plugins: [createFrontendI18n()] } });
    expect(disconnected.text()).toContain('Unable to connect to ComfyUI.');
    disconnected.unmount();
  } finally {
    scope.stop();
    log.mockRestore();
  }
});

test('resource loader catches synchronous defects without presenting them as connection failures', async () => {
  const log = vi.spyOn(console, 'error').mockImplementation(() => {});
  const failure = new Error('loader defect');
  const scope = effectScope();
  try {
    const value = scope.run(() => useResource(() => { throw failure; }))!;
    await expect.poll(() => value.resource.value.state).toBe('error');
    const result = value.resource.value;
    expect(result.state === 'error' && result.error.code).toBe('unexpected');
    expect(log).toHaveBeenCalledWith('AstroPhoto unexpected error', failure);
  } finally {
    scope.stop();
    log.mockRestore();
  }
});

test('refresh ignores a late response from an aborted resource request', async () => {
  const scope = effectScope();
  const resolvers: ((value: string) => void)[] = [];
  const signals: AbortSignal[] = [];
  try {
    const value = scope.run(() => useResource((signal: AbortSignal) => {
      signals.push(signal);
      return new Promise<string>(resolve => resolvers.push(resolve));
    }))!;
    value.refresh();
    await expect.poll(() => resolvers.length).toBe(2);
    expect(signals[0].aborted).toBe(true);
    resolvers[1]('new');
    await expect.poll(() => value.resource.value).toEqual({ state: 'ready', data: 'new' });
    resolvers[0]('old');
    await Promise.resolve();
    expect(value.resource.value).toEqual({ state: 'ready', data: 'new' });
  } finally {
    scope.stop();
  }
});

test('unconfirmed catalog state is visible after managed files were deleted', () => {
  const error = new ApiError('INTERNAL_STORAGE_ERROR', 500, undefined, undefined,
    { catalog_state: 'unconfirmed', deleted_files: ['example'] });
  const view = mount(LibraryError, { props: { error }, global: { plugins: [createFrontendI18n()] } });
  const [, notice] = app.extensionManager.toast.error.mock.calls.at(-1)!;
  notice.action.onClick();
  const [options] = app.extensionManager.dialog.showExtensionDialog.mock.calls.at(-1)!;
  const details = mount(options.component);
  expect(details.text()).toContain('Some files have been deleted, but the catalog status is unconfirmed.');
  expect(details.text()).toContain('Refresh and check before deciding whether to retry.');
  details.unmount();
  view.unmount();
});

test('partial deletion shows both remaining work and incomplete cleanup', () => {
  const error = new ApiError('MANAGED_FILE_DELETE_FAILED', 409, undefined, undefined,
    { removed_asset_ids: ['one'], remaining_asset_ids: ['two'], file_name: 'two.fit', cleanup_pending: true });
  const view = mount(LibraryError, { props: { error }, global: { plugins: [createFrontendI18n()] } });
  const [, notice] = app.extensionManager.toast.error.mock.calls.at(-1)!;
  notice.action.onClick();
  const [options] = app.extensionManager.dialog.showExtensionDialog.mock.calls.at(-1)!;
  const details = mount(options.component);
  expect(details.text()).toContain('Removed 1 members. 1 remain. Failed file two.fit.');
  expect(details.text()).toContain('The asset was deleted, but cleanup is incomplete. Check storage status.');
  details.unmount();
  view.unmount();
});

test('HTTP errors keep the diagnostic evidence the host published', async () => {
  const requestId = '12345678-1234-1234-1234-123456789abc';

  const response = new Response(JSON.stringify({
    error: { code: 'INVALID_STORAGE_PATH', message: 'The path is invalid',
      stage: 'write_file', reason_code: 'source_path_invalid' },
    request_id: requestId,
  }), { status: 422, headers: { 'Content-Type': 'application/json' } });
  const error = await httpError(response);
  expect(error).toMatchObject({ code: 'INVALID_STORAGE_PATH', status: 422, requestId,
    stage: 'write_file', reasonCode: 'source_path_invalid' });

  const header = await httpError(new Response('{}', { status: 503, headers: { 'X-Request-ID': requestId } }));
  expect(header.requestId).toBe(requestId);
});
