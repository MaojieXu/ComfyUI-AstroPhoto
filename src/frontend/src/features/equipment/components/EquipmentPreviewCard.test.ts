import { mount } from '@vue/test-utils'
import { expect, it } from 'vitest'
import { createFrontendI18n } from '@/i18n'
import { camera, setup } from '../../../../tests/support/equipmentFixtures'
import type { Device, EquipmentSetup } from '../model/types'
import EquipmentPreviewCard from './EquipmentPreviewCard.vue'

function render(item: Device | EquipmentSetup) {
  return mount(EquipmentPreviewCard, { props: { item }, global: { plugins: [createFrontendI18n('zh')] } })
}

it('omits a redundant product name and marks retired equipment', () => {
  const card = render({ ...camera, product_name: camera.name, status: 'inactive' })
  expect(card.text()).toContain('已停用')
  expect(card.find('dl').exists()).toBe(false)
})

it('keeps active groups available when only optional members are inactive', () => {
  const card = render({ ...setup, summary: { ...setup.summary, filters: ['Ha', 'OIII', 'SII', 'L'] },
    availability: { available: true, blockers: [], warnings: [{ code: 'filter_inactive', equipment_id: 4 }] } })
  expect(card.text()).toContain('设备组合 · 可用')
  expect(card.text()).toContain('部分可选设备已停用')
  expect(card.text()).toContain('另有 1 项')
  expect(card.text()).not.toContain('主光学设备')
})

it('distinguishes unavailable from deliberately retired groups', () => {
  const card = render({ ...setup, availability: { available: false,
    blockers: [{ code: 'camera_inactive', equipment_id: camera.id }], warnings: [] } })
  expect(card.text()).toContain('暂不可用')
  expect(card.text()).toContain('无法用于新拍摄')
  expect(render({ ...setup, status: 'inactive' }).text()).toContain('已停用')
})
