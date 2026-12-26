import { readFileSync } from 'node:fs'
import { dirname, relative, resolve, sep } from 'node:path'
import process from 'node:process'
import { fileURLToPath } from 'node:url'
import { ESLint } from 'eslint'
import eslintConfig from '../eslint.config.mjs'
import { getBaselineCounts, NAMING_TARGET_FILES, permitsNamingHistory } from './naming-rule.mjs'
import { createNamingFingerprint, NAMING_RULE_ID, parseNamingMessage, validateNamingBaseline } from './naming-semantics.mjs'

const frontendRoot = resolve(dirname(fileURLToPath(import.meta.url)), '..')
const baselinePath = resolve(frontendRoot, 'eslint/naming-baseline.json')

function isCorePath(relativePath) {
  return relativePath.split('/').includes('core')
}

function createGenerationConfig() {
  return eslintConfig.map(config => {
    if (!config.rules?.[NAMING_RULE_ID])
      return config
    const currentRule = config.rules[NAMING_RULE_ID]
    const currentOptions = Array.isArray(currentRule)
      ? (typeof currentRule[1] === 'object' ? currentRule[1] : {})
      : {}
    return {
      ...config,
      rules: {
        ...config.rules,
        [NAMING_RULE_ID]: ['error', { ...currentOptions, baseline: {} }],
      },
    }
  })
}

export function buildNamingBaseline(lintResults, rootDir = frontendRoot) {
  const baseline = {}
  for (const lintResult of lintResults) {
    const relativePath = relative(rootDir, lintResult.filePath).split(sep).join('/')
    for (const lintMessage of lintResult.messages) {
      if (lintMessage.fatal || !lintMessage.ruleId)
        throw new Error(relativePath + ': ' + lintMessage.message)
      if (lintMessage.ruleId !== NAMING_RULE_ID)
        continue
      const parsed = parseNamingMessage(lintMessage.message)
      if (!parsed)
        throw new Error(`Cannot parse naming violation: ${lintMessage.message}`)
      if (isCorePath(relativePath))
        throw new Error(`Core paths cannot use naming history: ${relativePath}: ${lintMessage.message}`)
      const fingerprint = createNamingFingerprint(parsed.code, parsed.symbol, parsed.scope)
      baseline[relativePath] ??= []
      baseline[relativePath].push(fingerprint)
    }
  }
  const sorted = {}
  for (const relativePath of Object.keys(baseline).sort())
    sorted[relativePath] = baseline[relativePath].sort()
  return validateNamingBaseline(sorted)
}

export function buildNamingReport(lintResults, options, rootDir = frontendRoot) {
  const files = []
  const totals = { files: 0, raw: 0, matched: 0, remaining: 0, stale: 0, failures: 0 }
  const groups = {}
  const visited = new Set()
  function collect(path, messages, missing = false) {
    const group = path.startsWith('tests/') || /\.(test|spec)\.ts$/.test(path)
      ? 'tests' : path.startsWith('src/') || path === 'frontend-entry.ts' ? 'production' : 'config'
    const counts = getBaselineCounts(options.baseline, path)
    const historyAllowed = permitsNamingHistory(path, options)
    const diagnostics = []
    const failures = []
    let matched = 0
    for (const message of messages) {
      if (message.fatal || !message.ruleId) {
        failures.push({ line: message.line, message: message.message })
        continue
      }
      if (message.ruleId !== NAMING_RULE_ID) continue
      const parsed = parseNamingMessage(message.message)
      if (!parsed) throw new Error('Unrecognized naming diagnostic in ' + path)
      const key = createNamingFingerprint(parsed.code, parsed.symbol, parsed.scope)
      const count = counts.get(key) ?? 0
      const historical = historyAllowed && count > 0
      if (historical) {
        counts.set(key, count - 1)
        matched++
      }
      diagnostics.push({ ...parsed, line: message.line, column: message.column, historical, message: message.message })
    }
    const unused = Object.fromEntries([...counts].filter(([, count]) => count > 0))
    const stale = Object.values(unused).reduce((sum, count) => sum + count, 0)
    const raw = diagnostics.length
    const stats = { files: missing ? 0 : 1, raw, matched, remaining: raw - matched, stale, failures: failures.length }
    groups[group] ??= {}
    for (const [key, count] of Object.entries(stats)) {
      groups[group][key] = (groups[group][key] ?? 0) + count
      totals[key] += count
    }
    files.push({ path, missing, group, diagnostics, failures, unused })
    visited.add(path)
  }
  for (const result of lintResults)
    collect(relative(rootDir, result.filePath).split(sep).join('/'), result.messages)
  for (const path of Object.keys(options.baseline ?? {}))
    if (!visited.has(path)) collect(path, [], true)
  return { totals, groups, files }
}

async function scanNamingTargets() {
  const eslint = new ESLint({
    cwd: frontendRoot,
    overrideConfigFile: true,
    overrideConfig: createGenerationConfig(),
  })
  return eslint.lintFiles(NAMING_TARGET_FILES)
}

export async function generateNamingBaseline() {
  return buildNamingBaseline(await scanNamingTargets())
}

function formatBaseline(namingBaseline) {
  return `${JSON.stringify(namingBaseline, null, 2)}\n`
}

const invokedDirectly = process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)

if (invokedDirectly) {
  const mode = process.argv[2]
  if (process.argv.length > 3 || !['--check', '--report'].includes(mode)) {
    process.stderr.write('Use --report for a strict audit or --check to compare the saved baseline.\n')
    process.exitCode = 2
  } else if (mode === '--report') {
    const options = eslintConfig.find(config => config.rules?.[NAMING_RULE_ID]).rules[NAMING_RULE_ID][1]
    const report = buildNamingReport(await scanNamingTargets(), options)
    process.stdout.write(JSON.stringify(report) + '\n')
    process.exitCode = report.totals.failures || !report.totals.files ? 2 : Number(report.totals.raw > 0)
  } else if (readFileSync(baselinePath, 'utf8') !== formatBaseline(await generateNamingBaseline())) {
    process.stderr.write('Naming history differs from current findings. Review --report before retiring resolved entries.\n')
    process.exitCode = 1
  }
}
