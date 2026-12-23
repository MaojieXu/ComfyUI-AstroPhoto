import { mkdirSync, writeFileSync } from 'node:fs'
import { availableParallelism } from 'node:os'
import { dirname } from 'node:path'
import { performance } from 'node:perf_hooks'
import { expect, it } from 'vitest'
import { parseAssetPage } from '@/features/assets/schemas/assetSchema'

const mediaTypes = ['image', 'sequence', 'video'] as const

function pagePayload(size: number) {
  const counts = mediaTypes.map((_, index) => Math.floor((size + mediaTypes.length - 1 - index) / mediaTypes.length))
  let nextId = 1
  return mediaTypes.map((mediaType, kindIndex) => {
    const items = Array.from({ length: counts[kindIndex] }, (_, index) => ({
      id: nextId++,
      name: `NGC ${index % 17} 北京 ${index}`,
      media_type: mediaType,
      role: mediaType === 'image' && index % 13 === 0 ? 'master' : 'capture',
      is_calibrated: index % 3 === 0 ? true : index % 3 === 1 ? false : null,
      frame_type: mediaType === 'video' ? null : 'light',
      origin: 'imported',
      row_version: 1,
      file_count: mediaType === 'sequence' ? 64 : 1,
      excluded_count: 0,
      created_at_utc: '2026-12-19T00:00:00.000000Z',
      updated_at_utc: '2026-12-19T00:00:00.000000Z',
      target: index % 4 ? 'NGC 7000' : null,
      captured_at: index % 5 ? '2026-12-19T00:00:00.000000Z' : null,
      filter_id: null,
      camera_name: 'Main Camera',
      primary_optics_name: null,
      gain: 100,
      temperature_c: -10,
      bin: 1,
      filter_name: 'Ha',
      exposure_s: 300,
      total_exposure_s: mediaType === 'sequence' ? 19200 : null,
      unexcluded_exposure_s: mediaType === 'sequence' ? 19200 : null,
      match: null,
    }))
    const payload = { items, total: items.length, next_cursor: null }
    return { mediaType, payload, text: JSON.stringify(payload) }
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
    p95: ordered.length >= 5 ? pick(0.95) : null,
    min: ordered[0],
    max: ordered.at(-1)!,
  }
}

it('measures asset library parsing, schema validation and grouping', () => {
  const sizes = JSON.parse(process.env.ASTROPHOTO_BENCH_SIZES ?? '[100,1000]') as number[]
  const runs = Number(process.env.ASTROPHOTO_BENCH_RUNS ?? 3)
  const warmup = Number(process.env.ASTROPHOTO_BENCH_WARMUP ?? 1)
  const output = process.env.ASTROPHOTO_BENCH_OUTPUT
  if (!output) throw new Error('ASTROPHOTO_BENCH_OUTPUT is required')
  if (!Number.isInteger(runs) || runs < 1 || !Number.isInteger(warmup) || warmup < 0
    || sizes.some(size => !Number.isInteger(size) || size < 1)) throw new Error('Invalid benchmark sizes or runs')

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
      const parsed = decoded.map(value => parseAssetPage(value))
      const parseMs = performance.now() - parseStart
      expect(parsed.reduce((total, page) => total + page.items.length, 0)).toBe(size)
      const groupStart = performance.now()
      const grouped = new Map<string, number>()
      for (const page of parsed) {
        for (const item of page.items) {
          const key = item.media_type + '/' + item.role
          grouped.set(key, (grouped.get(key) ?? 0) + item.file_count)
        }
      }
      const groupMs = performance.now() - groupStart
      expect(grouped.size).toBeGreaterThan(0)
      rows.push({
        size,
        trial,
        warmup: trial < warmup,
        bytes,
        json_ms: jsonMs,
        parse_ms: parseMs,
        group_ms: groupMs,
        total_ms: jsonMs + parseMs + groupMs,
        heap_used_mib: process.memoryUsage().heapUsed / 2 ** 20,
      })
    }
    for (const metric of ['json_ms', 'parse_ms', 'group_ms', 'total_ms']) {
      summary.push({
        size,
        metric,
        ...summarize(rows.filter(row => row.size === size && !row.warmup).map(row => Number(row[metric]))),
      })
    }
  }
  mkdirSync(dirname(output), { recursive: true })
  writeFileSync(output, JSON.stringify({
    config: { sizes, runs, warmup },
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
