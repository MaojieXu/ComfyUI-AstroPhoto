import { mount } from '@vue/test-utils';
import { expect, test, vi } from 'vitest';
import { reactive } from 'vue';
import ProjectAssetPicker from '../../src/features/assets/projects/ProjectAssetPicker.vue';
import CatalogDetails from '../../src/features/assets/CatalogDetails.vue';
import AdvancedFilters from '../../src/features/assets/AdvancedFilters.vue';
import { createFrontendI18n } from '../../src/i18n';
import { app } from '../host';

const prefix = '/astrophoto/v1';
const workspace = {
  id: '33333333-3333-4333-8333-333333333333', revision: 1, is_default: true, enabled: true,
  name: 'Default', root_path: 'C:/test/workspace', status: 'online', free_bytes: 10000,
};
const storage = {
  status: 'ready', data_root: { path: 'C:/test', source: 'env' }, database: { assets: 'ready' },
  settings_revision: 1, default_workspace_id: workspace.id, workspaces: [workspace],
  cache: { path: 'C:/test/cache', status: 'online', max_size_gb: 5, used_bytes: 0 },
  capabilities: { write: true, import: true }, operations: [], pending_deletion_cleanup: 0,
};
const facet = (id: string, name: string) => ({
  id, name, asset_type: 'image_result', equipment_train_id: null, filter_id: null,
  equipment_snapshot: null, filter_snapshot: null, filter_state: 'none', extensions: [], workspace_ids: [],
});

test('a selection removed by another client is dropped from the picker', async () => {
  let rows = [facet('alpha', 'Alpha'), facet('beta', 'Beta')];
  app.api.fetchApi.mockImplementation(async (path: string) => {
    if (path.startsWith(prefix + '/catalog/assets')) return Response.json({ items: rows, next: null });
    if (path === prefix + '/storage') return Response.json(storage);
    return Response.json({});
  });
  const wrapper = mount(ProjectAssetPicker, {
    props: { projectName: 'Project', parentId: null, parentPath: '/', alreadyAdded: new Set<string>(), busy: false, refreshToken: 0 },
    global: { plugins: [createFrontendI18n()] },
  });
  try {
    await expect.poll(() => wrapper.findAll('.ap-project-choices label').length).toBe(2);
    await wrapper.findAll('[data-slot="checkbox"]')[0].trigger('click');
    await expect.poll(() => wrapper.text()).toContain('Add (1)');
    rows = [facet('beta', 'Beta')];
    await wrapper.setProps({ refreshToken: 1 });
    await expect.poll(() => wrapper.findAll('.ap-project-choices label').length).toBe(1);
    await expect.poll(() => wrapper.text()).toContain('Add (0)');
  } finally {
    wrapper.unmount();
  }
});

test('project asset details report unknown availability instead of offline', async () => {
  app.api.fetchApi.mockImplementation(async (path: string) => {
    if (path === prefix + '/catalog/image_result/result') return Response.json({
      id: 'result', name: 'Result', revision: 1, asset_type: 'image_result',
    });
    if (path === prefix + '/storage') return Response.json(storage);
    return Response.json({});
  });
  const wrapper = mount(CatalogDetails, {
    props: { asset: { id: 'result', catalog_resource: 'image_result', attributes: { role: 'processed' } } },
    global: { plugins: [createFrontendI18n()] },
  });
  try {
    await expect.poll(() => wrapper.text()).toContain('Availability');
    expect(wrapper.text()).toContain('Unknown');
    expect(wrapper.text()).not.toContain('Offline');
  } finally {
    wrapper.unmount();
  }
});

test('clearing advanced filters wins over an in-flight query', async () => {
  let finish: ((value: Response) => void) | undefined;
  app.api.fetchApi.mockImplementation(async (path: string) => {
    if (path.startsWith(prefix + '/catalog/projects')) return Response.json({ items: [], next: null });
    if (path.startsWith(prefix + '/equipment')) return Response.json({ items: [], next: null });
    if (path.startsWith(prefix + '/catalog/assets?')) return new Promise<Response>(resolve => { finish = resolve; });
    return Response.json({});
  });
  const state = reactive({ project: '', camera: '', values: { exposure_seconds: '30' as string | number }, unknown: [] as string[] });
  const wrapper = mount(AdvancedFilters, { props: { state }, global: { plugins: [createFrontendI18n()] } });
  try {
    await wrapper.findAll('button').find(button => button.text() === 'Apply filters')!.trigger('click');
    await vi.waitFor(() => expect(finish).toBeDefined());
    await wrapper.vm.clear();
    finish!(Response.json({ items: [{ id: 'late' }], next: null }));
    await new Promise(resolve => setTimeout(resolve, 30));
    expect(wrapper.emitted('result')).toEqual([[null, null]]);
  } finally {
    wrapper.unmount();
  }
});
