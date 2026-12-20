import { mkdirSync, writeFileSync } from 'node:fs'
import { availableParallelism } from 'node:os'
import { dirname } from 'node:path'
import { performance } from 'node:perf_hooks'
import { expect, it } from 'vitest'
import { kinds } from '@/features/equipment/model/equipmentFields'
import { equipmentTree, type Section } from '@/features/equipment/model/equipmentTree'
import { parseDevice, parsePage } from '@/features/equipment/schemas/equipmentSchema'

type Device = {
  id: number
  name: string
  status: 'active'
  product_name: string
  equipment_type: typeof kinds[number]
  row_version: number
}

function pagePayload(size: number) {
  const counts = kinds.map((_, index) => Math.floor((size + kinds.length - 1 - index) / kinds.length))
  let nextId = 1
  return kinds.map((kind, kindIndex) => {
    const items: Device[] = Array.from({ length: counts[kindIndex] }, (_, index) => ({
      id: nextId++,
      name: `${kind} ${index}`,
      status: 'active',
      product_name: 'ASI 2600',
      equipment_type: kind,
      row_version: 1,
    }))
    const payload = { items, total: items.length, next_cursor: null }
    return { kind, payload, text: JSON.stringify(payload) }
  })
}

function summarize(values: number[]) {
  const ordered = [...values].sort((left, right) => left - right)
  const pick = (fraction: number) => {
    const position = (ordered.length - 1) * fraction
    const lower = Math.floor(position)
    const upper = Math.min(lower + 1, ordered.length - 1)
    return ordered[lower] + (ordered[upper] - ordered[lower]) * (position - lower)
  }
  return {
    count: ordered.length,
    median: pick(0.5),
    p95: pick(0.95),
    min: ordered[0],
    max: ordered.at(-1)!,
  }
}

it('measures equipment response parsing and tree construction', () => {
  const sizes = JSON.parse(process.env.ASTROPHOTO_BENCH_SIZES ?? '[1,10,100,1000]') as number[]
  const runs = Number(process.env.ASTROPHOTO_BENCH_RUNS ?? 3)
  const warmup = Number(process.env.ASTROPHOTO_BENCH_WARMUP ?? 1)
  const output = process.env.ASTROPHOTO_BENCH_OUTPUT
  if (!output) throw new Error('ASTROPHOTO_BENCH_OUTPUT is required')
  if (!Number.isInteger(runs) || runs < 1 || !Number.isInteger(warmup) || warmup < 0 || sizes.some(size => !Number.isInteger(size) || size < 1))
    throw new Error('Invalid benchmark sizes or runs')

  const rows: Record<string, unknown>[] = []
  const summary: Record<string, unknown>[] = []
  for (const size of sizes) {
    const pages = pagePayload(size)
    const bytes = pages.reduce((total, item) => total + Buffer.byteLength(item.text), 0)
    for (let trial = 0; trial < warmup + runs; trial += 1) {
      const jsonStart = performance.now()
      const decoded = pages.map(item => JSON.parse(item.text) as unknown)
      const jsonMs = performance.now() - jsonStart
      const parseStart = performance.now()
      const parsed = decoded.map(value => parsePage(value, parseDevice))
      const parseMs = performance.now() - parseStart
      expect(parsed.reduce((total, page) => total + page.items.length, 0)).toBe(size)
      const treeStart = performance.now()
      const sections: Section[] = pages.map((item, index) => ({
        group: item.kind,
        page: parsed[index],
        loading: false,
      }))
      const tree = equipmentTree(sections, key => key, () => undefined)
      const treeMs = performance.now() - treeStart
      expect(tree.children?.length).toBe(pages.length)
      rows.push({
        size,
        trial,
        warmup: trial < warmup,
        bytes,
        json_ms: jsonMs,
        parse_ms: parseMs,
        tree_ms: treeMs,
        total_ms: jsonMs + parseMs + treeMs,
        heap_used_mib: process.memoryUsage().heapUsed / 2 ** 20,
      })
    }
    for (const metric of ['json_ms', 'parse_ms', 'tree_ms', 'total_ms']) {
      const values = rows
        .filter(row => row.size === size && !row.warmup)
        .map(row => Number(row[metric]))
      summary.push({ size, metric, ...summarize(values) })
    }
  }
  mkdirSync(dirname(output), { recursive: true })
  writeFileSync(output, JSON.stringify({
    config: { sizes, runs },
    environment: {
      node: process.version,
      platform: process.platform,
      arch: process.arch,
      cpu_count: availableParallelism(),
    },
    rows,
    summary,
  }, null, 2), 'utf8')
  console.log(`report: ${output}`)
})
