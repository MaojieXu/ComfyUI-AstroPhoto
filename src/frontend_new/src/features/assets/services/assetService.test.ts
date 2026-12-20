import { describe, expect, it } from 'vitest'
import { assetQueryPath } from './assetService'

describe('asset query serialization', () => {
  it('encodes multi-select filters as one comma-separated query value', () => {
    const query = assetQueryPath({
      media_type: ['sequence', 'image'],
      calibration_state: ['uncalibrated', 'undeclared'],
      frame_type: ['light', 'dark_flat'],
      role: ['capture'],
      origin: 'imported',
      camera_id: 4,
      primary_optics_id: 6,
      equipment_setup_id: 3,
      project_id: 6,
      project_folder_id: 9,
      filter_id: [7, 8],
      captured_from: '2026-12-18T00:00:00.000Z',
      captured_before: '2026-12-19T00:00:00.000Z',
      q: 'NGC 7000',
      sort: 'captured',
      direction: 'desc',
      limit: 50,
    })
    const params = new URLSearchParams(query.split('?', 2)[1])
    expect(query.startsWith('/assets?')).toBe(true)
    expect(params.get('media_type')).toBe('sequence,image')
    expect(params.get('frame_type')).toBe('light,dark_flat')
    expect(params.get('role')).toBe('capture')
    expect(params.get('origin')).toBe('imported')
    expect(params.get('calibration_state')).toBe('uncalibrated,undeclared')
    expect(params.get('q')).toBe('NGC 7000')
    expect(params.get('camera_id')).toBe('4')
    expect(params.get('primary_optics_id')).toBe('6')
    expect(params.get('equipment_setup_id')).toBe('3')
    expect(params.get('project_id')).toBe('6')
    expect(params.get('project_folder_id')).toBe('9')
    expect(params.get('filter_id')).toBe('7,8')
    expect(params.get('captured_from')).toBe('2026-12-18T00:00:00.000Z')
    expect(params.get('captured_before')).toBe('2026-12-19T00:00:00.000Z')
    expect(params.get('sort')).toBe('captured')
    expect(params.get('direction')).toBe('desc')
    expect(params.get('limit')).toBe('50')
  })

  it('omits empty and absent filters', () => {
    expect(assetQueryPath({ q: '', media_type: undefined })).toBe('/assets')
  })
})
