import { describe, expect, it } from 'vitest'
import { parseAssetDetail, parseAssetPage } from './assetSchema'

const summary = {
  id: 7, name: 'Ha 第一晚', media_type: 'sequence', role: 'capture', is_calibrated: false,
  frame_type: 'light', origin: 'imported', row_version: 2, file_count: 2, excluded_count: 0,
  created_at_utc: '2026-12-18T01:00:00.000000Z', updated_at_utc: '2026-12-18T01:00:00.000000Z',
  target: 'NGC 7000', captured_at: null, filter_id: null, camera_name: null, filter_name: null,
  exposure_s: 300, total_exposure_s: 600, unexcluded_exposure_s: 600, match: null,
}

describe('Asset schemas', () => {
  it('keeps a false calibration state and null capture time', () => {
    const page = parseAssetPage({ items: [summary], total: 1, next_cursor: null })
    expect(page.items[0].is_calibrated).toBe(false)
    expect(page.items[0].captured_at).toBeNull()
  })

  it('rejects an unsafe identity and validates detail identity', () => {
    expect(() => parseAssetPage({ items: [{ ...summary, id: 0 }], total: 1, next_cursor: null })).toThrow()
    expect(() => parseAssetDetail({
      ...summary, calibration_enabled: null, notes: null, camera_id: null, primary_optics_id: null,
      equipment_setup_id: null, capture_fields: {}, equipment_snapshot: null, read_state: 'unchecked', size_bytes: 8,
    }, 8)).toThrow()
  })
})
