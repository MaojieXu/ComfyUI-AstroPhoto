import { mount, flushPromises } from '@vue/test-utils';
import { expect, test, vi } from 'vitest';
import { createFrontendI18n } from '@/i18n';
import { initializeFrontend } from '@/main';
import { SoftwarePage } from '@/features/sidebar/SoftwarePage';
import { checkNodeAvailability, isNodeAvailable } from '@/bundles/nodeAvailability';
import { app } from '../../../../frontend/tests/host';
import { basicNodesBundle } from '../../frontend';
import { refresh, status, toggle, failure } from '../../frontend/api';

const bundles = [basicNodesBundle];
const crop = 'AstroPhotoCrop';
const source = 'AstroPhotoFileSource';
const state = (enabled: boolean) => Response.json({ id: 'basic_nodes', enabled, node_ids: [crop] });

test('the card toggles independently of detail navigation and updates discovery', async () => {
  app.api.fetchApi.mockResolvedValueOnce(state(true));
  await refresh();
  const i18n = createFrontendI18n(bundles);
  i18n.global.locale.value = 'zh';
  const page = mount(SoftwarePage, { props: { bundles, onBack: vi.fn() }, global: { plugins: [i18n] } });
  expect(page.text()).toContain('已启用');
  app.api.fetchApi.mockResolvedValueOnce(state(false));
  await page.get('[role="switch"]').trigger('click');
  await flushPromises();
  expect(page.text()).toContain('已停用');
  expect(app.api.fetchApi).toHaveBeenCalledWith('/astrophoto/v1/software/basic_nodes/enabled',
    expect.objectContaining({ method: 'PUT', body: '{"enabled":false}' }));
  const [check] = await Promise.all(checkNodeAvailability(bundles, undefined, [crop]));
  expect(isNodeAvailable(bundles, { [check.id]: check.value }, crop)).toBe(false);
  expect(isNodeAvailable(bundles, {}, source)).toBe(true);
  await page.get('.ap-software-open').trigger('click');
  expect(page.get('h2').text()).toBe('基础节点');
  expect(page.text()).toContain('节点数量');
});

test('the native catalog filter leaves registered classes alone and busy errors preserve the switch', async () => {
  initializeFrontend(app, bundles);
  const extension = app.registerExtension.mock.calls.find(([item]) => item.name === 'AstroPhoto.Sidebar')![0];
  const definition = { bundle: 'basic_nodes', category: 'AstroPhoto/Basic Nodes/Geometry',
    inputs: [], extra_inputs: [], outputs: [], parameters: [], components: [] };
  app.api.fetchApi.mockResolvedValueOnce(Response.json({
    nodes: [{ mode: 'declared', node_type: crop, definition, zh: definition }],
  }));
  basicNodesBundle.visibility!.invalidate();
  await extension.init();
  const catalog = () => {
    const defs = [{ name: crop }, { name: source }];
    extension.beforeRegisterVueAppNodeDefs(defs);
    return defs.map(item => item.name);
  };
  expect(catalog()).toEqual([source]);
  app.api.fetchApi.mockResolvedValueOnce(state(false));
  await refresh();
  expect(catalog()).toEqual([source]);
  app.api.fetchApi.mockResolvedValueOnce(state(true));
  await toggle(true);
  expect(catalog()).toEqual([crop, source]);
  app.api.fetchApi.mockResolvedValueOnce(Response.json({ error: { code: 'SOFTWARE_BUSY' } }, { status: 409 }));
  await toggle(false);
  expect(failure.value).toMatchObject({ code: 'SOFTWARE_BUSY' });
  expect(status.value?.enabled).toBe(true);
});
