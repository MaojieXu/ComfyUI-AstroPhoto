import { readFileSync } from 'node:fs'
import { dirname, relative, resolve, sep } from 'node:path'
import { fileURLToPath, URL } from 'node:url'
import js from '@eslint/js'
import ts from 'typescript-eslint'
import vue from 'eslint-plugin-vue'
import globals from 'globals'
import { NAMING_TARGET_FILES, namingRule } from './eslint/naming-rule.mjs'
import { validateNamingBaseline } from './eslint/naming-semantics.mjs'

const src = fileURLToPath(new URL('./src/', import.meta.url))
const frontendRoot = fileURLToPath(new URL('.', import.meta.url))
const namingBaseline = validateNamingBaseline(
  JSON.parse(readFileSync(new URL('./eslint/naming-baseline.json', import.meta.url), 'utf8')),
)
const localPath = file => relative(src, file).split(sep).join('/')
const forbidden = {
  api: ['app', 'host', 'features', 'runtime', 'shared'],
  host: ['app', 'features', 'runtime', 'shared'],
  shared: ['app', 'features', 'runtime', 'host', 'api'],
  runtime: ['app', 'features'],
  features: ['app'],
}

// These entry components compose other views. Their children do not inherit this access.
const views = {
  'sidebar/Sidebar.vue': [
    'assets/AssetsPage.vue', 'equipment/EquipmentPage.vue', 'mcp/components/McpConnectionPopover.vue',
    'nodes/NodesPage.vue', 'settings/SettingsPage.vue', 'tasks/TaskBar.vue',
  ],
}

function violation(file, target) {
  if (/^(?:\.\.\/tests\/)|\.(?:test|spec)(?:\.ts)?$/.test(target))
    return 'Production code cannot use tests or test fixtures.'
  if (/(^|\/)(reference|frontend_old)\//.test(target))
    return 'Use public host APIs or local adaptations, not reference or legacy sources.'
  const [layer, feature] = file.split('/')
  const [dependency, other] = target.split('/')
  if (forbidden[layer]?.includes(dependency))
    return `${layer} cannot depend on ${dependency}. Pass data or callbacks from the caller.`
  if (layer !== 'features' || dependency !== 'features' || feature === other) return
  const owner = file.slice('features/'.length)
  if (views[owner]?.includes(target.slice('features/'.length))) return
  return 'Keep feature internals private. Compose views at their owning page or pass props and events.'
}

// Match resolved paths so relative imports and @/ imports have the same boundaries.
const boundaries = {
  create(context) {
    const file = localPath(context.filename)
    function check(node) {
      const specifier = node.source?.value?.split(/[?#]/)[0]
      if (!specifier || !(specifier.startsWith('.') || specifier.startsWith('@/'))) return
      const path = specifier.startsWith('@/') ? resolve(src, specifier.slice(2))
        : resolve(dirname(context.filename), specifier)
      const message = violation(file, localPath(path))
      if (message) context.report({ node: node.source, message })
    }
    return { ImportDeclaration: check, ExportNamedDeclaration: check, ExportAllDeclaration: check, ImportExpression: check }
  },
}

export default ts.config(
  {
    files: ['frontend-entry.ts', 'src/**/*.{vue,ts}'],
    ignores: ['**/*.test.ts'],
    plugins: { astrophoto: { rules: { boundaries } } },
    rules: {
      'astrophoto/boundaries': 'error',
    },
  },
  {
    files: ['src/features/**/*.{ts,vue}', 'src/runtime/**/*.{ts,vue}'],
    ignores: ['**/*.test.ts'],
    rules: {
      'no-restricted-imports': ['error', { patterns: [{
        group: ['@comfyorg/design-system', '@comfyorg/design-system/*', 'reka-ui'],
        message: 'Use the shared UI exports from @/shared/ui.',
      }] }],
    },
  },
  {
    files: NAMING_TARGET_FILES,
    plugins: {
      astrophotoNaming: {
        rules: { naming: namingRule },
      },
    },
    rules: {
      'astrophotoNaming/naming': ['error', {
        baseline: namingBaseline,
        rootDir: frontendRoot,
      }],
    },
  },
  js.configs.recommended,
  ...ts.configs.recommended,
  ...vue.configs['flat/essential'],
  {
    files: ['**/*.{ts,vue}'],
    languageOptions: { globals: globals.browser },
  },
  { files: ['**/*.vue'], languageOptions: { parserOptions: { parser: ts.parser } } },
)
