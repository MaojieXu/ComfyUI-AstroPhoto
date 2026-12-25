import { mount } from '@vue/test-utils'
import { describe, expect, it, vi } from 'vitest'
import { nextTick } from 'vue'
import type { Field, ViewerActions, ViewProps } from '@/contracts/nodeEditor'
import { createFrontendI18n } from '@/i18n'
import FormItem from '@/shared/components/FormItem.vue'
import NodeInspector from './NodeInspector.vue'

function actions(): ViewerActions {
  return {
    expand: vi.fn(), inspect: vi.fn(), select: vi.fn(), compare: vi.fn(), frame: vi.fn(),
    display: vi.fn(), refresh: vi.fn(), reset: vi.fn(), write: vi.fn(),
  }
}

function parameter(overrides: Partial<Field> & Pick<Field, 'id' | 'label'>): Field {
  return { kind: 'number', default: 0, value: 0, disabled: false, ...overrides }
}

function setup(fields: Field[]) {
  const calls = actions()
  const view: ViewProps = {
    title: 'Test', zh: false, disabled: false, subgraph: false, fields, viewerId: '0',
    state: {
      expanded: false, inspector: true, sources: [], selected: 0, comparison: -1,
      frame: 0, count: 1, mode: 'normal', linked: true, busy: false, status: '', stale: false,
    },
    actions: calls,
  }
  const wrapper = mount(NodeInspector, {
    props: { view, canReset: true, resetLabel: 'Reset all parameters', status: '' },
    global: { plugins: [createFrontendI18n('en')], stubs: { FieldHelp: true, teleport: true } },
  })
  return { wrapper, view, calls }
}

function labels(wrapper: ReturnType<typeof setup>['wrapper']) {
  return wrapper.findAll('.parameters label').map(label => label.text())
}

function advancedToggle(wrapper: ReturnType<typeof setup>['wrapper']) {
  return wrapper.findAll('button').find(button => button.text().includes('Advanced parameters'))
}

describe('NodeInspector', () => {
  it('keeps advanced parameters collapsed by default in source order and preserves reset', async () => {
    const { wrapper, calls } = setup([
      parameter({ id: 'factor', label: 'Factor', value: 3, default: 2 }),
      parameter({ id: 'offset', label: 'Offset', advanced: true, value: .5 }),
      parameter({ id: 'limit', label: 'Limit', advanced: true, value: 4, default: 1 }),
    ])
    const reset = wrapper.findAll('button').find(button => button.text().includes('Reset all parameters'))!
    const toggle = advancedToggle(wrapper)!
    expect(toggle.attributes('aria-expanded')).toBe('false')
    expect(toggle.attributes('aria-controls')).toBeUndefined()
    expect(labels(wrapper)).toEqual(['Factor'])

    await toggle.trigger('click')
    expect(advancedToggle(wrapper)!.attributes('aria-expanded')).toBe('true')
    expect(advancedToggle(wrapper)!.attributes('aria-controls')).toBeTruthy()
    expect(labels(wrapper)).toEqual(['Factor', 'Offset', 'Limit'])

    await reset.trigger('click')
    expect(calls.reset).toHaveBeenCalledOnce()

    await advancedToggle(wrapper)!.trigger('click')
    expect(labels(wrapper)).toEqual(['Factor'])
  })

  it('shows mode-dependent parameters and hides an advanced group with no visible fields', async () => {
    const { wrapper, view } = setup([
      parameter({ id: 'mode', label: 'Mode', kind: 'select', options: ['auto', 'manual'], value: 'auto', default: 'auto' }),
      parameter({ id: 'threshold', label: 'Threshold', visibleWhen: { field: 'mode', values: ['auto'] } }),
      parameter({ id: 'level', label: 'Level' }),
      parameter({ id: 'lower', label: 'Lower bound', advanced: true,
        visibleWhen: { field: 'mode', values: ['manual'] } }),
      parameter({ id: 'upper', label: 'Upper bound', advanced: true, value: 1, default: 1,
        visibleWhen: { field: 'mode', values: ['manual'] } }),
    ])
    expect(labels(wrapper)).toEqual(['Mode', 'Threshold', 'Level'])
    expect(advancedToggle(wrapper)).toBeUndefined()

    const manual = { ...view, fields: view.fields.map(field =>
      field.id === 'mode' ? { ...field, value: 'manual' } : field) }
    await wrapper.setProps({ view: manual })
    await nextTick()
    expect(labels(wrapper)).toEqual(['Mode', 'Level'])
    const toggle = advancedToggle(wrapper)!
    expect(toggle.attributes('aria-expanded')).toBe('false')

    await toggle.trigger('click')
    expect(labels(wrapper)).toEqual(['Mode', 'Level', 'Lower bound', 'Upper bound'])

    const automatic = { ...view, fields: view.fields }
    await wrapper.setProps({ view: automatic })
    await nextTick()
    expect(labels(wrapper)).toEqual(['Mode', 'Threshold', 'Level'])
    expect(advancedToggle(wrapper)).toBeUndefined()
  })

  it('shows short help and expands detailed parameter help with tips', () => {
    const { wrapper } = setup([
      parameter({
        id: 'factor',
        label: 'Factor',
        help: {
          summary: { en: 'Short help', zh: '简短说明' },
          description: { en: 'Detailed help text.', zh: '详细说明。' },
          tips: [{ en: 'Compare the result.', zh: '比较结果。' }],
        },
      }),
    ])

    expect(wrapper.getComponent(FormItem).props('tooltip')).toBe('Short help')
    expect(wrapper.find('.parameter-help summary').text()).toBe('Details')
    expect(wrapper.find('.parameter-help p').text()).toBe('Detailed help text.')
    expect(wrapper.find('.parameter-help li').text()).toBe('Compare the result.')
  })
})

it('groups visible fields, localizes choices and sends original values and scoped resets', async () => {
  const group = { en: 'Correction', zh: '校正' }
  const { wrapper: inspectorWrapper, view, calls } = setup([
    parameter({ id: 'enabled', label: 'Enable', kind: 'toggle', value: true, default: false }),
    parameter({ id: 'method', label: 'Method', kind: 'select', group, segmented: true,
      options: ['a', 'b'], value: 'b', default: 'a', visibleWhen: { field: 'enabled', values: [true] },
      optionLabels: [{ value: 'a', zh: '甲', en: 'A' }, { value: 'b', zh: '乙', en: 'B' }] }),
  ])
  await inspectorWrapper.setProps({ view: { ...view, zh: true } })
  const button = (label: string) => inspectorWrapper.findAll('button').find(item => item.text() === label)
  expect(button('甲')).toBeUndefined()
  await button('校正')!.trigger('click')
  await button('甲')!.trigger('click')
  expect(calls.write).toHaveBeenCalledWith('method', 'a')
  await inspectorWrapper.get('[aria-label="重置校正"]').trigger('click')
  expect(calls.reset).toHaveBeenCalledWith(['method'])
  await inspectorWrapper.setProps({ view: { ...view, fields: [{ ...view.fields[0], value: false }, view.fields[1]] } })
  expect(button('Correction')).toBeUndefined()
})
