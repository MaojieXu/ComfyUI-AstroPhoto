import { defineConfig } from 'vitest/config'
import { alias } from './vite.config.mjs'

export default defineConfig({
  resolve: { alias },
  test: {
    environment: 'node',
    include: [process.env.ASTROPHOTO_JOINT_RUN !== undefined
      ? 'tests/e2e/probe.spec.ts'
      : 'tests/e2e/runtimeStatus.spec.ts'],
    retry: 0,
    testTimeout: 15_000,
  },
})
