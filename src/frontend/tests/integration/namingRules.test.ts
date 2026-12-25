import { readFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { ESLint, type Linter } from 'eslint'
import { describe, expect, it } from 'vitest'

const frontendRoot = resolve(dirname(fileURLToPath(import.meta.url)), '../..')
const namingRuleId = 'astrophotoNaming/naming'
const fixtureDirectory = 'src/features/assets'
const fixtureFile = `${fixtureDirectory}/ruleFixtures.ts`
const fixtureComponent = `${fixtureDirectory}/RuleFixture.vue`

interface NamingFixture {
  code: string
  filePath?: string
  namingHistory?: Record<string, string[]>
}

async function collectNamingMessages(fixture: NamingFixture) {
  const eslintEngine = new ESLint({
    cwd: frontendRoot,
    overrideConfig: {
      rules: {
        [namingRuleId]: ['error', {
          baseline: fixture.namingHistory ?? {},
          rootDir: frontendRoot,
        }],
      },
    },
  })
  const absolutePath = resolve(frontendRoot, fixture.filePath ?? fixtureFile)
  const [lintResult] = await eslintEngine.lintText(fixture.code, { filePath: absolutePath })
  return lintResult.messages.filter(namingMessage => namingMessage.ruleId === namingRuleId)
}

function hasNamingCode(
  namingMessages: Linter.LintMessage[],
  expectedCode: string,
  expectedSymbol?: string,
) {
  return namingMessages.some(namingMessage =>
    namingMessage.message.startsWith(`[naming/${expectedCode}] `)
    && (!expectedSymbol || namingMessage.message.includes(JSON.stringify(expectedSymbol))),
  )
}

describe('frontend semantic naming rule', () => {
  it('distinguishes filler from a measured width and preserves transport keys', async () => {
    const namingMessages = await collectNamingMessages({
      code: [
        'const widthRecordValue = 10',
        'const sourceImageWidthPixels = 10',
        'const previewRequestPayload = { width_record_value: sourceImageWidthPixels }',
      ].join('\n'),
    })
    expect(hasNamingCode(namingMessages, 'semantic-filler', 'widthRecordValue')).toBe(true)
    expect(hasNamingCode(namingMessages, 'semantic-filler', 'sourceImageWidthPixels')).toBe(false)
    expect(hasNamingCode(namingMessages, 'semantic-filler', 'width_record_value')).toBe(false)
  })

  it('rejects vague actions and bare generic roles', async () => {
    const namingMessages = await collectNamingMessages({
      code: [
        'function handleUserData() {}',
        'function processInputData() {}',
        'class Listener {}',
      ].join('\n'),
    })
    expect(hasNamingCode(namingMessages, 'vague-action', 'handleUserData')).toBe(true)
    expect(hasNamingCode(namingMessages, 'vague-action', 'processInputData')).toBe(true)
    expect(hasNamingCode(namingMessages, 'domainless-role', 'Listener')).toBe(true)
  })

  it('rejects bare session values and session counters used as Vue mount keys', async () => {
    const namingMessages = await collectNamingMessages({
      filePath: fixtureComponent,
      code: [
        '<script setup lang="ts">',
        "import { ref } from 'vue'",
        'const session = ref({})',
        'const editingSession = ref(0)',
        '</script>',
        '<template><DeviceForm :key="editingSession" /></template>',
      ].join('\n'),
    })
    expect(hasNamingCode(namingMessages, 'generic-name', 'session')).toBe(true)
    expect(hasNamingCode(namingMessages, 'mount-key-semantics', 'editingSession')).toBe(true)
  })

  it('enforces parameters, members, and callbacks by role', async () => {
    const namingMessages = await collectNamingMessages({
      code: [
        'function loadAssetLibrary(previewSession: string, session: string, callback: () => void) {}',
        'class AssetService {',
        '  private currentStatus = ""',
        '  loadAsset() {}',
        '  handleUserData() {}',
        '}',
        'interface AssetDraft { previewSession: string; session: string; assetName: string }',
      ].join('\n'),
    })
    expect(hasNamingCode(namingMessages, 'generic-name', 'session')).toBe(true)
    expect(hasNamingCode(namingMessages, 'callback-name', 'callback')).toBe(true)
    expect(hasNamingCode(namingMessages, 'generic-name', 'currentStatus')).toBe(true)
    expect(hasNamingCode(namingMessages, 'vague-action', 'handleUserData')).toBe(true)
    expect(namingMessages.some(namingMessage => namingMessage.message.includes('"previewSession"'))).toBe(false)
    expect(namingMessages.some(namingMessage => namingMessage.message.includes('"assetName"'))).toBe(false)
  })

  it('enforces types, enums, components, and file names', async () => {
    const namingMessages = await collectNamingMessages({
      code: [
        'type Data = string',
        'interface Listener {}',
        'enum Status { Ready, Data }',
      ].join('\n'),
    })
    expect(hasNamingCode(namingMessages, 'opaque-object', 'Data')).toBe(true)
    expect(hasNamingCode(namingMessages, 'domainless-role', 'Listener')).toBe(true)
    expect(hasNamingCode(namingMessages, 'domainless-role', 'Status')).toBe(true)
    const componentMessages = await collectNamingMessages({
      filePath: `${fixtureDirectory}/Listener.vue`,
      code: '<script setup lang="ts">const previewSession = 1</script><template><p /></template>',
    })
    expect(hasNamingCode(componentMessages, 'file-name', 'Listener.vue')).toBe(true)
    const fileMessages = await collectNamingMessages({
      filePath: `${fixtureDirectory}/utils.ts`,
      code: 'export {}',
    })
    expect(hasNamingCode(fileMessages, 'file-name', 'utils.ts')).toBe(true)
    const goodComponentMessages = await collectNamingMessages({
      filePath: `${fixtureDirectory}/AssetListener.vue`,
      code: '<script setup lang="ts">const previewSession = 1</script><template><p /></template>',
    })
    expect(goodComponentMessages).toHaveLength(0)
  })

  it('enforces component props, emitted events, and template payloads', async () => {
    const namingMessages = await collectNamingMessages({
      filePath: fixtureComponent,
      code: [
        '<script setup lang="ts">',
        'defineProps<{ session: string; modelValue: string }>()',
        'const emit = defineEmits<{ data: []; assetSaved: [] }>()',
        '</script>',
        '<template>',
        '  <button @click="emit(\'assetSaved\')" @update:model-value="emit(\'update:modelValue\', \'x\')" />',
        '</template>',
      ].join('\n'),
    })
    expect(hasNamingCode(namingMessages, 'generic-name', 'session')).toBe(true)
    expect(hasNamingCode(namingMessages, 'opaque-object', 'data')).toBe(true)
    expect(namingMessages.some(namingMessage => namingMessage.message.includes('"modelValue"'))).toBe(false)
    expect(namingMessages.some(namingMessage => namingMessage.message.includes('"assetSaved"'))).toBe(false)
    expect(namingMessages.some(namingMessage => namingMessage.message.includes('"update:modelValue"'))).toBe(false)
  })

  it('enforces boolean, collection, and numeric unit semantics', async () => {
    const namingMessages = await collectNamingMessages({
      code: [
        'const assetStatus = false',
        'const ready = false',
        'const isAssetReady = true',
        'const asset = []',
        'const assets = []',
        'const assetIndex = new Map()',
        'const timeout = 100',
        'const timeoutMs = 100',
        'const memory = 500',
        'const memoryBytes = 500',
        'const width = 10',
      ].join('\n'),
    })
    expect(hasNamingCode(namingMessages, 'boolean-semantics', 'assetStatus')).toBe(true)
    expect(hasNamingCode(namingMessages, 'collection-semantics', 'asset')).toBe(true)
    expect(hasNamingCode(namingMessages, 'unit-missing', 'timeout')).toBe(true)
    expect(hasNamingCode(namingMessages, 'unit-missing', 'memory')).toBe(true)
    for (const validName of ['ready', 'isAssetReady', 'assets', 'assetIndex', 'timeoutMs', 'memoryBytes', 'width'])
      expect(namingMessages.some(namingMessage => namingMessage.message.includes(`"${validName}"`))).toBe(false)
  })

  it('preserves Vue and host protocol interfaces while checking local members', async () => {
    const protocolMessages = await collectNamingMessages({
      code: [
        'interface HostApi {',
        '  addCustomEventListener(type: string, eventListener: EventListener): void',
        '  availableStorageTarget(capability: string): string | undefined',
        '}',
        'class RuntimeEventApi extends EventTarget {',
        '  addCustomEventListener(type: string, eventListener: EventListener) {}',
        '  removeCustomEventListener(type: string, eventListener: EventListener) {}',
        '}',
        'const subscriptionListener = (event: Event) => event',
      ].join('\n'),
    })
    expect(protocolMessages).toHaveLength(0)
    const localMessages = await collectNamingMessages({
      code: 'interface SessionHolder { session: string; assetSummary: string }',
    })
    expect(hasNamingCode(localMessages, 'generic-name', 'session')).toBe(true)
    expect(localMessages.some(namingMessage => namingMessage.message.includes('"assetSummary"'))).toBe(false)
  })

  it('keeps protocol object keys exempt and still checks local bindings', async () => {
    const protocolShapeMessages = await collectNamingMessages({
      filePath: 'src/api/assetTypes.ts',
      code: 'interface AssetResponse { data_home: string; session: string }',
    })
    expect(protocolShapeMessages).toHaveLength(0)
    const localBindingMessages = await collectNamingMessages({
      code: [
        'declare const serverResult: Record<string, unknown>',
        'const { data_home } = serverResult',
        'const { data_home: dataHome } = serverResult',
      ].join('\n'),
    })
    expect(hasNamingCode(localBindingMessages, 'casing', 'data_home')).toBe(true)
    expect(hasNamingCode(localBindingMessages, 'opaque-object', 'dataHome')).toBe(true)
  })

  it('requires descriptive English test titles', async () => {
    const namingMessages = await collectNamingMessages({
      filePath: `${fixtureDirectory}/ruleFixtures.test.ts`,
      code: [
        'it("\\u5904\\u7406\\u7d20\\u6750", () => {})',
        'it("works", () => {})',
        'it("loads the asset summary", () => {})',
      ].join('\n'),
    })
    expect(hasNamingCode(namingMessages, 'test-language')).toBe(true)
    expect(hasNamingCode(namingMessages, 'test-title', 'works')).toBe(true)
    expect(hasNamingCode(namingMessages, 'test-title', 'loads the asset summary')).toBe(false)
  })

  it('uses fingerprint multiplicity and never hides new violations', async () => {
    const historicalPath = `${fixtureDirectory}/historyFixture.ts`
    const historicalFingerprint = 'astrophotoNaming/naming|generic-name|"loadAssets"|"session"'
    const namingMessages = await collectNamingMessages({
      filePath: historicalPath,
      namingHistory: { [historicalPath]: [historicalFingerprint] },
      code: [
        'function loadAssets() {',
        '  [1].map(session => session)',
        '  ;[2].map(session => session)',
        '}',
        'function handleUserData() {}',
      ].join('\n'),
    })
    const remainingSessionMessages = namingMessages.filter(namingMessage => namingMessage.message.includes('"session"'))
    expect(remainingSessionMessages).toHaveLength(1)
    expect(hasNamingCode(namingMessages, 'vague-action', 'handleUserData')).toBe(true)
  })

  it('keeps historical fingerprints stable when source lines move', async () => {
    const historicalPath = `${fixtureDirectory}/movedLinesFixture.ts`
    const historicalFingerprint = 'astrophotoNaming/naming|generic-name|"module"|"session"'
    const movedMessages = await collectNamingMessages({
      filePath: historicalPath,
      namingHistory: { [historicalPath]: [historicalFingerprint] },
      code: ['// moved below explanatory lines', '', '', 'const session = makePreview()'].join('\n'),
    })
    expect(movedMessages).toHaveLength(0)
  })

  it('never applies historical baselines to core paths', async () => {
    const corePath = 'src/core/historyFixture.ts'
    const coreFingerprint = 'astrophotoNaming/naming|generic-name|"module"|"session"'
    const namingMessages = await collectNamingMessages({
      filePath: corePath,
      namingHistory: { [corePath]: [coreFingerprint] },
      code: 'const session = makePreview()',
    })
    expect(hasNamingCode(namingMessages, 'generic-name', 'session')).toBe(true)
  })

  it('stores a sorted path-to-fingerprint multiset without core history', () => {
    const baselinePath = resolve(frontendRoot, 'eslint/naming-baseline.json')
    const namingBaseline = JSON.parse(readFileSync(baselinePath, 'utf8')) as Record<string, string[]>
    const paths = Object.keys(namingBaseline)
    expect(paths.length).toBeGreaterThan(0)
    expect(paths).toEqual([...paths].sort())
    for (const relativePath of paths) {
      expect(relativePath.includes('\\')).toBe(false)
      expect(relativePath.split('/')).not.toContain('core')
      expect(relativePath.startsWith('eslint/')).toBe(false)
      const fingerprints = namingBaseline[relativePath]
      expect(fingerprints.length).toBeGreaterThan(0)
      expect(fingerprints).toEqual([...fingerprints].sort())
      expect(fingerprints.every(fingerprint => fingerprint.startsWith(`${namingRuleId}|`))).toBe(true)
    }
    expect(namingBaseline['tests/integration/namingRules.test.ts']).toBeUndefined()
  })
})
