import { effectScope } from 'vue'
import { afterEach, expect, it, vi } from 'vitest'
import { createApiClient } from '@/api/client'
import type { Transport } from '@/api/types'
import { useEquipmentEditor } from './useEquipmentEditor'

const original = {
  id: '00000000-0000-4000-8000-000000000001', equipment_type: 'camera' as const,
  name: 'Main', product_name: 'ASI', notes: null, pixel_size_um: 3.76, row_version: 1, usage_summary: [],
}
const scopes: ReturnType<typeof effectScope>[] = []
function editor(transport: Transport, edit = false) {
  const scope = effectScope()
  scopes.push(scope)
  return scope.run(() => useEquipmentEditor(createApiClient(transport), 'camera', edit ? original : undefined))!
}
afterEach(() => scopes.splice(0).forEach(scope => scope.stop()))

it('stops auto-naming after manual input and drops incompatible fields on type change', async () => {
  const transport = vi.fn<Transport>(async () => Response.json({ ...original, equipment_type: 'filter' }))
  const form = editor(transport)
  form.update('product_name', 'A')
  expect(form.draft.value.name).toBe('A')
  form.update('name', 'Custom')
  form.update('pixel_size_um', 3.76)
  form.switchKind('filter')
  form.update('product_name', 'Ha')
  form.update('center_wavelength_nm', 656.28)
  await form.save()
  expect(JSON.parse(String(transport.mock.calls[0][1].body))).toEqual({
    equipment_type: 'filter', product_name: 'Ha', name: 'Custom', notes: null, center_wavelength_nm: 656.28,
  })
})

it('compares editable values and rejects non-positive sizes and fractional resolutions', async () => {
  const transport = vi.fn<Transport>()
  const form = editor(transport, true)
  form.update('product_name', 'Other')
  expect(form.draft.value.name).toBe('Main')
  form.update('product_name', 'ASI')
  expect(form.dirty.value).toBe(false)
  form.update('resolution_width_px', 5.5)
  form.update('pixel_size_um', 0)
  form.update('name', ' ')
  await form.save()
  expect(form.errors.value).toEqual({ resolution_width_px: 'integer', pixel_size_um: 'positive', name: 'fieldRequired' })
  expect(transport).not.toHaveBeenCalled()
})

it('keeps edits through a conflict and failed reload, then uses the fresh revision', async () => {
  const transport = vi.fn<Transport>()
    .mockResolvedValueOnce(Response.json({ error: { code: 'REVISION_CONFLICT' } }, { status: 409 }))
    .mockRejectedValueOnce(new Error('Offline'))
    .mockResolvedValueOnce(Response.json({ ...original, row_version: 3, product_name: 'Updated' }))
    .mockResolvedValueOnce(Response.json({ ...original, row_version: 4 }))
  const form = editor(transport, true)
  form.update('name', 'Draft')
  await form.save()
  expect(form.conflict.value).toBe(true)
  await form.save()
  await form.reload()
  expect(form.draft.value.name).toBe('Draft')
  await form.reload()
  expect(form.dirty.value).toBe(false)
  expect(form.draft.value.product_name).toBe('Updated')
  form.update('notes', 'Done')
  await form.save()
  expect(JSON.parse(String(transport.mock.calls[3][1].body))).toEqual({ notes: 'Done', expected_version: 3 })
})

it('does not replay or publish a pending write after disposal', async () => {
  let finish!: (response: Response) => void
  const transport = vi.fn<Transport>(() => new Promise<Response>(resolve => { finish = resolve }))
  const form = editor(transport)
  form.update('product_name', 'ASI')
  const first = form.save()
  await form.save()
  expect(transport).toHaveBeenCalledOnce()
  scopes[0].stop()
  finish(Response.json(original))
  expect(await first).toBeUndefined()
  expect(form.failure.value).toBeUndefined()
})

it('checks the submitted name and fields instead of treating a name match as success', async () => {
  const transport = vi.fn<Transport>()
    .mockRejectedValueOnce(new Error('Connection lost'))
    .mockRejectedValueOnce(new Error('Still offline'))
    .mockResolvedValueOnce(Response.json({ items: [original], total: 1, next: null }))
    .mockResolvedValueOnce(Response.json(original))
  const form = editor(transport)
  form.update('product_name', 'Another camera')
  form.update('name', 'Main')
  await form.save()
  await form.save()
  await form.verify()
  expect(form.notice.value).toBe('verifyFailed')
  expect(form.draft.value.product_name).toBe('Another camera')
  expect(form.unconfirmed.value?.name).toBe('Main')
  expect(await form.verify()).toBeUndefined()
  expect(form.notice.value).toBe('differentRecord')
  expect(transport.mock.calls[1][0]).toContain('exact_name=Main')
  expect(transport.mock.calls.map(([, init]) => init.method)).toEqual(['POST', 'GET', 'GET', 'GET'])
})

it.each(['{"error":{"code":"WRITE_UNCONFIRMED"}}', 'broken'])('does not repeat an uncertain create: %s', async body => {
  const transport = vi.fn<Transport>().mockResolvedValueOnce(
    new Response(body, { status: 409 }),
  )
  const form = editor(transport)
  form.update('product_name', 'ASI')
  form.update('name', 'Main')
  await form.save()
  expect(form.unconfirmed.value?.name).toBe('Main')
  expect(form.draft.value.name).toBe('Main')
  await form.save()
  expect(transport).toHaveBeenCalledOnce()
})

it('checks a lost update by ID without replaying it', async () => {
  const current = { ...original, notes: 'Saved', row_version: 2 }
  const transport = vi.fn<Transport>()
    .mockResolvedValueOnce(new Response('broken'))
    .mockResolvedValueOnce(Response.json(current))
  const form = editor(transport, true)
  form.update('notes', 'Saved')
  await form.save()
  await form.save()
  expect(await form.verify()).toMatchObject(current)
  expect(transport.mock.calls[1][0]).toBe('/astrophoto/v1/equipment/' + original.id)
  expect(transport.mock.calls.map(([, init]) => init.method)).toEqual(['PATCH', 'GET'])
})

it('keeps the draft and requires explicit resubmission after an empty lookup', async () => {
  const transport = vi.fn<Transport>()
    .mockResolvedValueOnce(new Response(null, { status: 503 }))
    .mockResolvedValueOnce(Response.json({ items: [], total: 0, next: null }))
  const form = editor(transport)
  form.update('product_name', 'ASI')
  await form.save()
  await form.verify()
  expect(form.notice.value).toBe('noMatch')
  expect(form.unconfirmed.value).toBeUndefined()
  expect(form.draft.value.name).toBe('ASI')
  expect(transport.mock.calls.map(([, init]) => init.method)).toEqual(['POST', 'GET'])
})
