import { flushPromises, shallowMount } from '@vue/test-utils'
import { expect, it } from 'vitest'
import { createFrontendI18n } from '@/i18n'
import { SingleSelect } from '@/shared/ui'
import NodeFileSelection from './NodeFileSelection.vue'

it('offers only valid select items and clears a chosen file using its own action', async () => {
  const wrapper = shallowMount(NodeFileSelection, {
    props: { field: { id: 'select', kind: 'member', label: 'Choose file', relativeTo: 'folder', default: '',
      disabled: false, value: 'a.fits' }, revision: 0, members: async () => ['a.fits', 'b.fits'] },
    global: { plugins: [createFrontendI18n('en')] },
  })
  await wrapper.get('[aria-expanded]').trigger('click')
  await flushPromises()
  expect(wrapper.getComponent(SingleSelect).props('options')).toEqual([
    { name: 'a.fits', value: 'a.fits' }, { name: 'b.fits', value: 'b.fits' },
  ])
  await wrapper.get('button-stub:last-child').trigger('click')
  expect(wrapper.emitted('select')).toEqual([['']])
})
