import { mount } from '@vue/test-utils'
import { expect, it } from 'vitest'
import { page, userEvent } from 'vitest/browser'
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

it('keeps real asset data separate from the session and calibration previews', async () => {
  const { owner, sync } = unavailableAssetRuntime()
  const wrapper = mount(AssetsPage, {
    attachTo: document.body, props: { owner, sync }, global: { plugins: [createFrontendI18n('zh')] },
  })
  const choose = (text: string) => page.getByText(text, { exact: true }).click()
  try {
    await expect.element(page.getByText('当前存储实例暂不可使用素材库。')).toBeVisible()
    await expect.poll(() => page.getByText('NGC_7000_Ha_001.fit', { exact: true }).elements().length).toBe(0)
    await choose('拍摄会话')
    await expect.element(page.getByText('10-03 · NGC 7000')).toBeVisible()
    await page.getByPlaceholder('搜索会话…').fill('M 31')
    await expect.element(page.getByText('10-02 · M 31')).toBeVisible()
    await choose('校准库')
    await expect.element(page.getByText(/MasterDark_300s/)).toBeVisible()
    await page.getByRole('button', { name: '相机' }).click()
    await page.getByRole('menu').getByText('ASI6200MC').click()
    await userEvent.keyboard('{Escape}')
    await expect.element(page.getByText('偏置 Bias')).toBeVisible()
    await expect.poll(() => page.getByText('暗场 Dark', { exact: true }).elements().length).toBe(0)
    await choose('素材库')
    await expect.element(page.getByText('当前存储实例暂不可使用素材库。')).toBeVisible()
    await choose('拍摄会话')
    await expect.element(page.getByPlaceholder('搜索会话…')).toHaveValue('M 31')
  } finally {
    wrapper.unmount()
  }
})
