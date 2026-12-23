import { fileURLToPath } from 'node:url'
import vue from '@vitejs/plugin-vue'
import { playwright } from '@vitest/browser-playwright'
import { alias } from '../../vite.config.mts'

const frontendRoot = fileURLToPath(new URL('../..', import.meta.url))

export default {
  root: frontendRoot,
  plugins: [vue()],
  resolve: { alias },
  optimizeDeps: {
    entries: ['src/shared/ui/index.ts', 'src/**/*.browser.test.ts', 'tests/performance/**/*.browser.bench.ts'],
    include: [
      'reka-ui',
      '@comfyorg/design-system/lib/tree/treeStyles',
      '@comfyorg/design-system/message/Message',
      '@comfyorg/design-system/popover/PopoverContent',
    ],
  },
  test: {
    include: ['tests/performance/**/*.browser.bench.ts'],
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
