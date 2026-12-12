import { mount } from '@vue/test-utils';
import { expect, test } from 'vitest';
import ProjectSubframes from '../../src/features/assets/ProjectSubframes.vue';
import { createFrontendI18n } from '../../src/i18n';
import { app } from '../host';
import { startWorkflowCache, workflowCache } from '../../src/host/workflowCache';

const frame = (id: string) => ({ id, file_name: `${id}.fit`, file_path: `C:/frames/${id}.fit`, size_bytes: 4 });

test('a library change discards pending subframe pages and reloads the list', async () => {
  startWorkflowCache(app);
  const cache = workflowCache(app)!;
  cache.setStorageReady(true);
  let first = { items: [frame('one')], total: 1, next: 'cursor-1' };
  let releaseStale: (() => void) | undefined;
  app.api.fetchApi.mockImplementation(async (path: string) => {
    if (path.includes('after=cursor-1')) {
      return new Promise<Response>(resolve => { releaseStale = () => resolve(Response.json({ items: [frame('stale')], total: 2, next: null })); });
    }
    return Response.json(first);
  });
  const wrapper = mount(ProjectSubframes, { props: { collectionId: 'group' }, global: { plugins: [createFrontendI18n()] } });
  try {
    await expect.poll(() => wrapper.text()).toContain('one.fit');
    await wrapper.findAll('button').find(button => button.text() === 'Load more')!.trigger('click');
    await expect.poll(() => releaseStale).toBeDefined();
    first = { items: [frame('fresh')], total: 1, next: null };
    app.api.dispatchEvent(new Event('astrophoto.library_changed'));
    await expect.poll(() => wrapper.text()).toContain('fresh.fit');
    releaseStale!();
    await new Promise(resolve => setTimeout(resolve, 30));
    expect(wrapper.text()).not.toContain('stale.fit');
    expect(wrapper.text()).not.toContain('one.fit');
    expect(wrapper.emitted('count')?.at(-1)).toEqual([1]);
  } finally {
    wrapper.unmount();
    cache.setStorageReady(false);
  }
});
