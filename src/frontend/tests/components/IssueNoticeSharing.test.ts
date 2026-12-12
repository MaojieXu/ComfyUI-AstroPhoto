import { mount } from '@vue/test-utils';
import { expect, test, vi } from 'vitest';
import { defineComponent, h, ref } from 'vue';
import { useIssueNotice } from '../../src/shared/IssueNotice';
import { createFrontendI18n } from '../../src/i18n';
import { app } from '../host';

function node(message: ReturnType<typeof ref<string>>) {
  return defineComponent(() => {
    useIssueNotice(() => message.value ? { title: message.value, code: 'STORAGE_NOT_OPEN', retry: () => {} } : undefined);
    return () => null;
  });
}

test('identical notices from several nodes share one host toast', async () => {
  app.extensionManager.toast.error.mockClear();
  app.extensionManager.toast.error.mockReturnValue(11);
  const first = ref('Storage is not open.');
  const second = ref('Storage is not open.');
  const First = node(first);
  const Second = node(second);
  const wrapper = mount(defineComponent(() => () => h('div', [h(First), h(Second)])), {
    global: { plugins: [createFrontendI18n()] },
  });
  try {
    await expect.poll(() => app.extensionManager.toast.error.mock.calls.length).toBe(1);
    first.value = '';
    await new Promise(resolve => setTimeout(resolve, 0));
    expect(app.extensionManager.toast.dismiss).not.toHaveBeenCalled();
    second.value = '';
    await new Promise(resolve => setTimeout(resolve, 0));
    expect(app.extensionManager.toast.dismiss).toHaveBeenCalledTimes(1);
  } finally {
    wrapper.unmount();
  }
});

test('a persistent notice updates its action language even when its title is unchanged', async () => {
  const i18n = createFrontendI18n();
  app.extensionManager.toast.error.mockReturnValueOnce(12).mockReturnValue(13);
  const wrapper = mount(node(ref('AstroPhoto')), { global: { plugins: [i18n] } });
  try {
    await expect.poll(() => app.extensionManager.toast.error.mock.calls.at(-1)?.[1].action?.label).toBe('Diagnostics');
    i18n.global.locale.value = 'zh';
    await expect.poll(() => app.extensionManager.toast.error.mock.calls.at(-1)?.[1].action?.label).toBe('诊断详情');
    expect(app.extensionManager.toast.dismiss).toHaveBeenCalledWith(12);
  } finally { wrapper.unmount(); }
});
