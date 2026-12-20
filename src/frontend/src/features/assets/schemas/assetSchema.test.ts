import { describe, expect, it } from 'vitest'
import { parseAssetDeletionImpact } from '@/api/media/mediaSchema'
import { parseAssetDetail, parseAssetPage, parseReferencePage } from './assetSchema'

const summary = {
  id: 7, name: 'Ha 第一晚', media_type: 'sequence', role: 'capture', is_calibrated: false,
  frame_type: 'light', origin: 'imported', row_version: 2, file_count: 2, excluded_count: 0,
  created_at_utc: '2026-12-18T01:00:00.000000Z', updated_at_utc: '2026-12-18T01:00:00.000000Z',
  target: 'NGC 7000', captured_at: null, filter_id: null, gain: null, temperature_c: null, bin: null, primary_optics_name: null, camera_name: null, filter_name: null,
  exposure_s: 300, total_exposure_s: 600, unexcluded_exposure_s: 600, match: null,
}

const detail = {
  ...summary, notes: null, camera_id: null, primary_optics_id: null,
  equipment_setup_id: null, capture_fields: {}, equipment_snapshot: null, read_state: 'unchecked', size_bytes: 8,
}
const position = { relation: 'project', project_id: 5, folder_id: 6, reference_id: 12, name: 'Orion', folder_path: ['Raw'] }

describe('Asset schemas', () => {
  it('keeps a false calibration state and null capture time', () => {
    const page = parseAssetPage({ items: [summary], total: 1, next_cursor: null })
    expect(page.items[0].is_calibrated).toBe(false)
    expect(page.items[0].captured_at).toBeNull()
  })

  it('rejects an unsafe identity and validates detail identity', () => {
    expect(() => parseAssetPage({ items: [{ ...summary, id: 0 }], total: 1, next_cursor: null })).toThrow()
    expect(() => parseAssetDetail(detail, 8)).toThrow()
  })

  it('keeps project positions distinct from derived assets in references and deletion impacts', () => {
    const page = { asset_id: 7, row_version: 2, items: [position], total: 1, counts: { project: 1 }, next_cursor: null }
    expect(parseReferencePage(page, 7, 'project').items).toEqual([position])
    expect(() => parseReferencePage({ ...page, counts: { derived_result: 1 } }, 7, 'derived_result')).toThrow()
    expect(() => parseReferencePage({ ...page, items: [{ ...position, reference_id: undefined, id: 12 }] }, 7, 'project')).toThrow()
    const impact = {
      asset_id: 7, row_version: 2, allowed: true, managed_file_count: 2, estimated_bytes: 8, blockers: [],
      missing_file_ids: [], affected_results: [9],
      references: [position, { relation: 'derived_result', id: 9, name: 'Stack' }], confirmation: 'token',
    }
    expect(parseAssetDeletionImpact(impact).references).toEqual(impact.references)
    expect(() => parseAssetDeletionImpact({ ...impact, references: [{ ...position, folder_path: [1] }] })).toThrow()
  })
})
