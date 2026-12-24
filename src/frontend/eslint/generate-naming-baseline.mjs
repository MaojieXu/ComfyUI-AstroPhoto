import { mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { dirname, relative, resolve, sep } from 'node:path'
import process from 'node:process'
import { fileURLToPath } from 'node:url'
import { ESLint } from 'eslint'
import eslintConfig from '../eslint.config.mjs'
import { NAMING_TARGET_FILES } from './naming-rule.mjs'
import { NAMING_RULE_ID, parseNamingMessage, validateNamingBaseline } from './naming-semantics.mjs'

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
      if (lintMessage.ruleId !== NAMING_RULE_ID)
        continue
      const parsed = parseNamingMessage(lintMessage.message)
      if (!parsed)
        throw new Error(`Cannot parse naming violation: ${lintMessage.message}`)
      if (isCorePath(relativePath))
        throw new Error(`Core paths cannot use naming history: ${relativePath}: ${lintMessage.message}`)
      const fingerprint = `${NAMING_RULE_ID}|${parsed.code}|${JSON.stringify(parsed.scope)}|${JSON.stringify(parsed.symbol)}`
      baseline[relativePath] ??= []
      baseline[relativePath].push(fingerprint)
    }
  }
  const sorted = {}
  for (const relativePath of Object.keys(baseline).sort())
    sorted[relativePath] = baseline[relativePath].sort()
  return validateNamingBaseline(sorted)
}

export async function generateNamingBaseline() {
  const eslint = new ESLint({
    cwd: frontendRoot,
    overrideConfigFile: true,
    overrideConfig: createGenerationConfig(),
  })
  const lintResults = await eslint.lintFiles(NAMING_TARGET_FILES)
  return buildNamingBaseline(lintResults)
}

function formatBaseline(namingBaseline) {
  return `${JSON.stringify(namingBaseline, null, 2)}\n`
}

const invokedDirectly = process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)

if (invokedDirectly) {
  const namingBaseline = await generateNamingBaseline()
  const serializedBaseline = formatBaseline(namingBaseline)
  if (process.argv.includes('--check')) {
    const currentBaseline = readFileSync(baselinePath, 'utf8')
    if (currentBaseline !== serializedBaseline) {
      process.stderr.write('Naming baseline differs from current source. Regenerate it with node eslint/generate-naming-baseline.mjs.\n')
      process.exitCode = 1
    }
  } else {
    mkdirSync(dirname(baselinePath), { recursive: true })
    writeFileSync(baselinePath, serializedBaseline)
    process.stdout.write(`Wrote ${Object.keys(namingBaseline).length} files to eslint/naming-baseline.json.\n`)
  }
}
