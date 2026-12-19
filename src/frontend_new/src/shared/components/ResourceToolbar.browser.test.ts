import { mount } from '@vue/test-utils'
import { h, ref } from 'vue'
import { expect, it } from 'vitest'
import { page, userEvent } from 'vitest/browser'
import { createFrontendI18n } from '@/i18n'
import ResourceToolbar from './ResourceToolbar.vue'
import ResourceSortMenu from './ResourceSortMenu.vue'
import ResourceFilterTags from './ResourceFilterTags.vue'

it('separates the field and direction controls and restores the defaults when changing fields', async () => {
  const sort = ref<'created' | 'name'>('created')
  const direction = ref<'asc' | 'desc'>('desc')
  const wrapper = mount(ResourceToolbar, {
    attachTo: document.body, props: { query: '', placeholder: 'Search' },
    slots: { sort: () => h(ResourceSortMenu<'created' | 'name'>, {
      fields: ['created','name'] as const, sort: sort.value, direction: direction.value,
      'onUpdate:sort': (value: 'created' | 'name') => { sort.value = value },
      'onUpdate:direction': (value: 'asc' | 'desc') => { direction.value = value },
    }) }, global: { plugins: [createFrontendI18n('en')] },
  })
  async function choose(name: string) {
    await page.getByRole('button', { name: 'Sort', exact: true }).click()
    await page.getByRole('menuitemradio', { name, exact: true }).click()
    await userEvent.keyboard('{Escape}')
  }
  try {
    await choose('Name')
    expect(direction.value).toBe('asc')
    await choose('Z → A')
    expect(direction.value).toBe('desc')
    await choose('A → Z')
    await choose('Date added')
    expect(direction.value).toBe('desc')
  } finally { wrapper.unmount() }
})

it('keeps the first two tags visible and removes the intended hidden value', async () => {
  const removed: string[] = []
  const tags = ['A','B','C'].map(label => ({ label, key: 'type', remove: () => removed.push(label) }))
  const wrapper = mount(ResourceFilterTags, { props: { tags }, global: { plugins: [createFrontendI18n('en')] } })
  try {
    expect(wrapper.text()).toContain('+1')
    await wrapper.get('[aria-expanded]').trigger('click')
    await wrapper.get('[aria-label="Remove filter: C"]').trigger('click')
    expect(removed).toEqual(['C'])
  } finally { wrapper.unmount() }
})
