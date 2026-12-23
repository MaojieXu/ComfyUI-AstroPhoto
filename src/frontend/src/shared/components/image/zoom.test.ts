import { expect, it } from 'vitest'
import {
  anchoredPan, clampPan, fitZoom, panBounds, sharedPanBounds, stepZoom, zoomAtMost, zoomLabel, zoomScale,
} from './zoom'

it('formats absolute integer magnification and reduction ratios', () => {
  expect(zoomLabel(1)).toBe('1:1')
  expect(zoomLabel(22)).toBe('22:1')
  expect(zoomLabel(-6)).toBe('1:6')
  expect(zoomLabel(-20)).toBe('1:20')
  expect(zoomScale(1)).toBe(1)
  expect(zoomScale(22)).toBe(22)
  expect(zoomScale(-6)).toBeCloseTo(1 / 6)
})

it('steps through PixInsight style integer zoom levels without crossing zero', () => {
  expect(stepZoom(-6, 1)).toBe(-5)
  expect(stepZoom(-2, 1)).toBe(1)
  expect(stepZoom(1, 1)).toBe(2)
  expect(stepZoom(31, 1)).toBe(32)
  expect(stepZoom(32, 1)).toBe(33)
  expect(stepZoom(64, 1)).toBe(64)
  expect(stepZoom(2, -1)).toBe(1)
  expect(stepZoom(1, -1)).toBe(-2)
  expect(stepZoom(-2, -1)).toBe(-3)
  expect(stepZoom(-64, -1)).toBe(-64)
})

it('selects the largest legal ratio that fits, extending reduction for narrow panes', () => {
  expect(fitZoom(100)).toBe(64)
  expect(fitZoom(2.75)).toBe(2)
  expect(fitZoom(2)).toBe(2)
  expect(fitZoom(1.999)).toBe(1)
  expect(fitZoom(0.99)).toBe(-2)
  expect(fitZoom(0.777)).toBe(-2)
  expect(fitZoom(1 / 6)).toBe(-6)
  expect(fitZoom(1 / 6.3)).toBe(-7)
  expect(fitZoom(0.001)).toBe(-1000)
  expect(stepZoom(-1000, 1)).toBe(-999)
  expect(stepZoom(-1000, -1)).toBe(-1000)
})

it('keeps the image coordinate under an anchor fixed while zooming', () => {
  const previousScale = 2
  const nextScale = 4
  const offset = { x: 20, y: -10 }
  const next = anchoredPan({ x: 10, y: 4 }, previousScale, nextScale, offset)
  expect(next.x).toBe(0)
  expect(next.y).toBe(18)
  expect((offset.x - next.x) / nextScale).toBeCloseTo((offset.x - 10) / previousScale)
  expect((offset.y - next.y) / nextScale).toBeCloseTo((offset.y - 4) / previousScale)
})

it('clamps panning inside one or both panes', () => {
  expect(panBounds({ width: 1000, height: 200 }, { width: 400, height: 500 })).toEqual({ x: 300, y: 0 })
  expect(clampPan({ x: 500, y: 20 }, { x: 300, y: 0 })).toEqual({ x: 300, y: 0 })
  const wide = { x: 300, y: 0 }
  const tall = { x: 0, y: 80 }
  const target = clampPan({ x: 500, y: -200 }, sharedPanBounds([wide, tall]))
  expect(clampPan(target, wide).x).toBe(300)
  expect(Math.abs(clampPan(target, wide).y)).toBe(0)
  expect(clampPan(target, tall)).toEqual({ x: 0, y: -80 })
})

it('handles invalid fit scales without throwing', () => {
  expect(zoomAtMost(0)).toBe(1)
  expect(zoomAtMost(Number.NaN)).toBe(1)
})
