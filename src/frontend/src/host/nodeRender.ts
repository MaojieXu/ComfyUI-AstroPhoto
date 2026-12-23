import type { ApiClient } from '@/api/client'
import { isRecord } from '@/api/errors'
import { readPixelFrame } from '@/api/pixelFrame'
import type { DisplayMode, Picture, Rect, RegionReport, Size } from '@/contracts/nodeEditor'

type Port = { id: string; count: number; sequence: boolean; frame?: number; previewable?: boolean }
export type Receipt = {
  canvas_id: number
  node_id: string
  generation: number
  kind: 'output' | 'preview'
  trial: boolean
  type: string
  ports: Port[]
  region_report?: RegionReport[]
  sampling_size?: [number, number]
  parameters: Record<string, unknown>
  parents: Record<string, [string, number, string]>
}
export type Results = Map<string, Receipt>
export type Reference = Pick<Receipt, 'canvas_id' | 'node_id' | 'generation'> & { port: string }
export type ReadImage = (source: Reference, baseline: Reference | undefined, mode: DisplayMode,
  linked: boolean, signal: AbortSignal, viewport?: Size | Rect, level?: number) => ReturnType<ApiClient['binary']>

type ImportTask = { id: number; canvas_id: number; node_id: string }
export function readImportTask(output: unknown): ImportTask | undefined {
  if (!isRecord(output) || !Array.isArray(output.astrophoto_import_task)) return
  const task: unknown = output.astrophoto_import_task[0]
  if (isRecord(task) && typeof task.id === 'number' && Number.isSafeInteger(task.id) && task.id > 0
    && typeof task.canvas_id === 'number' && Number.isSafeInteger(task.canvas_id) && typeof task.node_id === 'string')
    return { id: task.id, canvas_id: task.canvas_id, node_id: task.node_id }
}

function isRegionReport(row: unknown, index: number): row is RegionReport {
  if (!isRecord(row) || row.index !== index || typeof row.reason !== 'string'
    || !Number.isSafeInteger(row.total) || !Array.isArray(row.accepted)) return false
  const channels = row.accepted.length
  return (channels === 1 || channels === 3) && row.accepted.every(value => typeof value === 'boolean')
    && Array.isArray(row.valid) && row.valid.length === channels && row.valid.every(Number.isSafeInteger)
    && [row.levels, row.dispersion, row.residual_sigma].every(values =>
      Array.isArray(values) && values.length === channels && values.every(value => value === null || Number.isFinite(value)))
}

export function readReceipt(output: unknown): Receipt | undefined {
  if (!isRecord(output) || !Array.isArray(output.astrophoto_result)) return
  const item: unknown = output.astrophoto_result[0]
  if (!isRecord(item) || typeof item.node_id !== 'string' || !Number.isSafeInteger(item.generation)
    || !Number.isSafeInteger(item.canvas_id) || typeof item.type !== 'string'
    || (item.kind !== 'preview' && item.kind !== 'output') || !isRecord(item.parameters)
    || !isRecord(item.parents) || !Object.values(item.parents).every(value => Array.isArray(value) && value.length === 3)
    || !Array.isArray(item.ports) || !item.ports.every((p: unknown) => isRecord(p) && typeof p.id === 'string'
      && Number.isInteger(p.count) && typeof p.sequence === 'boolean')) return
  if (item.region_report !== undefined && (!Array.isArray(item.region_report)
    || !item.region_report.every(isRegionReport)
    || !Array.isArray(item.sampling_size) || item.sampling_size.length !== 2
    || !item.sampling_size.every(Number.isSafeInteger))) return
  return item as Receipt
}

export function reference(receipt: Receipt, slot: number, frame: number): Reference | undefined {
  const port = receipt.ports[slot]
  if (!port || (port.sequence && (frame >= port.count || (port.frame !== undefined && port.frame !== frame)))) return
  const { canvas_id, node_id, generation } = receipt
  return { canvas_id, node_id, generation, port: port.sequence ? port.id + '.' + frame : port.id }
}

export async function picture(read: ReadImage, source: Reference, baseline: Reference | undefined,
  mode: DisplayMode, linked: boolean, signal: AbortSignal, formal: boolean, viewport?: Size): Promise<Picture> {
  const response = await read(source, baseline, mode, linked, signal, viewport)
  signal.throwIfAborted()
  const frame = readPixelFrame(response, response.headers.get('X-AstroPhoto-Pixel-Format') !== 'uint8')
  const { headers } = response
  const dimension = (name: string) => {
    const value = Number(headers.get('X-AstroPhoto-' + name))
    if (!Number.isSafeInteger(value) || value < 1) throw new Error('Invalid frame dimensions')
    return value
  }
  const placement = headers.get('X-AstroPhoto-Placement')?.split(',').map(Number)
  const original: Size = [dimension('Original-Width'), dimension('Original-Height')]
  const reduced = frame.data instanceof Uint8Array && (frame.width < original[0] || frame.height < original[1])
  const loadView: Picture['loadView'] = reduced ? async (size, requestSignal, level) => {
    const result = await read(source, baseline, mode, linked, requestSignal, size, level)
    requestSignal.throwIfAborted()
    const pixels = readPixelFrame(result)
    const wrongSize = size.length === 4 ? pixels.width !== size[2] || pixels.height !== size[3]
      : pixels.width > size[0] || pixels.height > size[1]
    if (result.headers.get('X-AstroPhoto-Pixel-Format') !== 'uint8' || pixels.channels !== frame.channels
      || Number(result.headers.get('X-AstroPhoto-Original-Width')) !== original[0]
      || Number(result.headers.get('X-AstroPhoto-Original-Height')) !== original[1]
      || wrongSize) throw new Error('Invalid viewport')
    return pixels
  } : undefined
  if (placement && (placement.length !== 4 || !placement.every(Number.isSafeInteger)))
    throw new Error('Invalid preview')
  return {
    ...frame,
    generation: source.generation, formal, placement: placement as Rect | undefined,
    original, loadView,
    readPixel: frame.data instanceof Uint8Array ? async (x, y, signal) => {
      const result = await read(source, baseline, mode, linked, signal, [x, y, 1, 1])
      signal.throwIfAborted()
      const raw = result.headers.get('X-AstroPhoto-Sample')?.split(',')
      const display = readPixelFrame(result)
      if (raw?.length !== frame.channels || display.data.length !== frame.channels
        || display.width !== 1 || display.height !== 1 || !(display.data instanceof Uint8Array))
        throw new Error('Invalid pixel sample')
      return 'Float32 ' + raw.map(v => Number(v).toPrecision(9)).join(' / ') + ' · uint8 ' + display.data.join(' / ')
    } : undefined,
    independent: headers.get('X-AstroPhoto-Independent') === '1',
  }
}
