import type { Picture, Rect } from '@/contracts/nodeEditor'
import type { PixelFrame } from '@/contracts/pixelFrame'

const TILE_SIZE = 256
const TILE_BUDGET_BYTES = 32 * 1024 * 1024
const MAX_TILE_REQUESTS = 2

export type TileSource = NonNullable<Picture['loadView']>
export type ViewTile = {
  key: string
  level: number
  rect: Rect
  placement: Rect
  distance: number
}
type CachedTile = ViewTile & { sourceId: number; pixels: PixelFrame }
type ViewPlan = {
  loadPixels: TileSource
  sourceId: number
  area: Rect
  pendingTiles: Map<string, ViewTile>
  paint: (tile: CachedTile) => void
  failed: (key: string) => void
}

const sourceIds = new WeakMap<Picture, number>()
let nextSourceId = 0

function resolvePictureId(picture: Picture) {
  let id = sourceIds.get(picture)
  if (id === undefined) {
    id = ++nextSourceId
    sourceIds.set(picture, id)
  }
  return id
}

export function hasOverlap(first: Rect, second: Rect) {
  return first[0] < second[0] + second[2] && first[1] < second[1] + second[3]
    && second[0] < first[0] + first[2] && second[1] < first[1] + first[3]
}

/** Use the same absolute level grid in both panes, including partial edges. */
export function selectVisibleTiles(frame: Picture, scale: number, area: Rect, dpr: number, focus?: [number, number]): ViewTile[] {
  if (!frame.loadView || !scale) return []
  const [w, h] = frame.original
  const ratio = Math.min(1, scale * dpr)
  if (Math.ceil(w * ratio) <= frame.width && Math.ceil(h * ratio) <= frame.height) return []
  const level = Math.min(6, Math.max(0, Math.floor(-Math.log2(ratio))))
  const width = Math.ceil(w / (2 ** level))
  const height = Math.ceil(h / (2 ** level))
  const [x, y, dx, dy] = area
  const left = Math.floor(x * width / w / TILE_SIZE) * TILE_SIZE
  const top = Math.floor(y * height / h / TILE_SIZE) * TILE_SIZE
  const right = Math.min(width, Math.ceil((x + dx) * width / w))
  const bottom = Math.min(height, Math.ceil((y + dy) * height / h))
  const [cx, cy] = focus ?? [x + dx / 2, y + dy / 2]
  const id = resolvePictureId(frame)
  const tiles: ViewTile[] = []
  for (let row = top; row < bottom; row += TILE_SIZE) {
    for (let col = left; col < right; col += TILE_SIZE) {
      const rect: Rect = [col, row, Math.min(TILE_SIZE, width - col), Math.min(TILE_SIZE, height - row)]
      const placement: Rect = [col * w / width, row * h / height, rect[2] * w / width, rect[3] * h / height]
      const horizontalGap = Math.max(0, col - cx * width / w, cx * width / w - col - rect[2])
      const verticalGap = Math.max(0, row - cy * height / h, cy * height / h - row - rect[3])
      tiles.push({ key: [id, level, col, row].join('/'), level, rect, placement, distance: Math.hypot(horizontalGap, verticalGap) })
    }
  }
  return tiles.sort((a, b) => a.distance - b.distance)
}

/** A single inspector owns both panes. A source function captures one exact render request. */
export class InspectorTiles {
  private readonly views = new Map<symbol, ViewPlan>()
  private readonly cachedTiles = new Map<string, CachedTile>()
  private readonly activeRequests = new Map<AbortController, ViewTile[]>()
  private isScheduled = false
  private usedBytes = 0

  constructor(private readonly budgetBytes = TILE_BUDGET_BYTES) {}

  update(owner: symbol, frame: Picture, area: Rect, tiles: ViewTile[], paint: ViewPlan['paint'], failed: ViewPlan['failed']) {
    if (!frame.loadView) return
    const id = resolvePictureId(frame)
    const pendingTiles = new Map(tiles.map(tile => [tile.key, tile]))
    this.views.set(owner, { loadPixels: frame.loadView, sourceId: id, area, pendingTiles, paint, failed })
    // Coarse fallback first, then any sharper pixels still covering this viewport.
    const available = Array.from(this.cachedTiles.values())
      .filter(tile => tile.sourceId === id && hasOverlap(tile.placement, area))
      .sort((a, b) => b.level - a.level)
    for (const tile of available) {
      pendingTiles.delete(tile.key)
      this.cachedTiles.delete(tile.key)
      this.cachedTiles.set(tile.key, tile)
      paint(tile)
    }
    this.schedule()
  }

  remove(owner: symbol) {
    this.views.delete(owner)
    this.schedule()
  }

  clear() {
    this.views.clear()
    for (const tileController of this.activeRequests.keys()) tileController.abort()
    this.cachedTiles.clear()
    this.usedBytes = 0
  }

  readPixel(frame: Picture, x: number, y: number) {
    if (!frame.loadView) return
    const col = Math.floor(x / TILE_SIZE) * TILE_SIZE
    const row = Math.floor(y / TILE_SIZE) * TILE_SIZE
    const tile = this.cachedTiles.get([resolvePictureId(frame), 0, col, row].join('/'))
    if (!tile) return
    const { pixelBytes, width, channels } = tile.pixels
    const start = ((y - row) * width + x - col) * channels
    return 'Uint8 ' + pixelBytes.subarray(start, start + channels).join(' / ')
  }

  private store(loadedTile: CachedTile) {
    const size = loadedTile.pixels.pixelBytes.byteLength
    if (size > this.budgetBytes) return
    const views = Array.from(this.views.values())
    while (this.usedBytes + size > this.budgetBytes) {
      const retainedTiles = Array.from(this.cachedTiles.values())
      const victim = retainedTiles.find(tile => !views.some(pane => pane.sourceId === tile.sourceId && hasOverlap(pane.area, tile.placement)))
        ?? retainedTiles[0]
      if (!victim) break
      this.usedBytes -= victim.pixels.pixelBytes.byteLength
      this.cachedTiles.delete(victim.key)
    }
    this.cachedTiles.set(loadedTile.key, loadedTile)
    this.usedBytes += size
  }

  // Batch Vue's before/after updates before deciding which requests are obsolete.
  private schedule() {
    if (this.isScheduled) return
    this.isScheduled = true
    queueMicrotask(() => {
      this.isScheduled = false
      const views = Array.from(this.views.values())
      const activeKeys = new Set<string>()
      for (const [tileController, tiles] of this.activeRequests) {
        for (const tile of tiles) activeKeys.add(tile.key)
        if (!tiles.some(tile => views.some(pane => pane.pendingTiles.has(tile.key)))) tileController.abort()
      }
      while (this.activeRequests.size < MAX_TILE_REQUESTS) {
        let next: ViewTile | undefined
        let selected: ViewPlan | undefined
        for (const pane of views) {
          for (const tile of pane.pendingTiles.values()) {
            if (activeKeys.has(tile.key)) continue
            if (!next || tile.distance < next.distance) { next = tile; selected = pane }
            break
          }
        }
        if (!next || !selected) break
        // Adjacent rows are contiguous in the response. Limit a request to two
        // visible tiles so a slow strip cannot hold up an entire pane.
        const primary = next
        const adjacent = Array.from(selected.pendingTiles.values()).find(tile =>
          !activeKeys.has(tile.key) && tile.rect[0] === primary.rect[0]
          && Math.abs(tile.rect[1] - primary.rect[1]) === TILE_SIZE)
        const tiles = adjacent ? [primary, adjacent].sort((a, b) => a.rect[1] - b.rect[1]) : [primary]
        for (const tile of tiles) activeKeys.add(tile.key)
        const tileController = new AbortController()
        this.activeRequests.set(tileController, tiles)
        void this.request(selected.loadPixels, tiles, tileController)
      }
    })
  }

  private async request(loadPixels: TileSource, tiles: ViewTile[], tileController: AbortController) {
    const { signal } = tileController
    const [left, top, width, height] = tiles[0].rect
    const rows = height + (tiles[1]?.rect[3] ?? 0)
    try {
      const strip = await loadPixels([left, top, width, rows], signal, tiles[0].level)
      if (signal.aborted) return
      for (const tile of tiles) {
        const recipients = Array.from(this.views.values()).filter(pane => pane.pendingTiles.has(tile.key))
        if (!recipients.length) continue
        const start = (tile.rect[1] - top) * width * strip.channels
        const end = start + tile.rect[3] * width * strip.channels
        // Slices own their bytes so evicting either half really frees that memory.
        const pixels = tiles.length === 1 ? strip : { ...strip, height: tile.rect[3], pixelBytes: strip.pixelBytes.slice(start, end) }
        const loadedTile = { ...tile, pixels, sourceId: recipients[0].sourceId }
        this.store(loadedTile)
        for (const pane of recipients) {
          pane.pendingTiles.delete(tile.key)
          pane.paint(loadedTile)
        }
      }
    } catch {
      if (!signal.aborted) {
        for (const pane of this.views.values()) {
          for (const tile of tiles) {
            if (pane.pendingTiles.delete(tile.key)) pane.failed(tile.key)
          }
        }
      }
    } finally {
      this.activeRequests.delete(tileController)
      this.schedule()
    }
  }
}
