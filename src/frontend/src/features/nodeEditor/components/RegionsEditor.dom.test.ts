import { mount, type VueWrapper } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { nextTick } from 'vue'
import type {
  Field, Picture, RegionReport, Size, ViewerActions, ViewState,
} from '@/contracts/nodeEditor'
import { createFrontendI18n } from '@/i18n'
import NodeView from '../NodeView.vue'
import { autoGrid, REGION_SIDE, type Region } from '../model/regions'
import ParameterControl from './ParameterControl.vue'
import RegionsEditor from './RegionsEditor.vue'

const mounted: VueWrapper[] = []
afterEach(() => {
  for (const wrapper of mounted.splice(0)) wrapper.unmount()
  document.body.replaceChildren()
})

function field(value: unknown, overrides: Partial<Field> = {}): Field {
  return {
    id: 'regions', label: 'Regions', kind: 'regions',
    regions: { grid: 'grid_size', defaultSize: [32, 32],
      overrides: { method: 'pixel_method', sigma_low: 'sigma_low', sigma_high: 'sigma_high', iterations: 'pixel_iterations' },
      indicators: ['pixel_channel_mode', 'quality_channel_mode', 'model_channel_mode'] },
    default: null, value, disabled: false, ...overrides,
  }
}

function controls(gridSize = 12): Field[] {
  return [
    { id: 'grid_size', label: 'Grid size', kind: 'number', default: 12, value: gridSize, disabled: false },
    { id: 'pixel_method', label: 'Pixel method', kind: 'select', default: 'sigma', value: 'sigma',
      options: ['none', 'mad', 'sigma', 'percentile'], disabled: false },
    { id: 'sigma_low', label: 'Sigma low', kind: 'number', default: 3, value: 1.5,
      min: 0.1, max: 10, step: 0.1, disabled: false },
    { id: 'sigma_high', label: 'Sigma high', kind: 'number', default: 3, value: 2.5,
      min: 0.1, max: 10, step: 0.1, disabled: false },
    { id: 'pixel_iterations', label: 'Iterations', kind: 'number', default: 3, value: 4,
      min: 0, max: 10, step: 1, disabled: false },
  ]
}

function channelModeFields(): Field[] {
  return [
    { id: 'pixel_channel_mode', label: 'Pixel mode', kind: 'select', default: 'linked',
      value: 'linked', options: ['linked', 'independent'], disabled: false },
    { id: 'quality_channel_mode', label: 'Quality mode', kind: 'select', default: 'linked',
      value: 'independent', options: ['linked', 'independent'], disabled: false },
    { id: 'model_channel_mode', label: 'Model mode', kind: 'select', default: 'linked',
      value: 'linked', options: ['linked', 'independent'], disabled: false },
  ]
}

function report(overrides: Partial<RegionReport> = {}): RegionReport {
  return {
    index: 0,
    total: 25,
    valid: [24],
    levels: [1.25],
    dispersion: [0.5],
    residual_sigma: [null],
    accepted: [true],
    reason: 'accepted',
    ...overrides,
  }
}

function picture(size: Size = [100, 100]): Picture {
  return {
    channels: 1, pixelBytes: new Uint8Array(size[0] * size[1]),
    width: size[0], height: size[1], original: size, generation: 1, formal: false, independent: false,
  }
}

function setup(editorOptions: {
  value: unknown
  selected?: number
  size?: Size
  fields?: Field[]
  fieldsOnly?: boolean
  reports?: RegionReport[]
  zh?: boolean
  ratioLocked?: boolean
  defaultSize?: Size
}) {
  const write = vi.fn()
  const focusRegion = vi.fn()
  const regionField = field(editorOptions.value)
  const wrapper = mount(RegionsEditor, {
    attachTo: document.body,
    global: { plugins: [createFrontendI18n('en')] },
    props: {
      field: regionField,
      picture: picture(editorOptions.size),
      zoom: 1,
      zh: editorOptions.zh ?? false,
      write,
      fieldsOnly: editorOptions.fieldsOnly,
      fields: editorOptions.fields ?? controls(),
      selected: editorOptions.selected ?? -1,
      focusRegion,
      reports: editorOptions.reports,
      ratioLocked: editorOptions.ratioLocked,
      defaultSize: editorOptions.defaultSize,
    },
  })
  mounted.push(wrapper)
  return { wrapper, write, focusRegion, regionField }
}

function button(wrapper: VueWrapper, text: string) {
  const found = wrapper.findAll('button').find(item => item.text().trim() === text)
  expect(found, `button ${text}`).toBeTruthy()
  return found!
}

function mapCanvas(wrapper: VueWrapper, size: Size = [100, 100]) {
  const canvas = wrapper.get('svg').element as SVGSVGElement
  vi.spyOn(canvas, 'getBoundingClientRect').mockReturnValue({
    x: 0, y: 0, left: 0, top: 0, right: size[0], bottom: size[1],
    width: size[0], height: size[1], toJSON: () => ({}),
  })
  return canvas
}

function pointer(
  target: Element,
  type: string,
  clientX: number,
  clientY: number,
  modifiers: { shiftKey?: boolean; ctrlKey?: boolean; pointerId?: number } = {},
) {
  const event = new MouseEvent(type, {
    bubbles: true,
    cancelable: true,
    clientX,
    clientY,
    button: 0,
    buttons: type === 'pointerup' ? 0 : 1,
    shiftKey: modifiers.shiftKey ?? false,
    ctrlKey: modifiers.ctrlKey ?? false,
  })
  Object.defineProperty(event, 'pointerId', { value: modifiers.pointerId ?? 7 })
  target.dispatchEvent(event)
}

function actions(write = vi.fn()): ViewerActions {
  return {
    expand() {}, inspect() {}, select() {}, compare() {}, frame: vi.fn(),
    display() {}, refresh() {}, reset() {}, write,
  }
}

function statisticsImage(size: Size = [100, 100], reports?: RegionReport[]): Picture {
  return {
    ...picture(size),
    reports,
  }
}

function expectedWrites(write: ReturnType<typeof vi.fn>) {
  return write.mock.calls.map(([, value]) => value as Region[])
}

describe('RegionsEditor', () => {
  it('resolves alternate names and draws directly with a selected region', async () => {
    const value = [{ x: 2, y: 3, width: 9, height: 7 }]
    const { wrapper, write } = setup({ value, selected: 0, fieldsOnly: true })
    await wrapper.setProps({
      field: field(value, { regions: { grid: null, defaultSize: [8, 8], overrides: { threshold: 'limit' }, indicators: [] } }),
      fields: [{ ...controls()[2], id: 'limit' }],
    })
    expect(wrapper.findAllComponents(ParameterControl)).toHaveLength(1)
    wrapper.getComponent(ParameterControl).props('write')('limit', 2)
    expect(write).toHaveBeenCalledExactlyOnceWith('regions', [{ ...value[0], override: { threshold: 2 } }])
    await wrapper.setProps({ fieldsOnly: false })
    const canvas = mapCanvas(wrapper)
    pointer(canvas, 'pointerdown', 80, 80)
    pointer(canvas, 'pointerup', 95, 99)
    expect(wrapper.emitted('select')).toEqual([[1]])
    expect(write).toHaveBeenLastCalledWith('regions', [...value, { x: 80, y: 80, width: 15, height: 19 }])
  })

  it('materializes the automatic grid for a 32 by 32 image', async () => {
    const { wrapper } = setup({ value: null, size: [32, 32] })
    const boxes = wrapper.findAll('.region-box')
    expect(boxes).toHaveLength(144)
    expect(boxes[0].attributes()).toMatchObject({ x: '0', y: '0', width: '2', height: '2' })
    expect(boxes.at(-1)!.attributes()).toMatchObject({ x: '30', y: '30', width: '2', height: '2' })
    expect(wrapper.find('.regions-panel').exists()).toBe(false)

    const panel = setup({ value: null, size: [32, 32], fields: controls(), fieldsOnly: true })
    expect(panel.wrapper.find('svg').exists()).toBe(false)
    expect(panel.wrapper.find('.region-list').exists()).toBe(false)
    expect(panel.wrapper.find('.regions-toolbar').exists()).toBe(false)
    await panel.wrapper.get('.regions-panel .group-heading button').trigger('click')
    await button(panel.wrapper, 'Generate grid').trigger('click')
    expect(panel.write).toHaveBeenCalledOnce()
    const [id, value] = panel.write.mock.calls[0] as [string, Region[]]
    expect(id).toBe('regions')
    expect(value).toHaveLength(144)
    expect(value[0]).toEqual({ x: 0, y: 0, width: 2, height: 2 })
    expect(value.at(-1)).toEqual({ x: 30, y: 30, width: 2, height: 2 })
    expect(new Set(value.map(({ x, y }) => `${x},${y}`)).size).toBe(144)
  })

  it('creates only the first manual region over the automatic grid preview', () => {
    const { wrapper, write } = setup({ value: null, fields: controls(4) })
    const canvas = mapCanvas(wrapper)
    const previewBox = wrapper.get('.region-box').element
    pointer(previewBox, 'pointerdown', 10, 20)
    pointer(canvas, 'pointermove', 50, 60)
    pointer(canvas, 'pointerup', 50, 60)
    expect(write).toHaveBeenCalledExactlyOnceWith('regions', [
      { x: 10, y: 20, width: 40, height: 40 },
    ])
  })

  it('preserves an explicitly generated grid when adding a manual region', () => {
    const grid = autoGrid([100, 100], 4)
    const { wrapper, write } = setup({ value: grid })
    const canvas = mapCanvas(wrapper)
    pointer(canvas, 'pointerdown', 10, 20)
    pointer(canvas, 'pointermove', 50, 60)
    pointer(canvas, 'pointerup', 50, 60)
    const [, value] = write.mock.calls[0] as [string, Region[]]
    expect(value).toHaveLength(17)
    expect(value.slice(0, grid.length)).toEqual(grid)
    expect(value.at(-1)).toEqual({ x: 10, y: 20, width: 40, height: 40 })
  })

  it('creates by drag and click with one release commit, and cancels a drag on Escape', async () => {
    const dragged = setup({ value: [] })
    const dragCanvas = mapCanvas(dragged.wrapper)
    pointer(dragCanvas, 'pointerdown', 10, 20)
    pointer(dragCanvas, 'pointermove', 30, 40)
    pointer(dragCanvas, 'pointermove', 50, 60)
    expect(dragged.write).not.toHaveBeenCalled()
    pointer(dragCanvas, 'pointerup', 50, 60)
    expect(dragged.write).toHaveBeenCalledExactlyOnceWith('regions', [
      { x: 10, y: 20, width: 40, height: 40 },
    ])
    expect(dragged.wrapper.emitted('select')).toEqual([[0]])

    const clicked = setup({ value: [] })
    const clickCanvas = mapCanvas(clicked.wrapper)
    pointer(clickCanvas, 'pointerdown', 48, 52)
    pointer(clickCanvas, 'pointerup', 48, 52)
    expect(clicked.write).toHaveBeenCalledExactlyOnceWith('regions', [
      { x: 32, y: 36, width: 32, height: 32 },
    ])

    const cancelled = setup({
      value: [{ x: 10, y: 20, width: 30, height: 40 }], selected: 0,
    })
    const cancelCanvas = mapCanvas(cancelled.wrapper)
    const box = cancelled.wrapper.get('.region-box').element
    pointer(box, 'pointerdown', 20, 30)
    pointer(cancelCanvas, 'pointermove', 40, 50)
    await cancelled.wrapper.get('svg').trigger('keydown', { key: 'Escape' })
    pointer(cancelCanvas, 'pointerup', 40, 50)
    expect(cancelled.write).not.toHaveBeenCalled()
    await cancelled.wrapper.get('svg').trigger('keydown', { key: 'Escape' })
    expect(cancelled.wrapper.emitted('select')).toEqual([[-1]])
  })

  it('keeps default manual click size at 32 by 32 and allows independent shared size edits', async () => {
    const custom = setup({
      value: [], fieldsOnly: true, size: [100, 100], fields: controls(4),
    })
    await custom.wrapper.get('.regions-panel .group-heading button').trigger('click')
    expect(custom.wrapper.get('input[aria-label="Manual new width"]').element)
      .toHaveProperty('value', String(REGION_SIDE))
    expect(custom.wrapper.get('input[aria-label="Manual new height"]').element)
      .toHaveProperty('value', String(REGION_SIDE))
    await custom.wrapper.get('input[aria-label="Manual new width"]').setValue('48')
    await custom.wrapper.get('input[aria-label="Manual new height"]').setValue('20')
    await button(custom.wrapper, 'Add region').trigger('click')
    expect(custom.write).toHaveBeenCalledExactlyOnceWith('regions', [
      { x: 26, y: 40, width: 48, height: 20 },
    ])
    expect(custom.wrapper.emitted('defaultSizeChanged')).toEqual([[[48, 32]], [[48, 20]]])

    const grid = setup({ value: null, fieldsOnly: true, size: [100, 100], fields: controls(4) })
    await grid.wrapper.get('.regions-panel .group-heading button').trigger('click')
    await button(grid.wrapper, 'Generate grid').trigger('click')
    const gridValue = grid.write.mock.calls[0][1] as Region[]
    expect(gridValue[0]).toEqual({ x: 0, y: 0, width: 25, height: 25 })
    expect(grid.wrapper.get('input[aria-label="Manual new width"]').element)
      .toHaveProperty('value', '32')
  })

  it('uses the same edited manual size from an overlay click', async () => {
    const { wrapper, write } = setup({
      value: [], fieldsOnly: false, size: [100, 100], defaultSize: [48, 20],
    })
    const canvas = mapCanvas(wrapper)
    pointer(canvas, 'pointerdown', 50, 50)
    pointer(canvas, 'pointerup', 50, 50)
    expect(write).toHaveBeenCalledExactlyOnceWith('regions', [
      { x: 26, y: 40, width: 48, height: 20 },
    ])
  })

  it('moves and resizes one region with one commit and focuses it on double click', async () => {
    const moved = setup({
      value: [{ x: 10, y: 20, width: 30, height: 40, enabled: false, override: { sigma_low: 2 } }],
      selected: 0,
    })
    const moveCanvas = mapCanvas(moved.wrapper)
    const box = moved.wrapper.get('.region-box')
    pointer(box.element, 'pointerdown', 20, 30)
    pointer(moveCanvas, 'pointermove', 30, 40)
    await nextTick()
    expect(moved.write).not.toHaveBeenCalled()
    expect(moved.wrapper.get('.region-box').attributes()).toMatchObject({ x: '20', y: '30' })
    pointer(moveCanvas, 'pointerup', 30, 40)
    expect(moved.write).toHaveBeenCalledExactlyOnceWith('regions', [
      { x: 20, y: 30, width: 30, height: 40, enabled: false, override: { sigma_low: 2 } },
    ])

    const resized = setup({
      value: [{ x: 10, y: 20, width: 30, height: 40 }], selected: 0,
    })
    const resizeCanvas = mapCanvas(resized.wrapper)
    const handle = resized.wrapper.get('ellipse[data-handle="se"]')
    pointer(handle.element, 'pointerdown', 40, 60)
    pointer(resizeCanvas, 'pointermove', 45, 65)
    expect(resized.write).not.toHaveBeenCalled()
    pointer(resizeCanvas, 'pointerup', 50, 70)
    expect(resized.write).toHaveBeenCalledExactlyOnceWith('regions', [
      { x: 10, y: 20, width: 40, height: 50 },
    ])

    await resized.wrapper.get('.region-box').trigger('dblclick')
    expect(resized.focusRegion).toHaveBeenCalledExactlyOnceWith([10, 20, 30, 40])
  })

  it('locks ratio for field edits and supports Shift corner resize while ignoring Ctrl drags', async () => {
    const locked = setup({ value: [{ x: 10, y: 20, width: 30, height: 40 }], selected: 0,
      fieldsOnly: true, size: [200, 200] })
    const ratioButton = button(locked.wrapper, 'Lock ratio')
    expect(ratioButton.attributes('aria-pressed')).toBe('false')
    await ratioButton.trigger('click')
    expect(button(locked.wrapper, 'Ratio locked').attributes('aria-pressed')).toBe('true')
    expect(locked.wrapper.emitted('lock')).toEqual([[true]])
    const width = locked.wrapper.get('input[aria-label="Region 1 Width"]')
    await width.setValue('60')
    expect(locked.write).toHaveBeenLastCalledWith('regions', [
      { x: 10, y: 20, width: 60, height: 80 },
    ])

    const shifted = setup({
      value: [{ x: 50, y: 50, width: 30, height: 40 }], selected: 0, size: [200, 200],
    })
    const shiftCanvas = mapCanvas(shifted.wrapper, [200, 200])
    const se = shifted.wrapper.get('ellipse[data-handle="se"]')
    pointer(se.element, 'pointerdown', 80, 90, { shiftKey: true })
    pointer(shiftCanvas, 'pointermove', 95, 110, { shiftKey: true })
    pointer(shiftCanvas, 'pointerup', 95, 110, { shiftKey: true })
    expect(shifted.write).toHaveBeenCalledExactlyOnceWith('regions', [
      { x: 50, y: 50, width: 45, height: 60 },
    ])

    const ctrl = setup({ value: [{ x: 10, y: 20, width: 30, height: 40 }], selected: 0 })
    const ctrlCanvas = mapCanvas(ctrl.wrapper)
    const ctrlBox = ctrl.wrapper.get('.region-box').element
    pointer(ctrlBox, 'pointerdown', 20, 30, { ctrlKey: true })
    pointer(ctrlCanvas, 'pointermove', 50, 60, { ctrlKey: true })
    pointer(ctrlCanvas, 'pointerup', 50, 60, { ctrlKey: true })
    expect(ctrl.write).not.toHaveBeenCalled()
    expect(ctrl.wrapper.emitted('select')).toBeUndefined()
  })

  it('reports invalid geometry edits without writing', async () => {
    const { wrapper, write, regionField } = setup({
      value: [{ x: 10, y: 20, width: 30, height: 40 }], selected: 0,
      fieldsOnly: true, size: [100, 100],
    })
    const x = wrapper.get('input[aria-label="Region 1 X"]')
    await x.setValue('90')
    expect(write).not.toHaveBeenCalled()
    expect((x.element as HTMLInputElement).value).toBe('10')
    expect(wrapper.get('.invalid').text()).toContain('within the image')
    expect((regionField.value as Region[])[0].x).toBe(10)
  })

  it('applies the selected size to all regions around their centers and rejects out of bounds atomically', async () => {
    const first: Region = { x: 10, y: 20, width: 30, height: 40 }
    const second: Region = {
      x: 50, y: 40, width: 40, height: 20, enabled: false, override: { method: 'mad' },
    }
    const applied = setup({
      value: [first, second], selected: 0, fieldsOnly: true, size: [100, 100],
    })
    await button(applied.wrapper, 'Apply all').trigger('click')
    expect(applied.write).toHaveBeenCalledExactlyOnceWith('regions', [
      first,
      { ...second, x: 55, y: 30, width: 30, height: 40 },
    ])

    const blocked = setup({
      value: [first, { x: 0, y: 0, width: 20, height: 20 }], selected: 0,
      fieldsOnly: true, size: [100, 100],
    })
    await button(blocked.wrapper, 'Apply all').trigger('click')
    expect(blocked.write).not.toHaveBeenCalled()
    expect(blocked.wrapper.get('.invalid').text()).toContain('outside the image')
  })

  it('restores per-region overrides to the inherited global values', async () => {
    const region: Region = {
      x: 10, y: 20, width: 30, height: 40, enabled: false,
      override: { method: 'percentile', sigma_low: 1.8, sigma_high: 7, iterations: 2 },
    }
    const { wrapper, write, regionField } = setup({
      value: [region], selected: 0, fieldsOnly: true,
    })
    const restored = button(wrapper, 'Restore inheritance')
    expect(restored.attributes('disabled')).toBeUndefined()
    await restored.trigger('click')
    expect(write).toHaveBeenCalledExactlyOnceWith('regions', [
      { x: 10, y: 20, width: 30, height: 40, enabled: false },
    ])
    await wrapper.setProps({ field: { ...regionField, value: [{ ...region, override: undefined }] } })
    expect(button(wrapper, 'Restore inheritance').attributes('disabled')).toBeDefined()
  })

  it('shows selected statistics, inherited override controls and validation', async () => {
    const region: Region = { x: 10, y: 20, width: 30, height: 40 }
    const { wrapper, write, regionField } = setup({
      value: [region], selected: 0, fieldsOnly: true,
      reports: [report({ index: 0, total: 150, valid: [120], levels: [1.2], dispersion: [0.4],
        residual_sigma: [null], accepted: [true], reason: 'accepted' })],
    })
    expect(wrapper.get('.region-report').text()).toContain('120/150')
    expect(wrapper.get('.region-report').text()).toContain('Accepted')

    const control = (id: string) => wrapper.findAllComponents(ParameterControl).find(c => c.props('field').id === id)!
    expect(control('pixel_method').props('field').value).toBe('sigma')
    expect(control('sigma_low').props('field').value).toBe(1.5)
    expect(control('sigma_high').props('field').value).toBe(2.5)
    expect(control('pixel_iterations').props('field').value).toBe(4)
    control('pixel_method').props('write')('pixel_method', 'percentile')
    const withMethod = [{ ...region, override: { method: 'percentile' } }]
    expect(write).toHaveBeenLastCalledWith('regions', withMethod)
    await wrapper.setProps({ field: { ...regionField, value: withMethod } })

    control('sigma_low').props('write')('sigma_low', 1.8)
    const withLow = [{ ...region, override: { method: 'percentile', sigma_low: 1.8 } }]
    expect(write).toHaveBeenLastCalledWith('regions', withLow)
    await wrapper.setProps({ field: { ...regionField, value: withLow } })

    const calls = write.mock.calls.length
    control('sigma_high').props('write')('sigma_high', 11)
    expect(write).toHaveBeenCalledTimes(calls)
    control('sigma_high').props('write')('sigma_high', 7)
    expect(write).toHaveBeenLastCalledWith('regions', [
      { ...region, override: { method: 'percentile', sigma_low: 1.8, sigma_high: 7 } },
    ])
  })

  it('shows localized partial and pending states plus per-channel report details', async () => {
    const regions: Region[] = [
      { x: 0, y: 0, width: 10, height: 10 },
      { x: 20, y: 0, width: 10, height: 10 },
      { x: 40, y: 0, width: 10, height: 10 },
      { x: 60, y: 0, width: 10, height: 10 },
      { x: 80, y: 0, width: 10, height: 10 },
    ]
    const reports: RegionReport[] = [
      report({ index: 0, accepted: [true], reason: 'accepted' }),
      report({
        index: 1, total: 25, valid: [24, 20, 19], levels: [1.25, 2.5, null],
        dispersion: [0.5, null, 0.25], residual_sigma: [0.4, null, 1.25],
        accepted: [true, false, false], reason: 'model_rejection',
      }),
      report({
        index: 2, valid: [0, 0, 0], levels: [null, null, null],
        dispersion: [null, null, null], residual_sigma: [null, null, null],
        accepted: [false, false, false], reason: 'linked_model_rejection',
      }),
      report({ index: 3, valid: [0], levels: [null], dispersion: [null],
        residual_sigma: [null], accepted: [false], reason: 'disabled' }),
    ]
    const { wrapper } = setup({
      value: regions, selected: 1, zh: true, reports,
      fields: [...controls(), ...channelModeFields()],
      fieldsOnly: false,
    })
    const groups = wrapper.findAll('g[data-region-index]')
    expect(groups[0].attributes('data-status')).toBe('accepted')
    expect(groups[1].attributes('data-status')).toBe('partial')
    expect(groups[2].attributes('data-status')).toBe('rejected')
    expect(groups[3].attributes('data-status')).toBe('disabled')
    expect(groups[4].attributes('data-status')).toBe('pending')
    expect(wrapper.find('.selected .region-selection').exists()).toBe(true)
    expect(wrapper.get('.selected').attributes('data-status')).toBe('partial')

    const panel = setup({
      value: regions, selected: 1, zh: true, reports,
      fields: [...controls(), ...channelModeFields()],
      fieldsOnly: true,
    })
    const details = panel.wrapper.get('.region-report')
    expect(details.text()).toContain('原框统计')
    expect(details.text()).toContain('模型拟合剔除')
    expect(details.text()).toContain('红')
    expect(details.text()).toContain('绿')
    expect(details.text()).toContain('蓝')
    expect(details.text()).toContain('有效 24/25')
    expect(details.text()).toContain('水平 1.25')
    expect(details.text()).toContain('离散度 0.5')
    expect(details.text()).toContain('残差 σ 0.4')
    expect(details.text()).toContain('未拟合')
    expect(details.text()).toContain('采纳')
    expect(details.text()).toContain('未采纳')
    expect(panel.wrapper.text()).toContain('Pixel mode: 通道联动')
    expect(panel.wrapper.text()).toContain('Quality mode: 各通道独立')
    expect(panel.wrapper.text()).toContain('Model mode: 通道联动')

    const english = setup({
      value: regions.slice(0, 2), selected: 0, zh: false, reports: reports.slice(0, 2),
      fieldsOnly: true,
    })
    expect(english.wrapper.get('.region-report').text()).toContain('Source region statistics')
    expect(english.wrapper.get('.region-report').text()).toContain('Accepted')
  })

  it('selects, edits, disables, deletes and clears regions in the compact field view', async () => {
    const first: Region = { x: 1, y: 2, width: 3, height: 4 }
    const second: Region = { x: 10, y: 20, width: 30, height: 40 }
    const { wrapper, write, regionField } = setup({
      value: [first, second], selected: 1, fieldsOnly: true,
      reports: [
        report({ index: 0, valid: [3], total: 4, accepted: [true], reason: 'accepted' }),
        report({ index: 1, valid: [8], total: 10, accepted: [false], reason: 'insufficient' }),
      ],
    })
    expect(wrapper.find('svg').exists()).toBe(false)
    expect(wrapper.find('.region-list').exists()).toBe(false)
    expect(wrapper.get('.region-report').text()).toContain('Insufficient valid pixels')
    expect(wrapper.get('.region-report').text()).toContain('Valid 8/10')
    const x = wrapper.get('input[aria-label="Region 2 X"]')
    await x.setValue('25')
    const moved = [first, { ...second, x: 25 }]
    expect(write).toHaveBeenLastCalledWith('regions', moved)
    await wrapper.setProps({ field: { ...regionField, value: moved } })

    const enabled = wrapper.get('[role="switch"]')
    await enabled.trigger('click')
    const disabled = [first, { ...second, x: 25, enabled: false }]
    expect(write).toHaveBeenLastCalledWith('regions', disabled)
    await wrapper.setProps({ field: { ...regionField, value: disabled } })

    await button(wrapper, 'Delete').trigger('click')
    expect(write).toHaveBeenLastCalledWith('regions', [first])
    expect(wrapper.emitted('select')?.at(-1)).toEqual([0])
    await wrapper.setProps({ field: { ...regionField, value: [first] }, selected: 0 })

    await wrapper.get('.regions-panel .group-heading button').trigger('click')
    await button(wrapper, 'Clear').trigger('click')
    expect(write).toHaveBeenLastCalledWith('regions', [])
    expect(wrapper.emitted('select')?.at(-1)).toEqual([-1])
  })

  it('hides Generate grid without grid_size', () => {
    const { wrapper } = setup({
      value: [], fieldsOnly: true,
      fields: controls().filter(item => item.id !== 'grid_size'),
    })
    expect(wrapper.findAll('button').some(item => item.text().trim() === 'Generate grid')).toBe(false)
  })
})

it('previews suggestions, excludes only whole rejected boxes and restores their exact geometry', async () => {
  const regions = [{ x: 1, y: 1, width: 10, height: 6, override: { method: 'none' } },
    { x: 25, y: 12, width: 12, height: 8 }]
  const { wrapper, write, regionField } = setup({ value: regions, fieldsOnly: true })
  const detect = vi.fn()
  const policy: Field = { kind: 'toggle', id: 'filter', default: false, value: false, label: 'Automatic', disabled: false }
  const bound = { ...regionField, regions: { ...regionField.regions!, autoFilter: 'filter' } }
  await wrapper.setProps({ field: bound, detect, fields: [policy] })
  await wrapper.get('.group-heading button').trigger('click')
  await button(wrapper, 'Detect outliers').trigger('click')
  expect(detect).toHaveBeenCalledOnce()
  expect(write).not.toHaveBeenCalled()
  await wrapper.setProps({ picture: { ...picture(), detected: true }, reports: [
    report({ accepted: [false], reason: 'dispersion' }),
    report({ index: 1, accepted: [true, false, true], reason: 'model_rejection' }),
  ] })
  await button(wrapper, 'Exclude (1)').trigger('click')
  const filtered = [{ ...regions[0], enabled: false }, regions[1]]
  expect(write).toHaveBeenCalledExactlyOnceWith('regions', filtered)
  await wrapper.setProps({ field: { ...bound, value: filtered }, picture: picture(), reports: undefined })
  await button(wrapper, 'Restore all').trigger('click')
  expect(write).toHaveBeenLastCalledWith('regions', regions)
  await wrapper.setProps({ fields: [{ ...policy, value: true }] })
  expect(wrapper.text()).not.toContain('Detect outliers')
})

describe('NodeView region bindings', () => {
  function nodeViewSetup(regionValue: Region[]) {
    const write = vi.fn()
    const fields: Field[] = [
      field(regionValue, { id: 'sample_regions', relativeTo: 'image', view: '0' }),
      { id: 'grid_size', label: 'Grid size', kind: 'number', default: 12, value: 12, disabled: false },
    ]
    const state: ViewState = {
      expanded: true,
      inspector: false,
      sources: [{ direction: 'input', port: 'image', slot: 0, sequence: false, label: 'Image' }],
      selected: 0,
      comparison: -1,
      frame: 0,
      count: 1,
      mode: 'normal',
      linked: true,
      busy: false,
      status: '',
      stale: false,
      image: statisticsImage([100, 100], [
        report({ index: 0, accepted: [true], reason: 'accepted' }),
      ]),
    }
    const wrapper = mount(NodeView, {
      // Real canvas drawing is covered in Chromium, independent of editor bindings.
      global: { plugins: [createFrontendI18n('en')], stubs: { teleport: true, PixelCanvas: true, InspectorCanvas: true } },
      attachTo: document.body,
      props: {
        title: 'Test', zh: false, disabled: false, subgraph: false,
        fields, viewerId: '0', state, actions: actions(write),
      },
    })
    mounted.push(wrapper)
    return { wrapper, write, fields }
  }

  it('shares edited manual size and ratio lock between overlay and fields-only instances', async () => {
    const { wrapper, write } = nodeViewSetup([])
    expect(wrapper.find('.regions-panel').exists()).toBe(false)
    expect(wrapper.find('.region-row').exists()).toBe(false)
    expect(wrapper.get('.region-summary').text()).toContain('Edit regions')
    await wrapper.setProps({ state: { ...wrapper.props('state'), inspector: true } })
    expect(wrapper.find('.layout .parameters .regions-panel').exists()).toBe(true)
    expect(wrapper.find('.split').exists()).toBe(true)
    expect(wrapper.get('.regions-panel').text()).not.toContain('Draw')
    await wrapper.get('.regions-panel .group-heading button').trigger('click')
    const sizeWidth = wrapper.get('input[aria-label="Manual new width"]')
    await sizeWidth.setValue('48')
    const sizeHeight = wrapper.get('input[aria-label="Manual new height"]')
    await sizeHeight.setValue('20')
    await nextTick()
    expect(wrapper.findAllComponents(RegionsEditor).map(c => c.props('defaultSize'))).toEqual([[48, 20], [48, 20], [48, 20]])
    const canvas = wrapper.get('dialog svg.regions-canvas').element as SVGSVGElement
    vi.spyOn(canvas, 'getBoundingClientRect').mockReturnValue({
      x: 0, y: 0, left: 0, top: 0, right: 100, bottom: 100,
      width: 100, height: 100, toJSON: () => ({}),
    })
    pointer(canvas, 'pointerdown', 50, 50)
    pointer(canvas, 'pointerup', 50, 50)
    expect(write).toHaveBeenCalledExactlyOnceWith('sample_regions', [
      { x: 26, y: 40, width: 48, height: 20 },
    ])

    const locked = nodeViewSetup([{ x: 10, y: 10, width: 30, height: 40 }])
    await locked.wrapper.setProps({ state: { ...locked.wrapper.props('state'), inspector: true } })
    const surface = locked.wrapper.get('dialog svg.regions-canvas').element
    vi.spyOn(surface, 'getBoundingClientRect').mockReturnValue(new DOMRect(0, 0, 100, 100))
    pointer(locked.wrapper.get('dialog .region-box').element, 'pointerdown', 20, 30)
    pointer(surface, 'pointerup', 20, 30)
    await nextTick()
    await button(locked.wrapper, 'Lock ratio').trigger('click')
    expect(locked.wrapper.findAll('.regions-panel')).toHaveLength(1)
    expect(button(locked.wrapper, 'Ratio locked').attributes('aria-pressed')).toBe('true')
    const lockedCanvas = locked.wrapper.get('dialog svg.regions-canvas').element as SVGSVGElement
    vi.spyOn(lockedCanvas, 'getBoundingClientRect').mockReturnValue({
      x: 0, y: 0, left: 0, top: 0, right: 100, bottom: 100,
      width: 100, height: 100, toJSON: () => ({}),
    })
    const se = locked.wrapper.get('dialog ellipse[data-handle="se"]')
    pointer(se.element, 'pointerdown', 40, 50)
    pointer(lockedCanvas, 'pointermove', 55, 70)
    pointer(lockedCanvas, 'pointerup', 55, 70)
    expect(locked.write).toHaveBeenCalledExactlyOnceWith('sample_regions', [
      { x: 10, y: 10, width: 45, height: 60 },
    ])
    expect(expectedWrites(locked.write)).toHaveLength(1)
  })
})
