import { fileURLToPath } from 'node:url'
import { alias } from '../../src/frontend_new/vite.config.mts'

const file = process.env.ASTROPHOTO_BENCH_FILE ?? 'equipment_list.bench.ts'
const frontendRoot = fileURLToPath(new URL('../../src/frontend_new', import.meta.url))

export default {
  root: frontendRoot,
  resolve: { alias },
  test: {
    environment: 'node',
    include: [`../../benchmark/frontend/${file}`],
    testTimeout: 120_000,
  },
}
