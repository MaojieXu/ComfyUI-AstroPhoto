import { mount } from '@vue/test-utils'
import { h } from 'vue'
import { describe, expect, it } from 'vitest'
import FormItem from './FormItem.vue'

describe('FormItem', () => {
  it('links the control to its label and replaces the hint with a validation error', async () => {
    const wrapper = mount(FormItem, {
      props: { id: 'name', label: 'Name', hint: 'Enter a name', required: true },
      slots: { default: ({ control }) => h('input', control) },
    })
    const input = wrapper.get('input')
    expect(wrapper.get('label').attributes('for')).toBe(input.attributes('id'))
    expect(input.attributes('aria-required')).toBe('true')
    const selector = '#' + input.attributes('aria-describedby')
    expect(wrapper.get(selector).text()).toBe('Enter a name')
    await wrapper.setProps({ error: 'Name required' })
    expect(input.attributes('aria-invalid')).toBe('true')
    expect(wrapper.get(selector).text()).toBe('Name required')
    await wrapper.setProps({ error: '', hint: '' })
    expect(input.attributes('aria-describedby')).toBeUndefined()
    expect(input.attributes('aria-invalid')).toBeUndefined()
  })
})
