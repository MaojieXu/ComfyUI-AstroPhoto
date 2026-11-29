import { mount } from '@vue/test-utils';
import { afterEach, expect, test, vi } from 'vitest';
import DirectImportProgress from '../../src/features/assets/DirectImportProgress.vue';
import { createFrontendI18n } from '../../src/i18n';
import { saveTicket, savedTicket } from '../../src/features/assets/directTransfer';
import { app } from '../host';

const ticket = { preview_id: 'job', idempotency_key: 'key' };
let dispose: (() => void) | undefined;
afterEach(() => { dispose?.(); dispose = undefined; saveTicket(); vi.restoreAllMocks(); });

function mountRecovery() {
  saveTicket(ticket);
  const view = mount(DirectImportProgress, { props: { ticket, files: [], workspaces: [] },
    global: { plugins: [createFrontendI18n()] } });
  dispose = () => view.unmount();
  return view;
}

test('an unrelated 404 neither restarts nor forgets a direct import', async () => {
  app.api.fetchApi.mockImplementation(async () => Response.json({ error: { code: 'WORKSPACE_NOT_FOUND' } }, { status: 404 }));
  const view = mountRecovery();
  await expect.poll(() => view.text()).toContain('WORKSPACE_NOT_FOUND');
  expect(app.api.fetchApi.mock.calls.every(([, request]) => request.method !== 'POST')).toBe(true);
  const cancel = view.findAll('button').find(button => button.text() === 'Cancel operation')!;
  await cancel.trigger('click');
  await expect.poll(() => app.api.fetchApi.mock.calls.some(([, request]) => request.method === 'DELETE')).toBe(true);
  await expect.poll(() => cancel.attributes('disabled')).toBeUndefined();
  expect(savedTicket()).toEqual(ticket);
  expect(view.emitted('close')).toBeUndefined();
});

test('a specifically missing job can start from its saved idempotent ticket', async () => {
  app.api.fetchApi.mockImplementation(async (_path: string, request: RequestInit) => request.method === 'GET'
    ? Response.json({ error: { code: 'OPERATION_NOT_FOUND' } }, { status: 404 })
    : Response.json({ id: 'job', group_id: null, binding_error: null, phase: 'paused', entries: [] }));
  const view = mountRecovery();
  await expect.poll(() => app.api.fetchApi.mock.calls.some(([, request]) => request.method === 'POST')).toBe(true);
  await expect.poll(() => view.text()).not.toContain('OPERATION_NOT_FOUND');
});
