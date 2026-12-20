import { fileURLToPath } from 'node:url'
import vue from '@vitejs/plugin-vue'
import { defineConfig } from 'vite'
import { readFileSync } from 'node:fs'

export const alias = { '@': fileURLToPath(new URL('./src', import.meta.url)) }

export default defineConfig({
  resolve: { alias },
  define: { 'process.env.NODE_ENV': JSON.stringify('production') },
  plugins: [vue({
    features: {
      // Keep Vue's production content hash consistent with Git's LF checkout.
      componentIdGenerator(path, source, production, hash) {
        return hash(path + (production ? source.replaceAll('\r\n', '\n') : ''))
      },
    },
  }), {
    name: 'check-interface-translations',
    buildStart() {
      const keys = (locale: string) => {
        const file = fileURLToPath(new URL(`./src/i18n/locales/${locale}.json`, import.meta.url))
        this.addWatchFile(file)
        const messages: Record<string, string> = JSON.parse(readFileSync(file, 'utf8'))
        for (const [key, value] of Object.entries(messages)) {
          if (typeof value !== 'string' || !value.trim()) this.error(`Missing ${locale} text for ${key}`)
        }
        return Object.keys(messages).sort()
      }
      if (JSON.stringify(keys('en')) !== JSON.stringify(keys('zh')))
        this.error('Translation keys differ between en.json and zh.json')
    },
  }, {
    name: 'check-scoped-styles',
    apply: 'build',
    generateBundle: {
      order: 'post',
      handler(_, bundle) {
        // Validate the pair before either file replaces the last working build.
        const js = bundle['main.js']
        const css = bundle['assets/main.css']
        if (js?.type !== 'chunk' || css?.type !== 'asset') this.error('Missing main.js or assets/main.css')
        const styles = typeof css.source === 'string' ? css.source : new TextDecoder().decode(css.source)
        const scopes = new Set(styles.match(/data-v-[a-f0-9]{8}\b/g))
        const missing = [...js.code.matchAll(/["']__scopeId["'],\s*["'](data-v-[a-f0-9]{8})["']/g)]
          .map(match => match[1]).filter(scope => !scopes.has(scope))
        if (missing.length) this.error(`Missing scoped CSS for ${missing.join(', ')}. Restart the Vite watcher.`)
      },
    },
  }],
  build: {
    lib: { entry: 'frontend-entry.ts', formats: ['es'], cssFileName: 'main' },
    outDir: '../../js',
    emptyOutDir: false,
    cssCodeSplit: false,
    rolldownOptions: {
      external: ['comfy:app'],
      output: {
        codeSplitting: false,
        paths: { 'comfy:app': '../../scripts/app.js' },
        entryFileNames: 'main.js',
        assetFileNames: 'assets/[name].[ext]',
      },
    },
  },
})
