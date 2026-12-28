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
  expect(lintResult.fatalErrorCount, JSON.stringify(lintResult.messages)).toBe(0)
  expect(lintResult.messages.filter(lintMessage => !lintMessage.ruleId)).toEqual([])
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
  it('accepts shared storage actions and rejects a vague action on the same object', async () => {
    const namingMessages = await collectNamingMessages({
      code: [
        'function reconcileStorageOperation() {}',
        'function resumeStorageOperation() {}',
        'function reserveStorageCapacity() {}',
        'function handleStorageOperation() {}',
      ].join('\n'),
    })
    expect(namingMessages).toHaveLength(1)
    expect(hasNamingCode(namingMessages, 'vague-action', 'handleStorageOperation')).toBe(true)
  })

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

  it.each([
    ['src/features/assets/AssetsPage.browser.test.ts', false],
    ['src/features/assets/AssetsPage.ts', true],
    ['src/features/assets/MissingAssetPanel.dom.test.ts', true],
    ['tests/performance/assetLibrary.browser.bench.ts', false],
    ['tests/performance/asset_library.browser.bench.ts', true],
  ] as const)('checks the implementation stem for %s', async (filePath, expectsFileViolation) => {
    const namingMessages = await collectNamingMessages({ filePath, code: 'export {}' })
    expect(hasNamingCode(namingMessages, 'file-name')).toBe(expectsFileViolation)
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

  it('checks literal mount properties without mistaking lookup selectors for keys', async () => {
    const namingMessages = await collectNamingMessages({
      filePath: fixtureComponent,
      code: [
        '<template>',
        '  <DeviceForm :key="draft[\'editingSession\']" />',
        '  <DeviceForm :key="draft[\'deviceId\']" />',
        '  <DeviceForm :key="keysByKind[kind]" />',
        '</template>',
      ].join('\n'),
    })
    expect(namingMessages.filter(namingMessage => namingMessage.message.includes('mount-key-semantics'))
      .map(namingMessage => namingMessage.line)).toEqual([2])
  })

  it('distinguishes Vitest aliases from local calls and RegExp tests', async () => {
    const namingMessages = await collectNamingMessages({
      filePath: fixtureDirectory + '/assetTitles.test.ts',
      code: [
        'import { it as verify } from "vitest"',
        'verify.each([1])("works", () => {});',
        '/asset/.test("works")',
        'function checkLabel(test: (label: string) => boolean) { return test("works") }',
      ].join('\n'),
    })
    expect(namingMessages.filter(namingMessage => namingMessage.message.includes('test-title'))
      .map(namingMessage => namingMessage.line)).toEqual([2])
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

  it('checks standalone test components and benchmark configuration bindings', async () => {
    for (const [fixturePath, fixtureCode] of [
      ['tests/e2e/ProbePanel.vue', '<script setup lang="ts">const session = 1</script>'],
      ['tests/performance/vitest.bench.config.mts', 'const session = 1'],
    ]) {
      const findings = await collectNamingMessages({ filePath: fixturePath, code: fixtureCode })
      expect(findings).toContainEqual(expect.objectContaining({
        line: 1, message: expect.stringContaining('[naming/generic-name] "session" @ "module"'),
      }))
    }
  })

  it('keeps a real task bar and import actions while detecting placeholders', async () => {
    const validMessages = await collectNamingMessages({
      filePath: 'src/features/tasks/TaskBar.vue',
      code: [
        '<script setup lang="ts">',
        'interface TaskBarProps { operationId: number }',
        'function uploadFiles() {}',
        'function revokePreview() {}',
        'function returnToSelection() {}',
        'const uploadReceiptsById = new Map()',
        'const imageSize: [number, number] = [1, 2]',
        'const imageWidths = images.map(image => image.width)',
        '</script>',
      ].join('\n'),
    })
    expect(validMessages).toEqual([])
  })

  it('checks local members inside a response type without renaming serialized fields', async () => {
    const namingMessages = await collectNamingMessages({
      filePath: 'src/api/assetTypes.ts',
      code: [
        'interface AssetResponse { asset_id: number; isAssetReady: string; rerecheck(): void; loadAsset(): void }',
        'interface LocalState { bad_name: string }',
      ].join('\n'),
    })
    expect(hasNamingCode(namingMessages, 'boolean-conflict', 'isAssetReady')).toBe(true)
    expect(hasNamingCode(namingMessages, 'missing-action', 'rerecheck')).toBe(true)
    expect(hasNamingCode(namingMessages, 'casing', 'bad_name')).toBe(true)
    expect(namingMessages.some(namingMessage => /"(asset_id|loadAsset)"/.test(namingMessage.message))).toBe(false)
  })

  it('checks local roles next to transport fields and preserves public wire keys', async () => {
    const findings = await collectNamingMessages({
      filePath: 'src/api/assetTypes.ts',
      code: [
        'interface AssetResponse { asset_id: number; row_version: number }',
        'interface LocalOptions { session: string; bad_name: number }',
        'interface AssetResult { session: string }',
        'const { asset_id: assetId } = response',
      ].join('\n'),
    })
    expect(findings.filter(finding => finding.message.includes('"session"'))).toHaveLength(2)
    expect(hasNamingCode(findings, 'casing', 'bad_name')).toBe(true)
    expect(findings.some(finding => finding.message.includes('asset_id'))).toBe(false)
  })

  it.each([
    ['const nameKey = "asset"; const nodeRegistry = { [nameKey]: 1, asset: 2 }', 'duplicate-registration', 'asset'],
    ['api.addCustomEventListener("astrophoto.BadEvent", listen)', 'protocol-name', 'astrophoto.BadEvent'],
    ['localStorage.setItem("AstroPhoto..Sort", "time")', 'protocol-name', 'AstroPhoto..Sort'],
    ['client.callTool("BadName")', 'protocol-name', 'BadName'],
    ['import { ApiError } from "@/api/errors"; new ApiError({ kind: "http", code: "badCode" })', 'protocol-name', 'badCode'],
    ['function useImportPlan() { return { draft: { rerecheck: () => check() } } }', 'missing-action', 'rerecheck'],
    ['const image2 = 1', 'numeric-placeholder', 'image2'],
    ['const previousCurrentImage = 1', 'direction-conflict', 'previousCurrentImage'],
    ['const assetImportAssetImportCount = 1', 'repeated-phrase', 'assetImportAssetImportCount'],
    ['import { previewId as session } from "./preview"', 'generic-name', 'session'],
    ['const assetId = 3; export { assetId as data }', 'opaque-object', 'data'],
    ['type AssetPair<T, U> = [T, U]', 'generic-role', 'U'],
    ['function readAssetStatus(): boolean { return true }', 'predicate-function', 'readAssetStatus'],
    ['const readAssetStatus = () => true', 'predicate-function', 'readAssetStatus'],
    ['const assetLookup = () => 1', 'missing-action', 'assetLookup'],
    ['function useImportPlan() { return { rerecheck: () => check() } }', 'missing-action', 'rerecheck'],
    ['function useImportPlan() { return { handleUserData() {} } }', 'vague-action', 'handleUserData'],
    ['const loadMoreBusy = ref<"image" | "video" | null>(null)', 'boolean-conflict', 'loadMoreBusy'],
    ['const isAssetReady = computed(() => 12)', 'boolean-conflict', 'isAssetReady'],
    ['const isAssetReady = shallowRef<number>(1)', 'boolean-conflict', 'isAssetReady'],
    ['const assetRequest = new AbortController()', 'resource-role', 'assetRequest'],
    ['const previewDelayMs = setTimeout(refresh, 10)', 'resource-role', 'previewDelayMs'],
    ['const captureTimeSeconds = Date.now()', 'unit-conflict', 'captureTimeSeconds'],
    ['const imageWidthPixels = new Uint16Array(10).byteLength', 'unit-conflict', 'imageWidthPixels'],
    ['const imagePixelCount = new Uint8Array(10).length', 'pixel-representation', 'imagePixelCount'],
    ['const previewFloat32Pixels = new Uint16Array(10)', 'pixel-representation', 'previewFloat32Pixels'],
    ['const viewportWidthPixels = element.getBoundingClientRect().width', 'coordinate-space', 'viewportWidthPixels'],
    ['const nodeRegistry = { "asset": 1, ["asset"]: 2 }', 'duplicate-registration', 'asset'],
    ['/** Do the work. */\nfunction saveAssetDraft() {}', 'jsdoc-content', 'saveAssetDraft'],
    ['/** @param oldName Created image. */\nfunction saveAssetDraft(assetId: number) {}', 'jsdoc-param', 'oldName'],
    ['/** @returns Result. */\nfunction saveAssetDraft(): void {}', 'jsdoc-return', 'saveAssetDraft'],
  ])('reports the expected code and symbol for %s', async (fixtureCode, expectedDiagnosticCode, expectedBindingName) => {
    const findings = await collectNamingMessages({ code: fixtureCode })
    expect(hasNamingCode(findings, expectedDiagnosticCode, expectedBindingName), JSON.stringify(findings)).toBe(true)
  })

  it('checks the effective HTTP code from the imported API error class', async () => {
    const namingMessages = await collectNamingMessages({
      code: [
        'import { ApiError as ResponseError } from "@/api/errors"',
        'import { ApiError } from "vendor/errors"',
        'new ResponseError({ ...options, "kind": "http", ["code"]: "badCode" })',
        'new ResponseError({ kind: "http", code: "unknown", ...options })',
        'new ResponseError({ kind: "timeout", code: "timeout" })',
        'new ApiError({ kind: "http", code: "external" })',
      ].join('\n'),
    })
    expect(namingMessages.filter(namingMessage => namingMessage.message.startsWith('[naming/protocol-name]'))
      .map(namingMessage => namingMessage.line)).toEqual([3])
  })

  it('adds numeric registry keys before converting them to property names', async () => {
    const namingMessages = await collectNamingMessages({
      code: 'const baseId = 1; const assetRegistry = { [baseId + baseId]: 0, "11": 1, "2": 2 }',
    })
    expect(hasNamingCode(namingMessages, 'duplicate-registration', '2')).toBe(true)
    expect(hasNamingCode(namingMessages, 'duplicate-registration', '11')).toBe(false)
  })

  it('distinguishes array slices from text slices and scalar reductions', async () => {
    const namingMessages = await collectNamingMessages({
      code: [
        'const assetTitle = "M31".slice(1)',
        'const assetLabel = "M".concat("31")',
        'const frameTotal = [1,2].reduceRight((sum, count) => sum + count, 0)',
        'const frameWindow = [1,2].slice(1)',
        'const frameGroup = [1,2].concat([3])',
      ].join('\n'),
    })
    const collectionMessages = namingMessages.filter(namingMessage => namingMessage.message.startsWith('[naming/collection-semantics]'))
    expect(collectionMessages).toHaveLength(2)
    expect(hasNamingCode(collectionMessages, 'collection-semantics', 'frameWindow')).toBe(true)
    expect(hasNamingCode(collectionMessages, 'collection-semantics', 'frameGroup')).toBe(true)
  })

  it('checks resource roles when conditional branches allocate equivalent resources', async () => {
    const namingMessages = await collectNamingMessages({
      code: [
        'const assetRequest = retry ? new AbortController() : new AbortController()',
        'const previewRequest = retry ? new AbortController() : new AbortController().signal',
      ].join('\n'),
    })
    expect(hasNamingCode(namingMessages, 'resource-role', 'assetRequest')).toBe(true)
    expect(hasNamingCode(namingMessages, 'resource-role', 'previewRequest')).toBe(false)
  })

  it('does not guess types or treat commands returning success as queries', async () => {
    const findings = await collectNamingMessages({
      code: [
        'type MediaType = "image" | "video"',
        'const loadingMoreMediaType = ref<MediaType | null>(null)',
        'const currentMediaType = computed(() => preview ? "image" : false)',
        'const assetToken = ref<UnknownType | boolean>()',
        'function submitAssetDraft() { sendDraft(); return true }',
        'const previewDelaySeconds = Date.now() / 1000',
        'const viewportWidthCssPixels = element.getBoundingClientRect().width',
        'const assetAbortController = new AbortController()',
        'const previewTimer = setTimeout(refresh, 1000)',
        'const assetBatchSize = 3',
        'function repairFile() {}',
        'function expandPreview() {}',
        'function generateGrid() {}',
        'function prepareDestination() {}',
        'function activateLeaf() {}',
        'function listAssets() {}',
        'function endSlider() {}',
        'function takeAssetRecords() {}',
        'type AssetPair<TInput, TResult> = [TInput, TResult]',
      ].join('\n'),
    })
    expect(findings).toEqual([])
  })

  it('recognizes observer methods only on the class bound to a browser observer', async () => {
    const namingMessages = await collectNamingMessages({
      code: [
        'import { vi as testRuntime } from "vitest"',
        'class PreviewObserver { takeRecords() { return [] } }',
        'testRuntime.stubGlobal("IntersectionObserver", PreviewObserver)',
        'class AssetObserver { takeRecords() { return [] } }',
        'function installObserver(testRuntime: any) {',
        '  class PreviewObserver { takeRecords() { return [] } }',
        '  testRuntime.stubGlobal("IntersectionObserver", PreviewObserver)',
        '}',
      ].join('\n'),
    })
    expect(namingMessages.filter(namingMessage => namingMessage.message.includes('"takeRecords"'))
      .map(namingMessage => namingMessage.line)).toEqual([4, 6])
  })

  it('checks project parameters even if the function shares a host hook name', async () => {
    const findings = await collectNamingMessages({
      code: [
        'function execute(session: string) {}',
        'class LocalController { dispose(session: string) {} }',
        'class HostListener extends EventTarget { addCustomEventListener(type: string, listener: EventListener, session: string) {} }',
      ].join('\n'),
    })
    expect(findings.filter(finding => finding.message.includes('"session"'))).toHaveLength(3)
  })

  it('preserves local decoding errors and external component aliases', async () => {
    const findings = await collectNamingMessages({
      code: [
        'import { ApiError } from "@/api/errors"',
        'export { default as Button } from "@comfyorg/design-system/button/Button"',
        'new ApiError({ kind: "decode", code: "json" })',
        'new ApiError({ kind: "http", code: "INVALID_REQUEST" })',
      ].join('\n'),
    })
    expect(findings).toEqual([])
  })

  it('checks scoped slots, model bindings and emitted payload labels', async () => {
    const findings = await collectNamingMessages({
      filePath: fixtureComponent,
      code: [
        '<script setup lang="ts">',
        'defineSlots<{ session(props: { itemId: number }): unknown }>()',
        'const isDraftReady = defineModel<string>("draftTitle")',
        'const emit = defineEmits<{ assetSaved: [session: string] }>()',
        '</script>',
        '<template><button @click="emit(\'handleData\', 1)" /></template>',
      ].join('\n'),
    })
    expect(hasNamingCode(findings, 'boolean-conflict', 'isDraftReady')).toBe(true)
    expect(findings.filter(finding => finding.message.includes('"session"'))).toHaveLength(2)
    expect(hasNamingCode(findings, 'vague-action', 'handleData')).toBe(true)
  })

  it('audits duplicate findings, retired paths, clean files and parse failures without editing history', async () => {
    const reportModulePath = '../../eslint/generate-naming-baseline.mjs'
    const { buildNamingReport } = await import(reportModulePath)
    const historicalPath = 'src/features/assets/reportFixture.ts'
    const diagnosticFingerprint = 'astrophotoNaming/naming|generic-name|"module"|"session"'
    const originalHistory = { [historicalPath]: [diagnosticFingerprint], 'tests/retired.test.ts': [diagnosticFingerprint] }
    const sampleViolation = { line: 2, column: 4, ruleId: namingRuleId, message: '[naming/generic-name] "session" @ "module": Name the owning flow.' }
    const auditReport = buildNamingReport([
      { filePath: resolve(frontendRoot, historicalPath), messages: [sampleViolation, sampleViolation] },
      { filePath: resolve(frontendRoot, 'tests/clean.test.ts'), messages: [] },
      { filePath: resolve(frontendRoot, 'vite.config.mts'), messages: [{ fatal: true, message: 'Parse error' }] },
    ], { baseline: originalHistory }, frontendRoot)
    expect(auditReport.totals).toEqual({ files: 3, raw: 2, matched: 1, remaining: 1, stale: 1, failures: 1 })
    expect(auditReport.groups.production.raw).toBe(2)
    expect(auditReport.groups.tests.files).toBe(1)
    expect(auditReport.groups.config.failures).toBe(1)
    expect(auditReport.files[0].diagnostics[1]).toMatchObject({ historical: false, line: 2, column: 4 })
    expect(originalHistory[historicalPath]).toEqual([diagnosticFingerprint])
  })

  it('resolves imported media types through a project re-export and respects local shadowing', async () => {
    const findings = await collectNamingMessages({
      filePath: 'src/features/assets/composables/importFixture.ts',
      code: [
        'import type { MediaType } from "../model/types"',
        'import { ref as makeRef } from "vue"',
        'const loadMoreBusy = makeRef<MediaType | null>(null)',
        'function loadAssetPage(makeRef: () => unknown) { const isAssetReady = makeRef(12) }',
      ].join('\n'),
    })
    expect(hasNamingCode(findings, 'boolean-conflict', 'loadMoreBusy')).toBe(true)
    expect(hasNamingCode(findings, 'boolean-conflict', 'isAssetReady')).toBe(false)
  })

  it('stores a sorted path-to-fingerprint multiset without core history', () => {
    const baselinePath = resolve(frontendRoot, 'eslint/naming-baseline.json')
    const namingBaseline = JSON.parse(readFileSync(baselinePath, 'utf8')) as Record<string, string[]>
    const paths = Object.keys(namingBaseline)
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
