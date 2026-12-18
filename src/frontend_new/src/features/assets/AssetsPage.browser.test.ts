import { mount } from '@vue/test-utils'
import { expect, it } from 'vitest'
import { page, userEvent } from 'vitest/browser'
import { createFrontendI18n } from '@/i18n'
import AssetsPage from './AssetsPage.vue'
import '@/styles/index.css'

it('keeps searches and open folders separate for images, sessions and calibration', async () => {
  const wrapper = mount(AssetsPage, {
    attachTo: document.body, global: { plugins: [createFrontendI18n('zh')] },
  })
  const choose = (text: string) => page.getByText(text, { exact: true }).click()
  try {
    await choose('NGC 7000 Ha')
    await expect.element(page.getByText('NGC_7000_Ha_001.fit')).toBeVisible()
    await page.getByPlaceholder('搜索文件名').fill('RGB.tif')
    await expect.element(page.getByText('NGC7000_RGB.tif')).toBeVisible()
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
    await expect.element(page.getByPlaceholder('搜索文件名')).toHaveValue('RGB.tif')
    await page.getByPlaceholder('搜索文件名').fill('')
    await expect.element(page.getByText('NGC_7000_Ha_001.fit')).toBeVisible()
    await choose('拍摄会话')
    await expect.element(page.getByPlaceholder('搜索会话…')).toHaveValue('M 31')
  } finally {
    wrapper.unmount()
  }
})
