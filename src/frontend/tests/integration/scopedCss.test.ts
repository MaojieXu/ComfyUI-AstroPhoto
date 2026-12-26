import { mkdir, mkdtemp, readFile, rm, writeFile } from 'node:fs/promises'
import { resolve } from 'node:path'
import { build, type BuildOptions, type Rolldown } from 'vite'
import { afterEach, beforeEach, expect, it, onTestFinished, vi } from 'vitest'

beforeEach(() => { vi.stubEnv('NODE_ENV', 'production') })
afterEach(() => { vi.unstubAllEnvs() })

async function createScopedBuild() {
  const fixtureRoot = resolve('../../.artifact/temp')
  await mkdir(fixtureRoot, { recursive: true })
  const buildDir = await mkdtemp(resolve(fixtureRoot, 'vue-css-'))
  onTestFinished(() => rm(buildDir, { recursive: true, force: true }))
  const componentPath = resolve(buildDir, 'Probe.vue')
  const componentSource = '<template><div class="probe">Preview</div></template>\n<style scoped>.probe { padding: 12px }</style>\n'
  await writeFile(componentPath, componentSource)
  const buildOptions = {
    outDir: resolve(buildDir, 'dist'),
    lib: { entry: componentPath, formats: ['es'], cssFileName: 'main' },
    rolldownOptions: { external: ['vue'] },
  } satisfies BuildOptions
  return { componentPath, componentSource, buildOptions }
}

it('rejects a JS scope missing from the generated stylesheet before writing', async () => {
  const { buildOptions } = await createScopedBuild()
  await expect(build({
    logLevel: 'silent',
    build: { ...buildOptions, write: false },
    plugins: [{
      name: 'mismatch-component-scope',
      renderChunk(code) {
        return code.replace(/data-v-[a-f0-9]/g, prefix => prefix === 'data-v-0' ? 'data-v-1' : 'data-v-0')
      },
    }],
  })).rejects.toThrow(/Missing scoped CSS/)
})

it('keeps the scope stable across line endings and updates JS and CSS together on edits', async () => {
  const { componentPath, componentSource, buildOptions } = await createScopedBuild()
  const watcher = await build({ logLevel: 'error', build: { ...buildOptions, watch: {} } })
  if (!('on' in watcher)) throw new Error('Expected a build watcher')

  const waitForBuild = () => new Promise<void>((done, fail) => {
    const onBuildEvent = (event: Rolldown.RolldownWatcherEvent) => {
      if (event.code !== 'ERROR' && event.code !== 'END') return
      watcher.off('event', onBuildEvent)
      if (event.code === 'ERROR') fail(event.error)
      else done()
    }
    watcher.on('event', onBuildEvent)
  })
  const readScope = async (padding: number) => {
    const styles = await readFile(resolve(buildOptions.outDir, 'assets/main.css'), 'utf8')
    const rule = styles.match(/\.probe\[(data-v-\w+)\]\{padding:(\d+)px/)
    expect(rule?.[2]).toBe(String(padding))
    const script = await readFile(resolve(buildOptions.outDir, 'main.js'), 'utf8')
    expect(script).toContain(rule?.[1])
    return rule?.[1]
  }

  try {
    await waitForBuild()
    const firstScope = await readScope(12)
    const eolChange = waitForBuild()
    await writeFile(componentPath, componentSource.replaceAll('\n', '\r\n'))
    await eolChange
    expect(await readScope(12)).toBe(firstScope)
    const edit = waitForBuild()
    await writeFile(componentPath, componentSource.replace('12px', '13px'))
    await edit
    expect(await readScope(13)).not.toBe(firstScope)
  } finally {
    await watcher.close()
  }
}, 15000)
