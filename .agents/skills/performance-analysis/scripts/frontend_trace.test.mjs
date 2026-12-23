import assert from 'node:assert/strict'
import test from 'node:test'
import { createCollector, instrument, loadTypeScript, TRACE_CHANNEL } from './frontend_trace.mjs'

function compile(result, names) {
  const ts = loadTypeScript()
  const output = ts.transpileModule(result.source, {
    compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.None },
    fileName: result.filename,
  }).outputText
  return Function(`${output}\nreturn { ${names.join(', ')} }`)()
}

function eventsFor(collector, site) {
  return collector.events.filter(event => event.siteId === site.id)
}

test('emits zero-argument markers and original locations', () => {
  const source = 'function add(a: number, b: number) {\n  const total = a + b\n  return total\n}\n'
  const result = instrument(source, 'src/math.ts')
  assert.ok(result.source.includes(`globalThis["${TRACE_CHANNEL}"]`))
  assert.match(result.source, /\?\.\["[a-f0-9]+"\]\?\.\(\)/)
  assert.ok(result.gaps.some(gap => gap.code === 'statement-scope' && gap.line === 2 && gap.column === 3))

  const fn = result.sites.find(site => site.kind === 'function')
  assert.deepEqual([fn.file, fn.line, fn.column, fn.operation], ['src/math.ts', 1, 1, 'function add'])
  const returned = result.sites.find(site => site.kind === 'statement' && site.line === 3)
  assert.deepEqual([returned.column, returned.operation], [3, 'return'])

  const collector = createCollector(result)
  collector.activate()
  try {
    assert.equal(compile(result, ['add']).add(2, 3), 5)
    assert.deepEqual(eventsFor(collector, fn).map(event => event.edge), ['enter', 'exit'])
    assert.deepEqual(eventsFor(collector, returned).map(event => event.edge), ['enter', 'exit'])
  } finally {
    collector.dispose()
  }
})

test('preserves return values and thrown error identity', () => {
  const source = `let failure: Error
function remember(error: Error) {
  failure = error
}
function run(value: number) {
  if (value < 0) throw failure
  return value * 2
}
`
  const result = instrument(source, 'src/result.ts')
  const collector = createCollector(result)
  collector.activate()
  try {
    const api = compile(result, ['remember', 'run'])
    const original = new Error('original')
    api.remember(original)
    assert.equal(api.run(4), 8)
    assert.throws(() => api.run(-1), error => error === original)
    for (const site of result.sites.filter(item => item.kind === 'function')) {
      const edges = eventsFor(collector, site).map(event => event.edge)
      const enters = edges.filter(edge => edge === 'enter').length
      assert.ok(enters >= 1)
      assert.equal(enters, edges.filter(edge => edge === 'exit').length)
    }
  } finally {
    collector.dispose()
  }
})

test('keeps await suspension and rejection inside the function interval', async () => {
  const source = `let release: (() => void) | undefined
const gate = new Promise<void>(resolve => {
  release = resolve
})
async function wait() {
  await gate
  return 9
}
async function rejectWith(error: Error) {
  await Promise.reject(error)
}
`
  const result = instrument(source, 'src/await.ts')
  const waitSite = result.sites.find(site => site.operation === 'async function wait')
  const rejectSite = result.sites.find(site => site.operation === 'async function rejectWith')
  const collector = createCollector(result)
  collector.activate()
  try {
    const api = compile(result, ['wait', 'rejectWith', 'release'])
    const pending = api.wait()
    assert.equal(eventsFor(collector, waitSite).map(event => event.edge).join(','), 'enter')
    api.release()
    assert.equal(await pending, 9)
    assert.deepEqual(eventsFor(collector, waitSite).map(event => event.edge), ['enter', 'exit'])

    const failure = new Error('rejected')
    await assert.rejects(api.rejectWith(failure), error => error === failure)
    assert.deepEqual(eventsFor(collector, rejectSite).map(event => event.edge), ['enter', 'exit'])
  } finally {
    collector.dispose()
  }
})

test('keeps callback this binding and arrow lexical this', () => {
  const source = `const subject = {
  offset: 2,
  count: 0,
  items: [1, 2],
  total(extra: number) {
    const plain = this.items.map(function (this: { offset: number }, item: number) {
      return item + this.offset
    }, this)
    const lexical = this.items.map(item => item + this.offset)
    this.bump(extra)
    return plain.reduce((a, b) => a + b, 0) + lexical.reduce((a, b) => a + b, 0)
  },
  bump(amount: number) {
    this.count += amount
    return this.count
  },
}
`
  const result = instrument(source, 'src/this.ts')
  const callSite = result.sites.find(site => site.kind === 'call' && site.operation === 'call .bump')
  assert.ok(callSite)
  assert.ok(result.gaps.some(gap => gap.code === 'call-not-isolated' && gap.line === 6))
  assert.ok(result.sites.filter(site => site.operation.startsWith('arrow')).length >= 3)

  const collector = createCollector(result)
  collector.activate()
  try {
    const { subject } = compile(result, ['subject'])
    assert.equal(subject.total(5), 14)
    assert.equal(subject.count, 5)
    assert.deepEqual(eventsFor(collector, callSite).map(event => event.edge), ['enter', 'exit'])
  } finally {
    collector.dispose()
  }
})

test('instruments Vue script blocks and records unhandled boundaries', () => {
  const vue = `<template><button>{{ count }}</button></template>
<script setup lang="ts">
function inc(value: number) {
  return value + 1
}
</script>
`
  const result = instrument(vue, 'src/View.vue')
  assert.equal(result.language, 'vue')
  assert.match(result.source, /<template><button>\{\{ count \}\}<\/button><\/template>/)
  assert.ok(result.source.includes(`globalThis["${TRACE_CHANNEL}"]`))
  const fn = result.sites.find(site => site.kind === 'function')
  assert.deepEqual([fn.file, fn.line, fn.column, fn.operation], ['src/View.vue', 3, 1, 'function inc'])
  assert.ok(result.gaps.some(gap => gap.code === 'vue-template' && gap.line === 1))

  const shadowed = 'const globalThis = {}\nfunction read() { return globalThis }\n'
  const skipped = instrument(shadowed, 'src/shadow.ts')
  assert.equal(skipped.source, shadowed)
  assert.equal(skipped.sites.length, 0)
  assert.ok(skipped.gaps.some(gap => gap.code === 'globalThis-shadowed'))
})
