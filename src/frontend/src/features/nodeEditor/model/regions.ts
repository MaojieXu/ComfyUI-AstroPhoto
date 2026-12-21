import type { Field, Rect, RegionReport, Size } from '@/contracts/nodeEditor'
import { dragRect, type Handle, type Point } from '../geometry/coordinates'

export const REGION_SIDE = 32
export type RegionOverride = Record<string, string | number>

export type Region = {
  x: number
  y: number
  width: number
  height: number
  enabled?: boolean
  override?: RegionOverride
}

export type { RegionReport } from '@/contracts/nodeEditor'

export type OverrideKey = keyof RegionOverride
export type ChannelMode = 'linked' | 'independent'
export type RegionReportState = 'pending' | 'accepted' | 'partial' | 'disabled' | 'rejected'

type AxisGrid = { side: number; starts: number[] }
const CORNERS = new Set<Handle>(['nw', 'ne', 'se', 'sw'])

function record(value: unknown): Record<string, unknown> | undefined {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
    ? value as Record<string, unknown>
    : undefined
}

function integer(value: unknown): value is number {
  return typeof value === 'number' && Number.isSafeInteger(value)
}

function finite(value: unknown): value is number {
  return typeof value === 'number' && Number.isFinite(value)
}

export function isRegion(value: unknown): value is Region {
  const item = record(value)
  if (!item) return false
  return integer(item.x) && integer(item.y)
    && integer(item.width) && item.width > 0
    && integer(item.height) && item.height > 0
}

function regionOverride(value: unknown): RegionOverride | undefined {
  const item = record(value)
  if (!item) return undefined
  const override: RegionOverride = {}
  for (const [key, value] of Object.entries(item)) {
    if (typeof value === 'string' || finite(value)) override[key] = value
  }
  return Object.keys(override).length ? override : undefined
}

export function readRegions(value: unknown): Region[] {
  if (!Array.isArray(value)) return []
  const regions: Region[] = []
  for (const entry of value) {
    if (!isRegion(entry)) continue
    const source = entry as Region & Record<string, unknown>
    const region: Region = {
      x: entry.x,
      y: entry.y,
      width: entry.width,
      height: entry.height,
    }
    if (typeof source.enabled === 'boolean') region.enabled = source.enabled
    const override = regionOverride(source.override)
    if (override) region.override = override
    regions.push(region)
  }
  return regions
}

export function gridSizeFromFields(fields: readonly Field[], id?: string | null): number | undefined {
  const field = fields.find(item => item.id === id)
  if (!field) return undefined
  const value = finite(field.value) ? field.value : finite(field.default) ? field.default : undefined
  return value !== undefined && value >= 1 ? Math.floor(value) : undefined
}

export function channelModeFromFields(fields: readonly Field[], id: string): ChannelMode | undefined {
  const field = fields.find(item => item.id === id)
  if (!field) return undefined
  if (field.value === 'linked' || field.value === 'independent') return field.value
  if (field.default === 'linked' || field.default === 'independent') return field.default
  return 'linked'
}

export function axisGrid(length: number, count: number, requested = REGION_SIDE): AxisGrid {
  const extent = Math.max(0, Math.floor(length))
  const wanted = Math.max(1, Math.floor(count))
  const n = Math.min(wanted, extent)
  if (n === 0) return { side: 0, starts: [] }
  const side = Math.min(requested, Math.floor(extent / n))
  if (n === 1) return { side, starts: [0] }
  const starts = Array.from({ length: n }, (_, index) =>
    Math.round(index * (extent - side) / (n - 1)))
  return { side, starts: [...new Set(starts)] }
}

export function autoGrid([width, height]: Size, count: number, requested?: Size): Region[] {
  const horizontal = axisGrid(width, count, requested?.[0])
  const vertical = axisGrid(height, count, requested?.[1])
  const regions: Region[] = []
  for (const y of vertical.starts) {
    for (const x of horizontal.starts) {
      regions.push({ x, y, width: horizontal.side, height: vertical.side })
    }
  }
  return regions
}

function clamp(value: number, max: number): number {
  return Math.max(0, Math.min(value, max))
}

export function pointRegion(
  [pointX, pointY]: readonly [number, number],
  [width, height]: Size,
  defaultSize: Size = [REGION_SIDE, REGION_SIDE],
): Region {
  const wantedWidth = Number.isFinite(defaultSize[0]) ? Math.floor(defaultSize[0]) : REGION_SIDE
  const wantedHeight = Number.isFinite(defaultSize[1]) ? Math.floor(defaultSize[1]) : REGION_SIDE
  const boxWidth = Math.min(Math.max(1, width), Math.max(1, wantedWidth))
  const boxHeight = Math.min(Math.max(1, height), Math.max(1, wantedHeight))
  const x = clamp(Math.round(pointX - boxWidth / 2), Math.max(0, width - boxWidth))
  const y = clamp(Math.round(pointY - boxHeight / 2), Math.max(0, height - boxHeight))
  return { x, y, width: boxWidth, height: boxHeight }
}

function validRect([x, y, width, height]: Rect, [imageWidth, imageHeight]: Size): boolean {
  return Number.isSafeInteger(x) && Number.isSafeInteger(y)
    && Number.isSafeInteger(width) && Number.isSafeInteger(height)
    && x >= 0 && y >= 0 && width >= 1 && height >= 1
    && x + width <= imageWidth && y + height <= imageHeight
}

function constrainedCornerRect(region: Region, handle: Handle, [dx, dy]: Point, size: Size): Rect {
  const [x, y, width, height] = rectOf(region)
  const west = handle.includes('w')
  const north = handle.includes('n')
  const anchorX = west ? x + width : x
  const anchorY = north ? y + height : y
  const targetX = (west ? x : x + width) + dx
  const targetY = (north ? y : y + height) + dy
  const rawWidth = (west ? -1 : 1) * (targetX - anchorX)
  const rawHeight = (north ? -1 : 1) * (targetY - anchorY)
  const maxWidth = west ? anchorX : size[0] - anchorX
  const maxHeight = north ? anchorY : size[1] - anchorY
  const ratio = width / height
  const minScale = Math.max(1 / width, 1 / height)
  const maxScale = Math.max(minScale, Math.min(maxWidth / width, maxHeight / height))
  const projection = (rawWidth * width + rawHeight * height) / (width * width + height * height)
  const scale = Math.max(minScale, Math.min(projection, maxScale))
  let nextWidth = Math.max(1, Math.round(width * scale))
  let nextHeight = Math.max(1, Math.round(nextWidth / ratio))
  if (nextWidth > maxWidth || nextHeight > maxHeight) {
    const fit = Math.min(maxWidth / width, maxHeight / height)
    nextWidth = Math.max(1, Math.min(Math.floor(maxWidth), Math.round(width * fit)))
    nextHeight = Math.max(1, Math.min(Math.floor(maxHeight), Math.round(nextWidth / ratio)))
    if (nextHeight > maxHeight) {
      nextHeight = Math.max(1, Math.floor(maxHeight))
      nextWidth = Math.max(1, Math.min(Math.floor(maxWidth), Math.round(nextHeight * ratio)))
    }
  }
  const nextX = west ? anchorX - nextWidth : anchorX
  const nextY = north ? anchorY - nextHeight : anchorY
  return [nextX, nextY, nextWidth, nextHeight]
}

function constrainedEdgeRect(region: Region, handle: Handle, [dx, dy]: Point, size: Size): Rect {
  const [x, y, width, height] = rectOf(region)
  const ratio = width / height
  if (handle === 'e' || handle === 'w') {
    const west = handle === 'w'
    const anchorX = west ? x + width : x
    const targetX = (west ? x : x + width) + dx
    const maxWidth = west ? anchorX : size[0] - anchorX
    const centerY = y + height / 2
    const maxHeight = Math.max(1, 2 * Math.min(centerY, size[1] - centerY))
    let nextWidth = Math.max(1, Math.min(Math.floor(maxWidth), Math.round((west ? -1 : 1) * (targetX - anchorX))))
    let nextHeight = Math.max(1, Math.round(nextWidth / ratio))
    if (nextHeight > maxHeight) {
      nextHeight = Math.max(1, Math.floor(maxHeight))
      nextWidth = Math.max(1, Math.min(Math.floor(maxWidth), Math.round(nextHeight * ratio)))
      if (nextWidth > maxWidth) {
        nextWidth = Math.max(1, Math.floor(maxWidth))
        nextHeight = Math.max(1, Math.min(Math.floor(maxHeight), Math.round(nextWidth / ratio)))
      }
    }
    const nextX = west ? anchorX - nextWidth : anchorX
    const nextY = clamp(Math.round(centerY - nextHeight / 2), Math.max(0, size[1] - nextHeight))
    return [nextX, nextY, nextWidth, nextHeight]
  }
  const north = handle === 'n'
  const anchorY = north ? y + height : y
  const targetY = (north ? y : y + height) + dy
  const maxHeight = north ? anchorY : size[1] - anchorY
  const centerX = x + width / 2
  const maxWidth = Math.max(1, 2 * Math.min(centerX, size[0] - centerX))
  let nextHeight = Math.max(1, Math.min(Math.floor(maxHeight), Math.round((north ? -1 : 1) * (targetY - anchorY))))
  let nextWidth = Math.max(1, Math.round(nextHeight * ratio))
  if (nextWidth > maxWidth) {
    nextWidth = Math.max(1, Math.floor(maxWidth))
    nextHeight = Math.max(1, Math.min(Math.floor(maxHeight), Math.round(nextWidth / ratio)))
    if (nextHeight > maxHeight) {
      nextHeight = Math.max(1, Math.floor(maxHeight))
      nextWidth = Math.max(1, Math.min(Math.floor(maxWidth), Math.round(nextHeight * ratio)))
    }
  }
  const nextY = north ? anchorY - nextHeight : anchorY
  const nextX = clamp(Math.round(centerX - nextWidth / 2), Math.max(0, size[0] - nextWidth))
  return [nextX, nextY, nextWidth, nextHeight]
}

export function dragRegion(
  region: Region,
  handle: Handle,
  delta: Point,
  size: Size,
  preserveRatio = false,
): Region {
  const box = handle !== 'move' && preserveRatio
    ? (CORNERS.has(handle)
      ? constrainedCornerRect(region, handle, delta, size)
      : constrainedEdgeRect(region, handle, delta, size))
    : dragRect(rectOf(region), handle, delta, size)
  return withGeometry(region, box)
}

export function resizeRegionGeometry(
  region: Region,
  column: 2 | 3,
  value: number,
  size: Size,
  preserveRatio = false,
): Rect | undefined {
  if (!Number.isSafeInteger(value) || value < 1) return undefined
  const [x, y, width, height] = rectOf(region)
  let nextWidth = column === 2 ? value : width
  let nextHeight = column === 3 ? value : height
  if (preserveRatio) {
    if (column === 2) nextHeight = Math.max(1, Math.round(value * height / width))
    else nextWidth = Math.max(1, Math.round(value * width / height))
  }
  const next: Rect = [x, y, nextWidth, nextHeight]
  return validRect(next, size) ? next : undefined
}

export function applySizeCentered(
  regions: readonly Region[],
  width: number,
  height: number,
  size: Size,
): Region[] | undefined {
  if (!Number.isSafeInteger(width) || !Number.isSafeInteger(height)
    || width < 1 || height < 1 || width > size[0] || height > size[1]) return undefined
  const next: Region[] = []
  for (const region of regions) {
    const centerX = region.x + region.width / 2
    const centerY = region.y + region.height / 2
    const left = centerX - width / 2
    const top = centerY - height / 2
    if (left < 0 || top < 0 || left + width > size[0] || top + height > size[1]) return undefined
    const box: Rect = [Math.round(left), Math.round(top), width, height]
    if (!validRect(box, size)) return undefined
    next.push(withGeometry(region, box))
  }
  return next
}

export function rectOf(region: Region): Rect {
  return [region.x, region.y, region.width, region.height]
}

export function sameRect(left: Rect, right: Rect): boolean {
  return left.every((value, index) => value === right[index])
}

export function withGeometry(region: Region, [x, y, width, height]: Rect): Region {
  return { ...region, x, y, width, height }
}

export function withEnabled(region: Region, enabled: boolean): Region {
  const next = { ...region }
  if (enabled) delete next.enabled
  else next.enabled = false
  return next
}

export function withOverride<K extends OverrideKey>(
  region: Region,
  key: K,
  value: RegionOverride[K] | undefined,
): Region {
  const override: RegionOverride = { ...region.override }
  if (value === undefined) delete override[key]
  else override[key] = value
  const next = { ...region }
  if (Object.keys(override).length) next.override = override
  else delete next.override
  return next
}

export function withoutOverride(region: Region): Region {
  const next = { ...region }
  delete next.override
  return next
}

export function regionReportState(report: RegionReport | undefined): RegionReportState {
  if (!report) return 'pending'
  if (report.reason === 'disabled') return 'disabled'
  const accepted = report.accepted.filter(Boolean).length
  if (accepted > 0 && accepted < report.accepted.length) return 'partial'
  return accepted > 0 ? 'accepted' : 'rejected'
}

export function replaceRegion(regions: readonly Region[], index: number, region: Region): Region[] {
  return regions.map((item, itemIndex) => itemIndex === index ? region : item)
}
