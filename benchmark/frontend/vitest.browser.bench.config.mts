import { fileURLToPath } from 'node:url'
import vue from '../../src/frontend_new/node_modules/@vitejs/plugin-vue/dist/index.mjs'
import { playwright } from '../../src/frontend_new/node_modules/@vitest/browser-playwright/dist/index.js'
import { alias } from '../../src/frontend_new/vite.config.mts'

const frontendRoot = fileURLToPath(new URL('../../src/frontend_new', import.meta.url))
const workspaceRoot = fileURLToPath(new URL('../..', import.meta.url))

export default {
  root: frontendRoot,
  plugins: [vue()],
  resolve: { alias },
  server: { fs: { allow: [frontendRoot, workspaceRoot] } },
  optimizeDeps: {
    entries: ['src/shared/ui/index.ts', 'src/**/*.browser.test.ts', '../../benchmark/frontend/**/*.browser.bench.ts'],
    include: [
      'reka-ui',
      '@comfyorg/design-system/lib/tree/treeStyles',
      '@comfyorg/design-system/message/Message',
      '@comfyorg/design-system/popover/PopoverContent',
    ],
  },
  test: {
    include: ['../../benchmark/frontend/**/*.browser.bench.ts'],
    browser: {
      enabled: true,
      provider: playwright(),
      headless: true,
      screenshotFailures: false,
      instances: [{ browser: 'chromium' }],
    },
    testTimeout: 120_000,
  },
}
