import { mount } from '@vue/test-utils'
import { expect, it } from 'vitest'
import { page } from 'vitest/browser'
import { useRuntimeStatus } from '@/runtime/composables/useRuntimeStatus'
import { useRuntimeSync } from '@/runtime/composables/useRuntimeSync'
import { readyStatus } from '../../../tests/support/runtimeFixtures'
import { createFrontendI18n } from '@/i18n'
import AssetsPage from './AssetsPage.vue'
import '@/styles/index.css'

it('explains unavailable storage and disables asset search', async () => {
  const owner = useRuntimeStatus(async () => Response.json(readyStatus()))
  const sync = useRuntimeSync(undefined, owner)
  await owner.refresh()
  const wrapper = mount(AssetsPage, {
    attachTo: document.body, props: { owner, sync }, global: { plugins: [createFrontendI18n('zh')] },
  })
  try {
    await expect.element(page.getByText('当前存储实例暂不可使用素材库。')).toBeVisible()
    expect(wrapper.get('input').attributes('disabled')).toBeDefined()
  } finally {
    wrapper.unmount()
    sync.dispose()
  }
})
