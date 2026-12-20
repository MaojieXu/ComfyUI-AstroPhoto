import { mount } from '@vue/test-utils'
import { expect, it } from 'vitest'
import { page } from 'vitest/browser'
import { computed } from 'vue'
import { createFrontendI18n } from '@/i18n'
import AssetsPage from './AssetsPage.vue'
import type { Owner, Sync } from './model/types'
import '@/styles/index.css'

function unavailableAssetRuntime() {
  const owner = {
    state: computed(() => ({ phase: 'ready', snapshot: {
      status: 'ready', runtime_id: 'test-runtime', storage: { status: 'ready', instance_id: 'test-store' },
      mcp: { status: 'stopped' }, capabilities: {},
    } })),
    offline: computed(() => false),
    availableStorageTarget: () => undefined,
    client: {},
  } as unknown as Owner
  const sync = {
    checkIdentity() {}, invalidateScope() {},
    observe() {
      const state = computed(() => ({ phase: 'unavailable' }))
      return { state, setVisible() {}, refresh() {}, accept() {}, dispose() {} }
    },
  } as unknown as Sync
  return { owner, sync }
}

it('never falls back to sample data when organization capabilities are unavailable', async () => {
  const { owner, sync } = unavailableAssetRuntime()
  const wrapper = mount(AssetsPage, {
    attachTo: document.body, props: { owner, sync }, global: { plugins: [createFrontendI18n('zh')] },
  })
  try {
    await expect.element(page.getByText('当前存储实例暂不可使用素材库。')).toBeVisible()
    await expect.poll(() => page.getByText('NGC_7000_Ha_001.fit', { exact: true }).elements().length).toBe(0)
    expect(wrapper.text()).not.toContain('拍摄会话')
    expect(wrapper.text()).not.toContain('校准库')
    expect(wrapper.find('[role="radiogroup"]').exists()).toBe(false)
    await expect.element(page.getByText('当前存储实例暂不可使用素材库。')).toBeVisible()
  } finally {
    wrapper.unmount()
  }
})
