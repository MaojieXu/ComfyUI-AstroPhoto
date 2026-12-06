import { mount } from '@vue/test-utils';
import { expect, test, vi } from 'vitest';
import DataRootSection from '../../src/features/storage/DataRootSection.vue';
import { createFrontendI18n } from '../../src/i18n';
import { app } from '../host';
import type { Storage } from '../../src/api/storage';

const storage: Storage = {
  status: 'ready',
  data_root: { path: 'C:/data', source: 'default' },
  database: { assets: 'ready' },
  pending_deletion_cleanup: 0,
  settings_revision: 1,
  default_workspace_id: 'workspace',
  workspaces: [],
  cache: { path: 'C:/data/cache', status: 'online', max_size_gb: 20, used_bytes: 0 },
  capabilities: { write: true, import: true },
  operations: [],
};

test('checks a target and starts an in-app data root move', async () => {
  const addresses: string[] = [];
  app.api.fetchApi.mockImplementation(async (path: string) => {
    addresses.push(path);
    if (path.endsWith('/storage/native-picker')) return Response.json({ status: 'selected', path: 'D:/moved' });
    if (path.endsWith('/storage/data-root/preflight')) return Response.json({
      source: 'C:/data', target: 'D:/moved', copy_bytes: 1024 ** 3, free_bytes: 5 * 1024 ** 3,
      files: 12, external_workspaces: ['E:/archive'],
    });
    if (path.endsWith('/storage/data-root/move')) return Response.json({ status: 'relocating' }, { status: 202 });
    return Response.json({ error: { code: 'UNEXPECTED_PATH' } }, { status: 404 });
  });
  app.extensionManager.dialog.confirm.mockResolvedValueOnce(true);
  const wrapper = mount(DataRootSection, {
    attachTo: document.body,
    props: { storage },
    global: { plugins: [createFrontendI18n()] },
  });
  try {
    await wrapper.get('.ap-data-root .ap-storage-actions button').trigger('click');
    await expect.poll(() => (wrapper.get('input').element as HTMLInputElement).value).toBe('D:/moved');
    const check = [...wrapper.findAll('button')].find(button => button.text() === 'Check target')!;
    await check.trigger('click');
    await expect.poll(() => wrapper.text()).toContain('Target checked');
    expect(wrapper.text()).toContain('E:/archive');
    expect(wrapper.text()).toContain('12 files');
    const start = [...wrapper.findAll('button')].find(button => button.text() === 'Start move')!;
    await start.trigger('click');
    await expect.poll(() => addresses.some(path => path.endsWith('/storage/data-root/move'))).toBe(true);
    expect(app.extensionManager.dialog.confirm).toHaveBeenCalledOnce();
    expect(app.extensionManager.dialog.confirm).toHaveBeenCalledOnce();
  } finally {
    wrapper.unmount();
  }
});

test('shows blocking tasks instead of starting a move', async () => {
  app.api.fetchApi.mockImplementation(async (path: string) => {
    if (path.endsWith('/storage/native-picker')) return Response.json({ status: 'selected', path: 'D:/busy' });
    if (path.endsWith('/storage/data-root/preflight')) return Response.json({
      error: { code: 'STORAGE_BUSY', details: { active_operations: [
        { id: 'operation-1', kind: 'migration', phase: 'copying' },
      ] } },
    }, { status: 423 });
    return Response.json({});
  });
  const wrapper = mount(DataRootSection, {
    attachTo: document.body,
    props: { storage },
    global: { plugins: [createFrontendI18n()] },
  });
  try {
    await wrapper.get('.ap-data-root .ap-storage-actions button').trigger('click');
    await expect.poll(() => (wrapper.get('input').element as HTMLInputElement).value).toBe('D:/busy');
    const check = [...wrapper.findAll('button')].find(button => button.text() === 'Check target')!;
    await check.trigger('click');
    await expect.poll(() => app.extensionManager.toast.error.mock.calls.length).toBe(1);
    const [, notice] = app.extensionManager.toast.error.mock.calls.at(-1)!;
    notice.action.onClick();
    const [options] = app.extensionManager.dialog.showExtensionDialog.mock.calls.at(-1)!;
    const details = mount(options.component);
    expect(details.text()).toContain('operation-1');
    expect(details.text()).toContain('copying');
    details.unmount();
    const start = [...wrapper.findAll('button')].find(button => button.text() === 'Start move')!;
    expect(start.attributes('disabled')).toBeDefined();
  } finally {
    wrapper.unmount();
  }
});


test('an unavailable folder picker keeps the manual target form and hint', async () => {
  const bodies: Record<string, unknown>[] = [];
  app.api.fetchApi.mockImplementation(async (path: string, request: RequestInit) => {
    if (path.endsWith('/storage/native-picker')) return Response.json({ status: 'unavailable', path: null });
    if (path.endsWith('/storage/data-root/preflight')) {
      bodies.push(JSON.parse(String(request.body)));
      return Response.json({
        source: 'C:/data', target: 'D:/manual', copy_bytes: 1024, free_bytes: 4096, files: 1, external_workspaces: [],
      });
    }
    return Response.json({ error: { code: 'UNEXPECTED_PATH' } }, { status: 404 });
  });
  const wrapper = mount(DataRootSection, {
    attachTo: document.body,
    props: { storage },
    global: { plugins: [createFrontendI18n()] },
  });
  try {
    await wrapper.get('.ap-data-root .ap-storage-actions button').trigger('click');
    await expect.poll(() => wrapper.text()).toContain('Could not open the folder picker. Enter the target path manually.');
    const input = wrapper.get('input');
    expect(input.exists()).toBe(true);
    await input.setValue('D:/manual');
    const check = [...wrapper.findAll('button')].find(button => button.text() === 'Check target')!;
    await check.trigger('click');
    await expect.poll(() => wrapper.text()).toContain('Target checked');
    expect(bodies).toEqual([{ target_path: 'D:/manual' }]);
  } finally {
    wrapper.unmount();
  }
});


test('a precheck for a previous target never enables the move', async () => {
  let finish: ((value: Response) => void) | undefined;
  app.api.fetchApi.mockImplementation(async (path: string) => {
    if (path.endsWith('/storage/native-picker')) return Response.json({ status: 'selected', path: 'D:/first' });
    if (path.endsWith('/storage/data-root/preflight')) {
      return new Promise<Response>(resolve => { finish = resolve; });
    }
    return Response.json({ error: { code: 'UNEXPECTED_PATH' } }, { status: 404 });
  });
  const wrapper = mount(DataRootSection, {
    attachTo: document.body,
    props: { storage },
    global: { plugins: [createFrontendI18n()] },
  });
  try {
    await wrapper.get('.ap-data-root .ap-storage-actions button').trigger('click');
    await expect.poll(() => (wrapper.get('input').element as HTMLInputElement).value).toBe('D:/first');
    const check = [...wrapper.findAll('button')].find(button => button.text() === 'Check target')!;
    await check.trigger('click');
    await wrapper.get('input').setValue('D:/second');
    finish!(Response.json({
      source: 'C:/data', target: 'D:/first', copy_bytes: 1024, free_bytes: 4096, files: 1, external_workspaces: [],
    }));
    await new Promise(resolve => setTimeout(resolve, 20));
    await wrapper.vm.$nextTick();
    expect(wrapper.text()).not.toContain('Target checked');
    const start = [...wrapper.findAll('button')].find(button => button.text() === 'Start move')!;
    expect(start.attributes('disabled')).toBeDefined();
  } finally {
    wrapper.unmount();
  }
});
