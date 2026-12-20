import vue from '@vitejs/plugin-vue'
import { playwright } from '@vitest/browser-playwright'
import { defineConfig } from 'vitest/config'
import { alias } from './vite.config.mjs'

const browser = '**/*.browser.test.ts'
const dom = ['**/*.dom.test.ts', '**/components/**/*.test.ts', '**/*Page.test.ts']

export default defineConfig({
  plugins: [vue()],
  resolve: { alias },
  optimizeDeps: {
    entries: ['src/shared/ui/index.ts', 'src/**/*.browser.test.ts'],
    include: [
      'reka-ui', '@comfyorg/design-system/lib/tree/treeStyles', '@comfyorg/design-system/message/Message',
      '@comfyorg/design-system/popover/PopoverContent',
      '@comfyorg/design-system/tooltip/Tooltip', '@comfyorg/design-system/tooltip/TooltipTrigger',
      '@comfyorg/design-system/tooltip/TooltipContent', '@comfyorg/design-system/tooltip/TooltipProvider',
    ],
  },
  test: {
    projects: [
      {
        extends: true,
        test: {
          name: 'node', environment: 'node',
          include: ['src/**/*.test.ts', 'tests/integration/**/*.test.ts'],
          exclude: [...dom, browser],
        },
      },
      {
        extends: true,
        test: {
          name: 'component', environment: 'happy-dom',
          include: dom, exclude: [browser, '**/node_modules/**'],
          setupFiles: ['./tests/setup.ts'],
        },
      },
      {
        extends: true,
        test: {
          name: 'browser', include: [browser], exclude: ['**/node_modules/**'],
          browser: { enabled: true, provider: playwright(), headless: true, instances: [{ browser: 'chromium' }] },
        },
      },
    ],
  },
})
