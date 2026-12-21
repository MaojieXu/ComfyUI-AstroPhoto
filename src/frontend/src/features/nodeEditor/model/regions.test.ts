import { describe, expect, it } from 'vitest'
import type { Field, RegionReport } from '@/contracts/nodeEditor'
import {
  applySizeCentered, axisGrid, autoGrid, channelModeFromFields, dragRegion, gridSizeFromFields,
  pointRegion, readRegions, regionReportState, resizeRegionGeometry,
  withEnabled, withGeometry, withOverride, withoutOverride,
} from './regions'

describe('region layout', () => {
  it('uses per-axis count and availability for a 32 by 32 image', () => {
    expect(axisGrid(32, 12)).toEqual({
      side: 2,
      starts: [0, 3, 5, 8, 11, 14, 16, 19, 22, 25, 27, 30],
    })
    const regions = autoGrid([32, 32], 12)
    expect(regions).toHaveLength(144)
    expect(regions[0]).toEqual({ x: 0, y: 0, width: 2, height: 2 })
    expect(regions.at(-1)).toEqual({ x: 30, y: 30, width: 2, height: 2 })
    expect(new Set(regions.map(({ x, y }) => `${x},${y}`)).size).toBe(144)
  })

  it('uses one start for a single sample and caps each side at 32', () => {
    expect(axisGrid(100, 1)).toEqual({ side: 32, starts: [0] })
    expect(axisGrid(100, 3)).toEqual({ side: 32, starts: [0, 34, 68] })
    expect(axisGrid(1, 12)).toEqual({ side: 1, starts: [0] })
  })

  it('reads grid_size from the current field value or default', () => {
    const base: Field = {
      id: 'grid_size', label: 'Grid size', kind: 'number', default: 12, value: 4, disabled: false,
    }
    expect(gridSizeFromFields([base], base.id)).toBe(4)
    expect(gridSizeFromFields([{ ...base, value: Number.NaN }], base.id)).toBe(12)
    expect(gridSizeFromFields([])).toBeUndefined()
  })

  it('creates a clamped 32 by 32 box around a click', () => {
    expect(pointRegion([2, 2], [100, 100])).toEqual({ x: 0, y: 0, width: 32, height: 32 })
    expect(pointRegion([50, 50], [100, 100])).toEqual({ x: 34, y: 34, width: 32, height: 32 })
    expect(pointRegion([100, 100], [20, 40])).toEqual({ x: 0, y: 8, width: 20, height: 32 })
  })

  it('does not apply the manual 32 pixel size to the automatic grid', () => {
    expect(axisGrid(100, 4)).toEqual({ side: 25, starts: [0, 25, 50, 75] })
    expect(pointRegion([50, 50], [100, 100])).toEqual({ x: 34, y: 34, width: 32, height: 32 })
    expect(pointRegion([50, 50], [100, 100], [48, 20])).toEqual({ x: 26, y: 40, width: 48, height: 20 })
    expect(pointRegion([50, 50], [30, 30], [48, 20])).toEqual({ x: 0, y: 10, width: 30, height: 20 })
  })

  it('resizes corners proportionally while keeping the opposite corner fixed', () => {
    const region = { x: 50, y: 50, width: 30, height: 40, enabled: false, override: { method: 'mad' } }
    expect(dragRegion(region, 'se', [15, 20], [200, 200], true)).toEqual({
      x: 50, y: 50, width: 45, height: 60, enabled: false, override: { method: 'mad' },
    })
    expect(dragRegion(region, 'nw', [-15, -20], [200, 200], true)).toEqual({
      x: 35, y: 30, width: 45, height: 60, enabled: false, override: { method: 'mad' },
    })
    expect(dragRegion(region, 'se', [15, 20], [200, 200], false)).toEqual({
      x: 50, y: 50, width: 45, height: 60, enabled: false, override: { method: 'mad' },
    })
    expect(dragRegion(region, 'e', [15, 0], [200, 200], true)).toEqual({
      x: 50, y: 40, width: 45, height: 60, enabled: false, override: { method: 'mad' },
    })
    const free = dragRegion(region, 'se', [10, 0], [200, 200], false)
    expect(free).toMatchObject({ x: 50, y: 50, width: 40, height: 40 })
    const bounded = dragRegion(region, 'se', [70, 10], [100, 100], false)
    expect(bounded.width + bounded.x).toBeLessThanOrEqual(100)
    expect(bounded.height + bounded.y).toBeLessThanOrEqual(100)
  })

  it('keeps ratio and bounds when width or height fields change', () => {
    const region = { x: 10, y: 20, width: 30, height: 40 }
    expect(resizeRegionGeometry(region, 2, 60, [200, 200], true)).toEqual([10, 20, 60, 80])
    expect(resizeRegionGeometry(region, 3, 20, [200, 200], true)).toEqual([10, 20, 15, 20])
    expect(resizeRegionGeometry(region, 2, 70, [100, 100], true)).toBeUndefined()
    expect(resizeRegionGeometry(region, 2, 0, [200, 200], false)).toBeUndefined()
    expect(resizeRegionGeometry(region, 2, 30.5, [200, 200], false)).toBeUndefined()
  })

  it('applies one size to all regions around their centers atomically', () => {
    const first = { x: 10, y: 20, width: 20, height: 20, enabled: false, override: { method: 'mad' } }
    const second = { x: 50, y: 40, width: 40, height: 20 }
    expect(applySizeCentered([first, second], 30, 40, [100, 100])).toEqual([
      { ...first, x: 5, y: 10, width: 30, height: 40 },
      { ...second, x: 55, y: 30, width: 30, height: 40 },
    ])
    expect(applySizeCentered([{ x: 0, y: 0, width: 40, height: 40 }], 41, 40, [100, 100])).toBeUndefined()
    expect(applySizeCentered([first], 0, 40, [100, 100])).toBeUndefined()
  })
})

describe('region records', () => {
  it('keeps valid geometry and known optional fields', () => {
    expect(readRegions([
      { x: 1, y: 2, width: 3, height: 4, enabled: false,
        override: { method: 'mad', sigma_low: 1.5, ignored: null } },
      { x: 1, y: 2, width: 0, height: 4 },
      null,
    ])).toEqual([
      { x: 1, y: 2, width: 3, height: 4, enabled: false,
        override: { method: 'mad', sigma_low: 1.5 } },
    ])
  })

  it('immutably updates geometry, enabled state and sparse overrides', () => {
    const original = { x: 1, y: 2, width: 3, height: 4, enabled: false, override: { method: 'sigma' } }
    const moved = withGeometry(original, [5, 6, 7, 8])
    expect(moved).toEqual({ x: 5, y: 6, width: 7, height: 8, enabled: false, override: { method: 'sigma' } })
    expect(original).toEqual({ x: 1, y: 2, width: 3, height: 4, enabled: false, override: { method: 'sigma' } })

    expect(withEnabled(original, true)).toEqual({
      x: 1, y: 2, width: 3, height: 4, override: { method: 'sigma' },
    })
    expect(withEnabled(moved, false).enabled).toBe(false)

    const removed = withOverride(original, 'method', undefined)
    expect(removed).toEqual({ x: 1, y: 2, width: 3, height: 4, enabled: false })
    expect('override' in removed).toBe(false)
    expect(withOverride(removed, 'iterations', 2)).toEqual({
      x: 1, y: 2, width: 3, height: 4, enabled: false, override: { iterations: 2 },
    })
    const cleared = withoutOverride(original)
    expect(cleared).toEqual({ x: 1, y: 2, width: 3, height: 4, enabled: false })
    expect('override' in cleared).toBe(false)
    expect(original.override).toEqual({ method: 'sigma' })
  })

  it('reads channel modes from field values or defaults', () => {
    const base: Field = {
      id: 'model_channel_mode', label: 'Model mode', kind: 'select', default: 'linked',
      value: 'independent', disabled: false, options: ['linked', 'independent'],
    }
    expect(channelModeFromFields([base], 'model_channel_mode')).toBe('independent')
    expect(channelModeFromFields([{ ...base, value: 'invalid' }], 'model_channel_mode')).toBe('linked')
    expect(channelModeFromFields([{ ...base, value: 'bad', default: 'independent' }], 'model_channel_mode'))
      .toBe('independent')
    expect(channelModeFromFields([base], 'pixel_channel_mode')).toBeUndefined()
  })

  it('classifies original region reports including partial channel acceptance', () => {
    const accepted: RegionReport = {
      index: 1, total: 25, valid: [24, 25, 25], levels: [1, 2, 3],
      dispersion: [0.1, 0.2, 0.3], residual_sigma: [null, 0.4, 0.5],
      accepted: [true, true, true], reason: 'accepted',
    }
    const partial: RegionReport = {
      ...accepted, index: 0, accepted: [true, false, false], reason: 'model_rejection',
    }
    expect(regionReportState(undefined)).toBe('pending')
    expect(regionReportState(accepted)).toBe('accepted')
    expect(regionReportState({ ...accepted, reason: 'fit_limit' })).toBe('accepted')
    expect(regionReportState(partial)).toBe('partial')
    expect(regionReportState({ ...accepted, accepted: [false, false, false], reason: 'linked_model_rejection' }))
      .toBe('rejected')
    expect(regionReportState({ ...partial, reason: 'disabled', accepted: [] })).toBe('disabled')
  })
})
