import { describe, expect, it } from 'vitest'
import { parseImportOperationReceipt, parseImportPlan, parseOperationSummary } from '@/api/media/mediaSchema'

const plan = {
  preview_id: 'preview-1', state: 'ready', media_type: 'image', ignored_count: 0,
  input_file_count: 1, planned_asset_count: 1, allowed: true, blockers: [], warnings: [],
  items: [], total: 0, next_cursor: null,
}

describe('import plan parsing', () => {
  it('accepts a video conversion with unknown output size', () => {
    const item = {
      source_index: 0, unit_index: 0, name: 'moon.mp4', asset_name: 'moon',
      stored_filename: 'moon.ser', action: 'to_ser', internal_format: 'ser',
      estimated_output_bytes: null, warnings: [], blockers: [],
    }
    const result = parseImportPlan({ ...plan, media_type: 'video', items: [item], total: 1 })
    expect(result.items[0]).toMatchObject(item)
  })

  it('accepts server-projected common values and source revisions', () => {
    const parsed = parseImportPlan({
      ...plan,
      initial_values: {
        frame_type: 'light', role: 'capture', is_calibrated: true, notes: 'Source note',
        capture_fields: { target: 'M42', captured_at: '2026-12-18T11:22:33Z', exposure_s: 300, gain: null },
        camera_id: 3, equipment_setup_id: 9,
      },
      prefill_sources: [{ asset_id: 12, row_version: 4, name: 'M42 reference' }],
    })

    expect(parsed.initial_values?.capture_fields?.exposure_s).toBe(300)
    expect(parsed.initial_values?.is_calibrated).toBe(true)
    expect(parsed.prefill_sources).toEqual([{ asset_id: 12, row_version: 4, name: 'M42 reference' }])
  })

  it('rejects malformed copied values and non-positive source revisions', () => {
    expect(() => parseImportPlan({ ...plan, initial_values: { capture_fields: { exposure_s: '300' } } })).toThrow('Invalid import plan')
    expect(() => parseImportPlan({ ...plan, prefill_sources: [{ asset_id: 12, row_version: 0 }] })).toThrow('Invalid import plan')
  })

  it('validates the append target and its before, added, and resulting counts', () => {
    const parsed = parseImportPlan({
      ...plan, media_type: 'sequence', planned_asset_count: 0,
      append_to: { asset_id: 12, expected_version: 4, before_count: 6, added_count: 2, after_count: 8 },
    })

    expect(parsed.append_to?.after_count).toBe(8)
  })
})

describe('operation receipt parsing', () => {
  it('requires nonnegative retry indices for import and append receipts', () => {
    const summary = {
      operation_id: 12, kind: 'import', status: 'blocked', phase: 'finished', processed: 0, total: 1,
      cancel_requested: false, cancellable: false, can_verify_export: false, cleanup_pending: false,
      created_at_utc: '2026-12-18T10:00:00Z', updated_at_utc: '2026-12-18T10:00:00Z', error: null,
    }
    for (const fields of [
      { planned_asset_count: 1, created_count: 0, failed_count: 1, remaining_count: 0,
        created: [], failed: [{ unit_index: 0 }], remaining: [], next_cursor: null },
      { asset_id: 9, expected_version: 2, added_count: null, file_count: null, row_version: null },
    ]) {
      const receipt = { ...summary, ...fields }
      expect(parseImportOperationReceipt({ ...receipt, retryable_units: [0] }).retryable_units).toEqual([0])
      for (const retryable_units of [undefined, null, [-1], [0.5], ['0']])
        expect(() => parseImportOperationReceipt({ ...receipt, retryable_units })).toThrow(TypeError)
    }
  })

  it('requires an explicit boolean for export verification', () => {
    const summary = {
      operation_id: 13, kind: 'export', status: 'unconfirmed', phase: 'finished', processed: 1, total: 1,
      cancel_requested: false, cancellable: false, cleanup_pending: false,
      created_at_utc: '2026-12-18T10:00:00Z', updated_at_utc: '2026-12-18T10:00:00Z', error: null,
    }
    expect(() => parseOperationSummary(summary)).toThrow('Invalid operation summary')
    expect(() => parseOperationSummary({ ...summary, can_verify_export: 'false' })).toThrow('Invalid operation summary')
    expect(parseOperationSummary({ ...summary, can_verify_export: true }).can_verify_export).toBe(true)
  })

  it('accepts the append receipt returned by the import operation endpoint', () => {
    const receipt = parseImportOperationReceipt({
      operation_id: 12, kind: 'import', status: 'completed', phase: 'finished', processed: 2, total: 2,
      cancel_requested: false, cancellable: false, can_verify_export: false, cleanup_pending: false,
      created_at_utc: '2026-12-18T10:00:00Z', updated_at_utc: '2026-12-18T10:00:00Z', error: null,
      asset_id: 9, expected_version: 2, added_count: 2, file_count: 8, row_version: 3, retryable_units: [],
    })

    expect('added_count' in receipt && receipt.added_count).toBe(2)
  })

  it('accepts an append operation receipt before its counts are known', () => {
    const receipt = parseImportOperationReceipt({
      operation_id: 13, kind: 'import', status: 'queued', phase: 'queued', processed: 0, total: null,
      cancel_requested: false, cancellable: true, can_verify_export: false, cleanup_pending: false,
      created_at_utc: '2026-12-18T10:00:00Z', updated_at_utc: '2026-12-18T10:00:00Z', error: null,
      asset_id: 9, expected_version: 2, added_count: null, file_count: null, row_version: null, retryable_units: [],
    })

    expect('added_count' in receipt && receipt.added_count).toBeNull()
  })
})
