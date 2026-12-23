import { fileURLToPath } from 'node:url'
import { alias } from '../../vite.config.mts'

const file = process.env.ASTROPHOTO_BENCH_FILE ?? 'equipment_list.bench.ts'
const frontendRoot = fileURLToPath(new URL('../..', import.meta.url))

export default {
  root: frontendRoot,
  resolve: { alias },
  test: {
    environment: 'node',
    include: [`tests/performance/${file}`],
    testTimeout: 120_000,
  },
}
