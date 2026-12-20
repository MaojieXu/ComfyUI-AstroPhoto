import { ESLint } from 'eslint'
import { expect, it } from 'vitest'

const lint = new ESLint()

it.each([
  ['api/client.ts', '@/features/assets/AssetsPage.vue'],
  ['host/types.ts', '../features/nodes/types'],
  ['shared/ui/index.ts', '../../features/equipment/model/types'],
  ['runtime/feedback.ts', '@/features/mcp/services/mcpConnection'],
  ['features/assets/AssetsPage.vue', '../equipment/composables/useEquipmentList'],
  ['features/tasks/TaskBar.vue', '@/features/assets/captureSessions/services/captureSessionService'],
  ['features/equipment/EquipmentPage.vue', '@/features/assets/projects/composables/useProjects'],
  ['app/registerExtension.ts', '../../tests/support/runtimeFixtures'],
  ['app/registerExtension.ts', '../../../frontend_old/src/main'],
  ['app/registerExtension.ts', '../../../../reference/ComfyUI_frontend/src/main'],
  ['features/assets/filters.ts', '@comfyorg/design-system/button/Button'],
])('rejects %s importing %s', async (file, path) => {
  const statement = `import '${path}'`
  const code = file.endsWith('.vue') ? `<script setup lang="ts">${statement}</script>` : statement
  const [result] = await lint.lintText(code, { filePath: 'src/' + file })
  expect(result.messages.map(message => message.ruleId)).toContain(
    path.startsWith('@comfyorg/') ? 'no-restricted-imports' : 'astrophoto/boundaries',
  )
})
