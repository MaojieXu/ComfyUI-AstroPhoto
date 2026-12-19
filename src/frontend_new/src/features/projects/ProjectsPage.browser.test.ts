import { mount } from '@vue/test-utils'
import { expect, it } from 'vitest'
import { page, userEvent } from 'vitest/browser'
import { createFrontendI18n } from '@/i18n'
import ProjectsPage from './ProjectsPage.vue'
import '@/styles/index.css'

it('keeps sample projects separate from node actions and preserves expansion across search and sort', async () => {
  const wrapper = mount(ProjectsPage, {
    attachTo: document.body, global: { plugins: [createFrontendI18n('en')] },
  })
  try {
    await expect.element(page.getByText('Preview · sample data')).toBeVisible()
    await expect.element(page.getByText('NGC 7000 Ha')).toBeVisible()
    expect(wrapper.find('[role="treeitem"] button').exists()).toBe(false)
    const search = page.getByPlaceholder('Search projects…')
    await search.fill('m 31')
    await expect.element(page.getByText('M 31')).toBeVisible()
    await expect.poll(() => wrapper.findAll('[role="treeitem"]').length).toBe(1)
    await search.fill('absent')
    await expect.element(page.getByRole('status')).toBeVisible()
    await search.fill('')
    await expect.element(page.getByText('NGC 7000 Ha')).toBeVisible()
    await page.getByRole('button', { name: 'Sort' }).click()
    await page.getByText('Name', { exact: true }).click()
    await userEvent.keyboard('{Escape}')
    await expect.poll(() => wrapper.find('[role="treeitem"]').text()).toBe('M 31')
    await expect.element(page.getByText('NGC 7000 Ha')).toBeVisible()
  } finally {
    wrapper.unmount()
  }
})
