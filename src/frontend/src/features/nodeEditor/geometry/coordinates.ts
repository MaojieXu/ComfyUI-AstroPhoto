import type { Rect, Size } from '@/contracts/nodeEditor'

export type Point = [number, number]
export const handles = ['nw', 'n', 'ne', 'e', 'se', 's', 'sw', 'w'] as const
export type Handle = typeof handles[number] | 'move'

export function isPoint(value: unknown): value is Point {
  return Array.isArray(value) && value.length === 2 && value.every(Number.isSafeInteger)
}

export function isRect(value: unknown): value is Rect {
  return Array.isArray(value) && value.length === 4 && value.every(Number.isSafeInteger)
}

export function fits(values: Point | Rect, [width, height]: Size): boolean {
  const [x, y] = values
  if (!values.every(Number.isSafeInteger) || x < 0 || y < 0) return false
  if (values.length === 2) return x < width && y < height
  const [, , w, h] = values
  return w > 0 && h > 0 && x + w <= width && y + h <= height
}

function clamp(value: number, max: number): number {
  return Math.max(0, Math.min(value, max))
}

export function pixel([x, y]: Point, [width, height]: Size): Point {
  return [clamp(Math.floor(x), width - 1), clamp(Math.floor(y), height - 1)]
}

export function edge([x, y]: Point, [width, height]: Size): Point {
  return [clamp(Math.round(x), width), clamp(Math.round(y), height)]
}

export function handleCenter([x, y, w, h]: Rect, handle: typeof handles[number]): Point {
  return [
    x + w * (handle.includes('w') ? 0 : handle.includes('e') ? 1 : 0.5),
    y + h * (handle.includes('n') ? 0 : handle.includes('s') ? 1 : 0.5),
  ]
}

export function drawRect([x, y]: Point, [endX, endY]: Point): Rect {
  return [Math.min(x, endX), Math.min(y, endY), Math.abs(endX - x), Math.abs(endY - y)]
}

export function dragRect(box: Rect, handle: Handle, [dx, dy]: Point, size: Size): Rect {
  const [x, y, w, h] = box
  if (handle === 'move') {
    return [clamp(Math.round(x + dx), size[0] - w), clamp(Math.round(y + dy), size[1] - h), w, h]
  }
  const [cx, cy] = handleCenter(box, handle)
  const [px, py] = edge([cx + dx, cy + dy], size)
  const anchorX = handle.includes('w') ? x + w : x
  const anchorY = handle.includes('n') ? y + h : y
  const [left, top, width, height] = drawRect([anchorX, anchorY], [px, py])
  if (handle === 'n' || handle === 's') return [x, top, w, height]
  if (handle === 'e' || handle === 'w') return [left, y, width, h]
  return [left, top, width, height]
}
