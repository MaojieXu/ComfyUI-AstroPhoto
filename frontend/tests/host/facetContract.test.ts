import { expect, test } from 'vitest';
import { validFacetRecord } from '../../src/features/assets/assetFacets';

const base = { equipment_train_id: null, equipment_snapshot: null, filter_id: null, filter_state: 'unknown',
  filter_snapshot: null, extensions: [], workspace_ids: ['external'] };

test('facet contract preserves explicit unknown while rejecting missing or inconsistent fields', () => {
  expect(validFacetRecord({ ...base, asset_type: 'master_frame', master_type: 'unknown' })).toBe(true);
  expect(validFacetRecord({ ...base, asset_type: 'master_frame', master_type: null })).toBe(false);
  expect(validFacetRecord({ ...base, asset_type: 'master_frame' })).toBe(false);
  expect(validFacetRecord({ ...base, asset_type: 'subframe_collection', frame_type: 'light', calibration_state: 'unknown' })).toBe(true);
  expect(validFacetRecord({ ...base, asset_type: 'subframe_collection', calibration_state: 'unknown' })).toBe(false);
  expect(validFacetRecord({ ...base, asset_type: 'video', filter_state: 'selected' })).toBe(false);
});
