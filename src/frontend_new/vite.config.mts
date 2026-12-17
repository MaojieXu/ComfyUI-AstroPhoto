import { fileURLToPath } from 'node:url'
import vue from '@vitejs/plugin-vue'
import { defineConfig } from 'vite'
import { readFileSync } from 'node:fs'

export const alias = { '@': fileURLToPath(new URL('./src', import.meta.url)) }

export default defineConfig({
  resolve: { alias },
  define: { 'process.env.NODE_ENV': JSON.stringify('production') },
  plugins: [vue(), {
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
  }],
  build: {
    lib: { entry: 'frontend-entry.ts', formats: ['es'], cssFileName: 'main' },
    outDir: '../../js_new',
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
