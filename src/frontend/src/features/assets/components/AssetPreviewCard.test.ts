import { mount } from '@vue/test-utils'
import { expect, it } from 'vitest'
import { createFrontendI18n } from '@/i18n'
import type { AssetFile, AssetSummary, Owner } from '../model/types'
import AssetPreviewCard from './AssetPreviewCard.vue'

const buildAssetSummary = (id: number, name: string): AssetSummary => ({
  id, name, media_type: 'sequence', role: 'capture', is_calibrated: false, frame_type: 'light', origin: 'imported',
  row_version: 1, file_count: 2, excluded_count: 0, created_at_utc: '2026-12-18T00:00:00.000000Z',
  updated_at_utc: '2026-12-18T00:00:00.000000Z', target: 'NGC 7000', captured_at: '2026-12-18T00:00:00.000000Z',
  filter_id: null, gain: null, temperature_c: null, bin: null, primary_optics_name: null, camera_name: 'Main Camera', filter_name: 'Ha', exposure_s: 300,
  total_exposure_s: 600, unexcluded_exposure_s: 600, match: null,
})

function render(overrides: Partial<AssetSummary>, locale: 'zh' | 'en' = 'zh') {
  return mount(AssetPreviewCard, {
    props: { owner: { state: { value: { snapshot: { preview: { hover_enabled: true, max_edge: 512, hover_delay_ms: 120 } } } }, availableStorageTarget: () => undefined } as unknown as Owner, asset: { ...buildAssetSummary(1, 'M31'), ...overrides } },
    global: { plugins: [createFrontendI18n(locale)] },
  })
}

it.each(['dark', 'flat', 'bias', 'dark_flat'] as const)('uses the %s calibration snapshot', frame_type => {
  const card = render({ frame_type, media_type: 'image', role: 'master', gain: 0, temperature_c: -10, bin: 2, primary_optics_name: 'APO' }, 'en')
  expect(card.text()).toContain('Master frames')
  expect(card.text()).toContain('Gain0')
  expect(card.text()).toContain('-10')
  expect(card.text()).toContain('Bin2')
  expect(card.text().includes('APO')).toBe(frame_type === 'flat')
  expect(card.text().includes('300')).toBe(frame_type !== 'bias')
  card.unmount()
})

it('distinguishes zero included exposure from a missing value', () => {
  const card = render({ total_exposure_s: 13800, unexcluded_exposure_s: 0, excluded_count: 2 })
  expect(card.text()).toContain('3h 50m')
  expect(card.text()).toContain('0s')
  expect(card.text()).toContain('Main Camera')
})

it.each(['image', 'video'] as const)('omits empty sections and sequence fields on %s', media_type => {
  const card = render({ media_type, is_calibrated: null, camera_name: null, filter_name: null, frame_type: null })
  expect(card.text()).toContain('未声明')
  expect(card.text()).not.toContain('总曝光')
  expect(card.findAll('dl')).toHaveLength(1)
})

it.each([
  ['image', '暂无可用预览', 'Preview unavailable', 'image'],
  ['sequence', '暂无可用预览', 'Preview unavailable', 'images'],
  ['video', '视频预览开发中', 'Video preview coming soon', 'film'],
] as const)('reserves a non-interactive preview above the %s title', (media_type, zh, en, icon) => {
  for (const locale of ['zh', 'en'] as const) {
    const card = render({ media_type }, locale)
    const placeholder = card.get('.media-placeholder')
    expect(placeholder.text()).toBe(locale === 'zh' ? zh : en)
    expect(placeholder.get('i').classes()).toContain('icon-[lucide--' + icon + ']')
    expect(placeholder.element.nextElementSibling?.textContent).toBe('M31')
    expect(placeholder.find('img,video,canvas,button,a').exists()).toBe(false)
    card.unmount()
  }
})

it('keeps file availability separate from exclusion and shows only per-frame data', async () => {
  const file: AssetFile = {
    file_id: 42, position: 5, name: 'second.fit', stored_filename: 'second.zarr', file_format: 'zarr',
    size_bytes: 2048, excluded: true, read_state: 'unchecked',
    media_properties: { width: 6248, height: 4176, bit_depth: 16, channels: 1, pixel_representation: null, sample_type: null },
    conversion: { source_format: 'fits', conversion_method: 'copy', decoder_name: null, decoder_version: null },
  }
  const card = render({})
  await card.setProps({ frame: { file, ordinal: 2 } })
  for (const label of ['暂无可用预览', 'second.fit', 'M31', '2 / 2', '已排除', 'ZARR', '6248 × 4176', '16 bit', '2 KiB', 'Main Camera', '300'])
    expect(card.text()).toContain(label)
  expect(card.text()).not.toContain('总曝光')
  await card.setProps({ frame: { file: { ...file, read_state: 'missing' }, ordinal: 2 } })
  expect(card.text()).toContain('缺失')
  expect(card.text()).toContain('已排除')
  expect(card.find('.media-placeholder').exists()).toBe(false)
  card.unmount()
})
