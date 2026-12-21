import type { LGraphNode } from '@comfyorg/comfyui-frontend-types'
import { expect, it } from 'vitest'
import type { Control } from '@/contracts/nodeEditor'
import { bindNodeWidgets, nodeDefinition } from './nodeBindings'

const resources = [
  ['AstroPhotoFileSource', 'source', 'file-source', 'asset:test:42'],
  ['AstroPhotoFolderSource', 'source', 'folder-source', 'asset:test:43'],
  ['AstroPhotoAggregate', undefined, undefined, undefined],
  ['AstroPhotoExtractFile', 'selection', 'member', 'A.fit'],
  ['AstroPhotoExtractFiles', 'selection', 'members', '["B.fit","A.fit"]'],
  ['AstroPhotoCollectResult', 'catalog', 'image-catalog', '{"name":"Result"}'],
  ['AstroPhotoCollectFolder', 'catalog', 'folder-catalog', '{"name":"Sequence"}'],
] as const

function definition(id?: string, kind?: Control['kind']) {
  return nodeDefinition({
    required: id ? { [id]: ['STRING', { default: '' }] } : {},
    optional: {
      astrophoto_preview: ['BOOLEAN', { astrophoto_components: {
        inputs: [], dynamicInputs: [],
        viewers: [{ id: '0', default: 0, sources: [{ direction: 'output', port: 'file_path', slot: 0, sequence: false }] }],
        controls: id && kind ? [{ id, kind }] : [],
      } }],
    },
  })!
}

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

it('keeps cache scope working for a node without a declared editor', async () => {
  const node = {
    type: '', comfyClass: 'AstroPhotoCacheTest', widgets: [createWidget('astrophoto_canvas_id', 0), createWidget('value', 'text')],
  } as unknown as LGraphNode
  expect(bindNodeWidgets(node, new Map(), async () => 8)).toBeUndefined()
  expect(node.widgets?.[0]).toMatchObject({ hidden: true, serialize: false })
  expect(await node.widgets?.[0].serializeValue?.(node, 0)).toBe(8)
  expect(node.widgets?.[1]).toMatchObject({ hidden: false, serialize: true, value: 'text' })
})
