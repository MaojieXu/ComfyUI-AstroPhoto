import type { LGraphNode } from '@comfyorg/comfyui-frontend-types'
import { expect, it } from 'vitest'
import type { Control } from '@/contracts/nodeEditor'
import { bindNodeWidgets, nodeDefinition } from './bindings'

const resources = [
  ['AstroPhotoFileSource', 'source', 'file-source', 'asset:test:42'],
  ['AstroPhotoFolderSource', 'source', 'folder-source', 'asset:test:43'],
  ['AstroPhotoAggregate', undefined, undefined, undefined],
  ['AstroPhotoExtractFile', 'selection', 'member', 'A.fit'],
  ['AstroPhotoExtractFiles', 'selection', 'members', '["B.fit","A.fit"]'],
  ['AstroPhotoCollectResult', 'catalog', 'image-catalog', '{"name":"Result"}'],
  ['AstroPhotoCollectFolder', 'catalog', 'folder-catalog', '{"name":"Sequence"}'],
] as const

function definition(id?: string, kind?: Control['kind'], control?: Partial<Control>) {
  return nodeDefinition({
    required: id ? { [id]: ['STRING', { default: '' }] } : {},
    optional: {
      astrophoto_preview: ['BOOLEAN', { astrophoto_components: {
        inputs: [], dynamicInputs: [],
        viewers: [{ id: '0', default: 0, sources: [{ direction: 'output', port: 'file_path', slot: 0, sequence: false }] }],
        controls: id && kind ? [{ id, kind, ...control }] : [],
      } }],
    },
  })!
}

it('projects region metadata and rejects malformed bindings', () => {
  const regions: NonNullable<Control['regions']> = {
    grid: 'density', defaultSize: [12, 14], overrides: { limit: 'threshold' }, indicators: ['mode'],
  }
  expect(definition('boxes', 'regions', { regions }).controls[0].regions).toEqual(regions)
  expect(definition('boxes', 'regions', { regions: { ...regions, defaultSize: [3.5, 4] } })).toBeUndefined()
})

function createWidget(name: string, value: string | number | boolean) {
  return { name, value, hidden: false, serialize: true, options: {}, computeSize: () => [200, 24] }
}

it.each(resources)('binds %s before the host assigns node.type', async (type, id, kind, value) => {
  const spec = definition(id, kind)
  const canvas = createWidget('astrophoto_canvas_id', 0)
  const preview = createWidget('astrophoto_preview', true)
  const readonly = createWidget('astrophoto_readonly', true)
  const frame = createWidget('astrophoto_frame', 7)
  const resource = id && value !== undefined ? createWidget(id, value) : undefined
  const widgets = [canvas, preview, readonly, frame, ...(resource ? [resource] : [])]
  const node = Object.assign(Object.create({ comfyClass: type }), { type: '', widgets }) as LGraphNode
  const binding = bindNodeWidgets(node, new Map([[type, spec]]), async () => 13)

  expect(binding).toMatchObject({ type, definition: spec })
  expect(binding?.definition.viewers).toHaveLength(1)
  expect(binding?.controls).toHaveLength(id ? 1 : 0)
  if (resource) {
    expect(binding?.controls[0]?.widget).toBe(resource)
    expect(binding?.controls[0]?.field.kind).toBe(kind)
    expect(resource).toMatchObject({ hidden: true, serialize: true, value })
    expect(resource.computeSize()).toEqual([0, 0])
  }
  const promptValues = await Promise.all(node.widgets!.slice(0, 4).map((widget, index) => {
    expect(widget).toMatchObject({ hidden: true, serialize: false, options: {} })
    return widget.serializeValue?.(node, index)
  }))
  expect(promptValues).toEqual([13, false, false, -1])
})

it('accepts a populated node.type when the host did not supply comfyClass', () => {
  const spec = definition('factor', 'number')
  const widget = createWidget('factor', 2)
  const node = { type: 'Multiply', widgets: [widget] } as unknown as LGraphNode
  expect(bindNodeWidgets(node, new Map([['Multiply', spec]]), async () => 1)?.controls[0]?.widget).toBe(widget)
  expect(widget).toMatchObject({ hidden: false, serialize: true, value: 2 })
})

it('uses the native advanced flag and preserves existing hidden state and serialization', () => {
  const spec = definition('offset', 'number', { advanced: true, visibleWhen: { field: 'mode', values: ['manual'] } })
  const hidden = createWidget('offset', 3)
  hidden.hidden = true
  const binding = bindNodeWidgets({ type: 'Advanced', widgets: [hidden] } as unknown as LGraphNode,
    new Map([['Advanced', spec]]), async () => 1)!
  expect(hidden).toMatchObject({ advanced: true, hidden: true, serialize: true, value: 3 })
  expect(binding.controls[0]).toMatchObject({ hidden: true, field: { advanced: true, visibleWhen: { field: 'mode' } } })
})

it('projects advanced and mode-dependent control metadata without retaining host arrays', () => {
  const values = ['manual']
  const request = {
    required: {
      mode: ['COMBO', { default: 'auto', options: ['auto', 'manual'] }],
      upper: ['FLOAT', { default: 1, min: 0, max: 2 }],
    },
    optional: {
      astrophoto_preview: ['BOOLEAN', { astrophoto_components: {
        inputs: [], viewers: [],
        controls: [
          { id: 'mode', kind: 'select' },
          { id: 'upper', kind: 'number', advanced: true, visibleWhen: { field: 'mode', values } },
        ],
      } }],
    },
  }
  const spec = nodeDefinition(request)!
  expect(spec.controls[1]).toMatchObject({ advanced: true, visibleWhen: { field: 'mode', values: ['manual'] } })
  values.push('late')
  expect(spec.controls[1].visibleWhen?.values).toEqual(['manual'])
})

it('projects localized parameter help metadata into inspector controls', () => {
  const help = {
    summary: { en: 'Short help', zh: '简短说明' },
    description: { en: 'Detailed help.', zh: '详细说明。' },
    tips: [{ en: 'Compare both modes.', zh: '比较两种模式。' }],
  }
  const spec = nodeDefinition({
    required: { factor: ['FLOAT', { default: 1 }] },
    optional: {
      astrophoto_preview: ['BOOLEAN', { astrophoto_components: {
        inputs: [], viewers: [], controls: [{ id: 'factor', kind: 'number', help }],
      } }],
    },
  })!

  expect(spec.controls[0].help).toEqual(help)
})

it.each([
  { advanced: 'yes' },
  { visibleWhen: null },
  { visibleWhen: { field: 'mode' } },
  { visibleWhen: { field: 1, values: ['manual'] } },
  { visibleWhen: { field: 'mode', values: ['manual', 1] } },
  { help: { summary: { en: 1, zh: '说明' } } },
])('rejects malformed control metadata %j', metadata => {
  expect(nodeDefinition({
    required: { factor: ['FLOAT', { default: 1 }] },
    optional: {
      astrophoto_preview: ['BOOLEAN', { astrophoto_components: {
        inputs: [], viewers: [],
        controls: [{ id: 'factor', kind: 'number', ...metadata }],
      } }],
    },
  })).toBeUndefined()
})

it('keeps cache scope working for a node without a declared editor', async () => {
  const node = {
    type: '', comfyClass: 'AstroPhotoFixture', widgets: [createWidget('astrophoto_canvas_id', 0), createWidget('value', 'text')],
  } as unknown as LGraphNode
  expect(bindNodeWidgets(node, new Map(), async () => 8)).toBeUndefined()
  expect(node.widgets?.[0]).toMatchObject({ hidden: true, serialize: false })
  expect(await node.widgets?.[0].serializeValue?.(node, 0)).toBe(8)
  expect(node.widgets?.[1]).toMatchObject({ hidden: false, serialize: true, value: 'text' })
})

it('reads grouped controls and boolean dependencies without coercion', () => {
  const metadata = {
    group: { en: 'Fit', zh: '拟合' }, segmented: true,
    optionLabels: [{ value: 'one', en: 'One', zh: '一' }],
    visibleWhen: { field: 'enabled', values: [true] },
  }
  expect(definition('method', 'select', metadata).controls[0]).toMatchObject(metadata)
})
