import { mount } from '@vue/test-utils'
import { expect, it, vi } from 'vitest'
import { createApiClient } from '@/api/client'
import { confirmKey } from '@/host/types'
import { createFrontendI18n } from '@/i18n'
import DeviceForm from './DeviceForm.vue'

it.each([
  { kind: 'camera', fields: ['Sensor model', 'Sensor type', 'Pixel size', 'Horizontal resolution'] },
  { kind: 'primary_optics', fields: ['Aperture', 'Focal length'] },
  { kind: 'optical_accessory', fields: ['Accessory type', 'Magnification', 'Back focus'] },
  { kind: 'filter', fields: ['Filter type', 'Central wavelength', 'Bandwidth', 'Filter size'] },
  { kind: 'other', fields: [] },
] as const)('renders the technical fields for $kind', ({ kind, fields }) => {
  const wrapper = mount(DeviceForm, {
    props: { client: createApiClient(vi.fn()), initialKind: kind },
    global: { plugins: [createFrontendI18n('en')], provide: { [confirmKey]: vi.fn() } },
  })
  const labels = wrapper.findAll('label[for^="ap-device-"]').map(label => label.text())
  for (const field of fields) expect(labels).toContain(field)
  if (kind === 'other') expect(labels).toEqual(['Equipment type'])
  if (kind !== 'camera') expect(labels).not.toContain('Pixel size')
  wrapper.unmount()
})
