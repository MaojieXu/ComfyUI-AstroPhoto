import { mkdir, mkdtemp, readFile, rm, writeFile } from 'node:fs/promises'
import { resolve } from 'node:path'
import { build } from 'vite'
import { expect, it, vi } from 'vitest'

it('checks the production preview styles and rejects a JS/CSS scope mismatch before writing', async () => {
  const output = await build({ logLevel: 'silent', build: { write: false } })
  if (!Array.isArray(output) || output.length !== 1) throw new Error('Expected one extension bundle')
  const css = output[0].output.find(file => file.fileName === 'assets/main.css')
  if (css?.type !== 'asset') throw new Error('Missing stylesheet')
  for (const selector of ['.ap-resource-preview', '.preview-card', '.astrophoto-node-drag-preview', '.spec'])
    expect(String(css.source)).toContain(selector + '[data-v-')
  await expect(build({
    logLevel: 'silent',
    build: { write: false },
    plugins: [{
      name: 'simulate-lost-styles',
      renderChunk(code) { return code.replace(/data-v-[a-f0-9]{8}/g, 'data-v-1234abcd') },
    }],
  })).rejects.toThrow(/Missing scoped CSS/)
})

it('keeps scoped styles when a watched Vue component is edited or extracted', async () => {
  const temp = resolve('../../.artifact/temp')
  await mkdir(temp, { recursive: true })
  const dir = await mkdtemp(resolve(temp, 'vue-css-'))
  const entry = resolve(dir, 'entry.ts')
  const parent = resolve(dir, 'Parent.vue')
  const child = resolve(dir, 'Child.vue')
  const outDir = resolve(dir, 'dist')
  const css = () => readFile(resolve(outDir, 'assets/main.css'), 'utf8')
  const component = (size: number, nested = false) => [
    nested ? '<script setup>import Child from "./Child.vue"</script>' : '',
    '<template><div class="probe">' + (nested ? '<Child/>' : 'Preview') + '</div></template>',
    '<style scoped>.probe { padding: ' + size + 'px }</style>',
  ].join('\n')
  try {
    vi.stubEnv('NODE_ENV', 'production')
    await writeFile(entry, 'export { initializeFrontend } from "@/main"; export { default as Parent } from "./Parent.vue"')
    await writeFile(parent, component(12))
    const watcher = await build({
      logLevel: 'error',
      build: { outDir, watch: {}, lib: { entry, formats: ['es'], cssFileName: 'main' } },
    })
    if (!('on' in watcher)) throw new Error('Expected a build watcher')
    const built = () => {
      return new Promise<void>((done, fail) => {
        watcher.on('event', event => {
          if (event.code === 'ERROR') fail(event.error)
          if (event.code === 'END') done()
        })
      })
    }
    try {
      await built()
      expect(await css()).toMatch(/\.probe\[data-v-\w+\]\{padding:12px/)
      const firstScope = (await css()).match(/\.probe\[(data-v-\w+)\]/)?.[1]
      const eolChange = built()
      await writeFile(parent, component(12).replaceAll('\n', '\r\n'))
      await eolChange
      expect((await css()).match(/\.probe\[(data-v-\w+)\]/)?.[1]).toBe(firstScope)
      const edit = built()
      await writeFile(parent, component(13))
      await edit
      expect(await css()).toMatch(/\.probe\[data-v-\w+\]\{padding:13px/)
      await writeFile(child, component(14))
      const extract = built()
      await writeFile(parent, component(15, true))
      await extract
      expect((await css()).match(/\.probe\[data-v-\w+\]\{padding:\d+px/g)).toHaveLength(2)
      expect(await css()).toMatch(/\.probe\[data-v-\w+\]\{padding:14px/)
      expect(await css()).toMatch(/\.probe\[data-v-\w+\]\{padding:15px/)
    } finally {
      await watcher.close()
    }
  } finally {
    vi.unstubAllEnvs()
    await rm(dir, { recursive: true, force: true })
  }
}, 15000)
