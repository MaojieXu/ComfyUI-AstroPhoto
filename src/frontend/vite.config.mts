import { fileURLToPath, URL } from 'node:url'
import { readFileSync, readdirSync } from 'node:fs'
import { join } from 'node:path'
import { createRequire } from 'node:module'
import { defineConfig, type Plugin } from 'vite'
import vue from '@vitejs/plugin-vue'
import vueJsx from '@vitejs/plugin-vue-jsx'
import { catalogProblems, coverageProblems, messageLeaves, sourceKeys } from './src/i18n/check.ts'
import type { Catalog } from './src/i18n/check.ts'

const resolveFrontendDependency = createRequire(import.meta.url).resolve
const ROOT = fileURLToPath(new URL('.', import.meta.url))

function readCatalogs(directory: string): Map<string, Catalog> {
    const catalogs = new Map<string, Catalog>()
    for (const file of readdirSync(directory))
        if (file.endsWith('.json'))
            catalogs.set(file.slice(0, -'.json'.length), JSON.parse(readFileSync(join(directory, file), 'utf8')))
    return catalogs
}

function compareCatalogs(label: string, english: Map<string, Catalog>, chinese: Map<string, Catalog>, problems: string[]) {
    for (const [name, en] of english) {
        const zh = chinese.get(name)
        if (zh) problems.push(...catalogProblems({ name, en, zh }))
        else problems.push(`${label}/zh/${name}.json is missing`)
    }
    for (const name of chinese.keys()) if (!english.has(name)) problems.push(`${label}/en/${name}.json is missing`)
}

function sourceFiles(directory: string): string[] {
    return readdirSync(directory, { withFileTypes: true }).flatMap(entry => {
        if (entry.name === 'vendor') return []
        const path = join(directory, entry.name)
        return entry.isDirectory() ? sourceFiles(path) : /\.(ts|tsx|vue)$/.test(entry.name) ? [path] : []
    })
}

function i18nProblems(): string[] {
    const problems: string[] = []
    const english = readCatalogs(join(ROOT, 'src/i18n/locales/en'))
    const chinese = readCatalogs(join(ROOT, 'src/i18n/locales/zh'))
    compareCatalogs('src/i18n/locales', english, chinese, problems)
    const bundleEnglish = readCatalogs(join(ROOT, '../astrophoto_software/siril/frontend/locales/en'))
    const bundleChinese = readCatalogs(join(ROOT, '../astrophoto_software/siril/frontend/locales/zh'))
    compareCatalogs('astrophoto_software/siril/frontend/locales', bundleEnglish, bundleChinese, problems)
    const used = new Set<string>()
    for (const file of sourceFiles(join(ROOT, 'src')))
        for (const key of sourceKeys(readFileSync(file, 'utf8'))) used.add(key)
    const leaves = (catalogs: Map<string, Catalog>) => new Map([...catalogs.values()].flatMap(catalog => [...messageLeaves(catalog)]))
    problems.push(...coverageProblems(leaves(english), leaves(chinese), used))
    return problems
}

function i18nCheck(): Plugin {
    return {
        name: 'astrophoto-i18n-check',
        // Only `vite build` and `vite build --watch` exist for this package; both must fail here.
        apply: 'build',
        buildStart() {
            const problems = i18nProblems()
            if (!problems.length) return
            this.error(['Interface translations are incomplete or out of step:', ...problems.map(problem => `  - ${problem}`),
                'Edit src/frontend/src/i18n/locales, or src/astrophoto_software/siril/frontend/locales for the bundle.',
                'Node and category text comes from scripts/node_locales.py and pytest; this check covers interface text only.'].join('\n'))
        },
    }
}

export default defineConfig({
    // Library mode otherwise leaves Vue's environment checks for the consumer.
    define: { 'process.env.NODE_ENV': JSON.stringify('production') },
    plugins: [{
        name: 'resolve-extension-dependencies',
        enforce: 'pre',
        resolveId(source, importer) {
            if (importer?.includes('/astrophoto_software/') &&
                (source.startsWith('@comfyorg/design-system/') || source === '@vueuse/core' || source === 'reka-ui')) {
                return resolveFrontendDependency(source)
            }
        },
    }, i18nCheck(), vue(), vueJsx()],
    resolve: {
        dedupe: ['vue', 'vue-i18n', '@comfyorg/design-system', '@vueuse/core', 'reka-ui'],
        alias: {
            '@': fileURLToPath(new URL('./src', import.meta.url))
        },
    },
    build: {
        lib: {
            entry: fileURLToPath(new URL('./frontend-entry.ts', import.meta.url)),
            formats: ['es'],
            fileName: 'main',
            cssFileName: 'main',
        },
        rolldownOptions: {
            external: [
                'comfy:app', 'comfy:api',
            ],
            output: {
                codeSplitting: false,
                paths: { 'comfy:app': '../../scripts/app.js', 'comfy:api': '../../scripts/api.js' },
                assetFileNames: 'assets/[name].[ext]',
                entryFileNames: 'main.js'
            }
        },
        outDir: '../../js',
        emptyOutDir: false,
        sourcemap: false,
        assetsInlineLimit: 0,
        cssCodeSplit: false
    }
})
