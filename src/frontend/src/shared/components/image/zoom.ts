export const MAX_MAGNIFICATION = 64
export const MAX_REDUCTION = 64

const EPSILON = 1e-9

export type ZoomLevel = number
export type ZoomDirection = -1 | 1
export type ZoomPoint = { x: number; y: number }
export type ZoomSize = { width: number; height: number }
export type PanBounds = { x: number; y: number }

export function zoomScale(level: ZoomLevel): number {
  return level > 0 ? level : 1 / -level
}

export function zoomLabel(level: ZoomLevel): string {
  return level > 0 ? `${level}:1` : `1:${-level}`
}

/** Largest supported integer ratio whose scale does not exceed the available scale. */
export function zoomAtMost(scale: number): ZoomLevel {
  if (!Number.isFinite(scale) || scale <= 0) return 1
  if (scale >= 1) {
    return Math.min(MAX_MAGNIFICATION, Math.max(1, Math.floor(scale + EPSILON)))
  }
  return -Math.max(2, Math.ceil(1 / scale - EPSILON))
}

export function fitZoom(rawScale: number): ZoomLevel {
  return zoomAtMost(rawScale)
}

export function stepZoom(level: ZoomLevel, direction: ZoomDirection, maxReduction = MAX_REDUCTION): ZoomLevel {
  const current = level === 0 || level === -1 ? 1 : level
  if (direction > 0) {
    if (current < 0) return current === -2 ? 1 : current + 1
    return current >= MAX_MAGNIFICATION ? MAX_MAGNIFICATION : current + 1
  }
  if (current > 1) return current - 1
  if (current === 1) return -2
  return -current >= maxReduction ? current : current - 1
}

export function panBounds(plane: ZoomSize, pane: ZoomSize): PanBounds {
  return {
    x: Math.max(0, (plane.width - pane.width) / 2),
    y: Math.max(0, (plane.height - pane.height) / 2),
  }
}

export function sharedPanBounds(bounds: PanBounds[]): PanBounds {
  return {
    x: Math.max(0, ...bounds.map(bound => bound.x)),
    y: Math.max(0, ...bounds.map(bound => bound.y)),
  }
}

export function clampPan(pan: ZoomPoint, bounds: PanBounds): ZoomPoint {
  return {
    x: Math.min(bounds.x, Math.max(-bounds.x, pan.x)),
    y: Math.min(bounds.y, Math.max(-bounds.y, pan.y)),
  }
}

export function anchoredPan(
  pan: ZoomPoint,
  previousScale: number,
  nextScale: number,
  offset: ZoomPoint,
): ZoomPoint {
  const ratio = nextScale / previousScale
  return {
    x: pan.x * ratio + offset.x * (1 - ratio),
    y: pan.y * ratio + offset.y * (1 - ratio),
  }
}
