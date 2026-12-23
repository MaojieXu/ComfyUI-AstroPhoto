import assert from 'node:assert/strict'
import { test } from 'node:test'
import { analyzeSource } from './frontend_sites.mjs'

test('TypeScript sites keep original lines, columns, scope and nested calls', () => {
  const source = [
    'async function load(items: string[]) {',
    '  if (items.length > 0) await api.fetch(items.map(item => item.trim()));',
    '  const first = items[0]; return first;',
    '}',
  ].join('\n')
  const sites = analyzeSource(source, 'src/demo.ts')

  assert.equal(sites.find(site => site.op === 'branch').location, 'src/demo.ts:2')
  assert.equal(sites.find(site => site.op === 'branch').column, 3)
  assert.equal(sites.find(site => site.op === 'comparison').column, 20)
  assert.equal(sites.find(site => site.op === 'await').column, 25)
  assert.ok(sites.some(site => site.op === 'call' && site.name === 'call:api.fetch' && site.column === 31))
  assert.ok(sites.some(site => site.op === 'call' && site.name === 'call:items.map'))
  assert.ok(sites.some(site => site.op === 'call' && site.name === 'call:item.trim'))
  assert.ok(sites.some(site => site.op === 'callback' && site.scope === 'module/function:load'))
  assert.equal(sites.find(site => site.op === 'return').column, 27)
  assert.equal(new Set(sites.map(site => site.name)).size, sites.length)
})

test('Vue scripts and template bindings retain original locations for multiple actions', () => {
  const source = [
    '<script setup lang="ts">',
    'async function load() {',
    '  await api.fetch()',
    '}',
    '</script>',
    '',
    '<template>',
    '  <button @click="save(); count = count + 1" @dblclick="count > 0 && reset()">{{ format(label) }}</button>',
    '</template>',
  ].join('\n')
  const sites = analyzeSource(source, 'src/Component.vue')
  const scriptAwait = sites.find(site => site.op === 'await')
  const click = sites.find(site => site.op === 'vue-event' && site.name.startsWith('vue-event:@click'))

  assert.equal(scriptAwait.location, 'src/Component.vue:3')
  assert.equal(scriptAwait.column, 3)
  assert.equal(scriptAwait.scope, 'vue-script:setup/module/function:load')
  assert.equal(click.location, 'src/Component.vue:8')
  assert.equal(click.column, 11)
  assert.ok(sites.some(site => site.op === 'call' && site.name === 'call:save' && site.location === 'src/Component.vue:8'))
  assert.ok(sites.some(site => site.op === 'assignment' && /^assign:count/.test(site.name) && site.location === 'src/Component.vue:8'))
  assert.ok(sites.some(site => site.op === 'branch' && site.name === 'branch:&&' && site.location === 'src/Component.vue:8'))
  assert.ok(sites.some(site => site.op === 'call' && site.name === 'call:format' && site.location === 'src/Component.vue:8'))
  assert.ok(sites.some(site => site.op === 'vue-event' && site.name.startsWith('vue-event:@dblclick')))
  assert.equal(new Set(sites.map(site => site.name)).size, sites.length)
})

test('unparseable and unsupported ranges are emitted as gaps', () => {
  const broken = analyzeSource('function broken( {', 'src/broken.ts')
  assert.ok(broken.some(site => site.op === 'gap' && site.location === 'src/broken.ts:1'))

  const pug = analyzeSource('<template lang="pug">div hello</template>', 'src/Pug.vue')
  assert.ok(pug.some(site => site.op === 'gap' && site.detail.includes('pug')))
})
