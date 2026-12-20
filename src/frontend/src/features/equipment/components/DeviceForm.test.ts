import { mountWithTooltips } from '../../../../tests/support/mountWithTooltips'
import { expect, it, vi } from 'vitest'
import { confirmKey } from '@/host/types'
import { createFrontendI18n } from '@/i18n'
import { connect } from '../../../../tests/support/equipmentFixtures'
import { kinds } from '../model/equipmentFields'
import DeviceForm from './DeviceForm.vue'

it.each(kinds)('shows only management fields for %s', async initialKind => {
  const { owner, sync, target } = await connect(vi.fn())
  const wrapper = mountWithTooltips(DeviceForm, {
    props: { owner, sync, target, initialKind },
    global: { plugins: [createFrontendI18n('en')], provide: { [confirmKey]: vi.fn() } },
  })
  expect(wrapper.find('#ap-cfa').exists()).toBe(initialKind === 'camera')
  expect(wrapper.findAll('input[type=number]')).toHaveLength(0)
  expect(wrapper.get('#ap-product_name')).toBeTruthy()
  expect(wrapper.get('#ap-name')).toBeTruthy()
  expect(wrapper.find('label[for="ap-cfa"] + .help').exists()).toBe(initialKind === 'camera')
  expect(wrapper.find('label[for="ap-name"] + .help').exists()).toBe(true)
  expect(wrapper.find('label[for="ap-notes"] + .help').exists()).toBe(false)
  wrapper.unmount()
  sync.dispose()
})
