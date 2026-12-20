import { mount } from '@vue/test-utils'
import { expect, it } from 'vitest'
import { createFrontendI18n } from '@/i18n'
import { Menu } from '@/shared/ui'
import FilterDropdown from './FilterDropdown.vue'

it('emits one immutable change per action and restores all when the last filter is cleared', async () => {
  const all = Object.freeze({ camera: true, filter: true })
  const wrapper = mount(FilterDropdown, {
    props: { modelValue: all },
    global: { plugins: [createFrontendI18n('en')] },
  })
  const select = async (label: string) => {
    const items = wrapper.getComponent(Menu).props('items')!
    const item = items.find(entry => entry.label === label)!
    await item.command!({ originalEvent: new Event('click'), item })
    const next = wrapper.emitted<[Record<string, boolean>]>('update:modelValue')!.at(-1)![0]
    await wrapper.setProps({ modelValue: Object.freeze(next) })
  }
  await select('camera')
  await select('camera')
  await select('filter')
  await select('All')
  expect(wrapper.emitted('update:modelValue')).toEqual([
    [{ camera: true, filter: false }], [all], [{ camera: false, filter: true }], [all],
  ])
  expect(all).toEqual({ camera: true, filter: true })
})
