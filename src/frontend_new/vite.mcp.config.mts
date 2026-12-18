import { mergeConfig } from 'vite'
import base from './vite.config.mjs'

// Built only for an isolated ComfyUI extension, never into the display host's js_new.
export default mergeConfig(base, {
  build: {
    lib: { entry: 'tests/e2e/mcp-entry.ts' },
    outDir: '../../.artifact/tests/e2e/frontend-mcp',
  },
})
