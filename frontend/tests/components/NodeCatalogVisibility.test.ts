import { mount } from '@vue/test-utils';
import { expect, test, vi } from 'vitest';
import { nextTick } from 'vue';
import { NodeCatalogView } from '../../src/features/nodes/NodeCatalogView';
import { createFrontendI18n } from '../../src/i18n';
import { ApiError } from '../../src/api/client';
import type { FrontendBundle } from '../../src/bundles/types';
import { app, settings } from '../host';

vi.mock('../../src/features/nodes/api', () => ({
  fetchNodes: async () => ({ partial: false, nodes: [
    { id: 'AstroPhotoSirilAutoStretch', title: 'Auto Stretch', category: 'AstroPhoto/Siril', aliases: [], inputs: [], outputs: [] },
    { id: 'AstroPhotoFileSource', title: 'File Source', category: 'AstroPhoto/Data Input', aliases: [], inputs: [], outputs: [] },
  ] }),
}));

test('software availability filters search and bookmarks and restores them after reactivation', async () => {
  settings.set('Comfy.NodeLibrary.Bookmarks.V2', ['AstroPhotoSirilAutoStretch']);
  let enabled = true;
  let fail = false;
  const bundle = { id: 'siril', nodeAvailability: {
    owns: (id: string) => id.startsWith('AstroPhotoSiril'),
    available: async () => { if (fail) throw new ApiError('network'); return enabled; },
  } } as FrontendBundle;
  const wrapper = mount(NodeCatalogView, { props: { active: true, bundles: [bundle], onRefreshReady: () => {} },
    global: { plugins: [createFrontendI18n()] } });
  await vi.waitFor(() => expect(wrapper.text()).toContain('Auto Stretch'));
  enabled = false;
  await wrapper.setProps({ active: false });
  await wrapper.setProps({ active: true });
  await vi.waitFor(() => expect(wrapper.text()).not.toContain('Auto Stretch'));
  expect(settings.get('Comfy.NodeLibrary.Bookmarks.V2')).toEqual(['AstroPhotoSirilAutoStretch']);
  expect(wrapper.text()).toContain('Data Input');
  fail = true;
  await wrapper.setProps({ active: false });
  await wrapper.setProps({ active: true });
  await vi.waitFor(() => expect(app.extensionManager.toast.error).toHaveBeenCalledWith(expect.stringContaining('Could not check software status'), expect.anything()));
  expect(wrapper.text()).not.toContain('Auto Stretch');
  fail = false;
  enabled = true;
  await wrapper.setProps({ active: false });
  await wrapper.setProps({ active: true });
  await nextTick();
  await vi.waitFor(() => expect(wrapper.text()).toContain('Auto Stretch'));
  expect(wrapper.text()).not.toContain('Could not check software status');
  wrapper.unmount();
});
