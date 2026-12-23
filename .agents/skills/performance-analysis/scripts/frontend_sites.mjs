import { readFileSync } from 'node:fs'
import { createRequire } from 'node:module'
import { basename, extname, relative, resolve } from 'node:path'
import { pathToFileURL } from 'node:url'

const frontendRequire = createRequire(new URL('../../../../src/frontend/package.json', import.meta.url))
const ts = frontendRequire('typescript')
const vueParser = frontendRequire('vue-eslint-parser')
const typescriptEslint = frontendRequire('typescript-eslint')

const TS_KINDS = new Map([
  ['.ts', ts.ScriptKind.TS],
  ['.mts', ts.ScriptKind.TS],
  ['.cts', ts.ScriptKind.TS],
  ['.tsx', ts.ScriptKind.TSX],
  ['.js', ts.ScriptKind.JS],
  ['.mjs', ts.ScriptKind.JS],
  ['.cjs', ts.ScriptKind.JS],
  ['.jsx', ts.ScriptKind.JSX],
])
const ASSIGNMENTS = new Set(['=', '+=', '-=', '*=', '/=', '%=', '**=', '<<=', '>>=', '>>>=', '&=', '|=', '^=', '&&=', '||=', '??='])
const COMPARISONS = new Set(['==', '!=', '===', '!==', '<', '>', '<=', '>=', 'in', 'instanceof'])
const LOGICAL = new Set(['&&', '||', '??'])

class SourcePositions {
  constructor(text) {
    this.text = text
    this.starts = [0]
    for (let i = 0; i < text.length; i++) {
      if (text.charCodeAt(i) === 10) this.starts.push(i + 1)
    }
  }

  at(offset) {
    const bounded = Math.max(0, Math.min(this.text.length, offset))
    let low = 0
    let high = this.starts.length
    while (low + 1 < high) {
      const middle = (low + high) >> 1
      if (this.starts[middle] <= bounded) low = middle
      else high = middle
    }
    return { line: low + 1, column: bounded - this.starts[low] + 1 }
  }
}

function cleanPath(filePath) {
  return filePath.replaceAll('\\', '/').replace(/^\.\//, '')
}

function compact(text, limit = 72) {
  const value = text.replace(/\s+/g, ' ').trim()
  return value.length > limit ? `${value.slice(0, limit - 3)}...` : value
}

function bindingName(name, sourceFile) {
  if (ts.isIdentifier(name)) return name.text
  return compact(name.getText(sourceFile))
}

function callbackLabel(node, sourceFile) {
  const parent = node.parent
  if (parent && (ts.isCallExpression(parent) || ts.isNewExpression(parent))) {
    return `${compact(parent.expression.getText(sourceFile), 42)}:callback`
  }
  if (parent && ts.isVariableDeclaration(parent)) return bindingName(parent.name, sourceFile)
  if (parent && (ts.isPropertyAssignment(parent) || ts.isPropertyDeclaration(parent) || ts.isMethodDeclaration(parent))) {
    return compact(parent.name.getText(sourceFile), 42)
  }
  if (ts.isFunctionExpression(node) && node.name) return node.name.text
  return 'callback'
}

function functionLabel(node, sourceFile) {
  const ownName = node.name
  const owner = node.parent
  if (owner && (ts.isClassDeclaration(owner) || ts.isClassExpression(owner)) && owner.name) {
    return `${owner.name.text}.${ownName ? ownName.getText(sourceFile) : 'anonymous'}`
  }
  if (ownName) return ownName.text
  if (ts.isArrowFunction(node) || ts.isFunctionExpression(node)) return callbackLabel(node, sourceFile)
  if (owner && ts.isVariableDeclaration(owner)) return bindingName(owner.name, sourceFile)
  if (owner && (ts.isPropertyAssignment(owner) || ts.isPropertyDeclaration(owner))) return compact(owner.name.getText(sourceFile), 42)
  return 'anonymous'
}

function addRecord(records, positions, offset, scope, op, baseName, extra = {}) {
  const loc = positions.at(offset)
  records.push({
    _offset: offset,
    _sequence: records.length,
    location: `${positions.file}:${loc.line}`,
    column: loc.column,
    scope,
    op,
    name: baseName,
    ...extra,
  })
}

function addParseGaps(records, positions, diagnostics, sourceFile, baseOffset, scope) {
  for (const diagnostic of diagnostics ?? []) {
    const local = typeof diagnostic.start === 'number' ? diagnostic.start : 0
    const offset = Math.max(0, Math.min(positions.text.length, baseOffset + local))
    const message = ts.flattenDiagnosticMessageText(diagnostic.messageText, ' ')
    addRecord(records, positions, offset, scope, 'gap', 'gap:parse', { detail: message })
  }
}

function analyzeTypeScript(sourceFile, records, positions, baseScope, baseOffset = 0) {
  const visit = (node, scope) => {
    const add = (offset, op, name) => addRecord(records, positions, baseOffset + offset, scope, op, name)
    let childScope = scope
    if (ts.isFunctionDeclaration(node) || ts.isMethodDeclaration(node) || ts.isConstructorDeclaration(node)
      || ts.isGetAccessorDeclaration(node) || ts.isSetAccessorDeclaration(node)
      || ts.isArrowFunction(node) || ts.isFunctionExpression(node)) {
      if (ts.isArrowFunction(node) || ts.isFunctionExpression(node)) {
        const label = callbackLabel(node, sourceFile)
        add(node.getStart(sourceFile), 'callback', `callback:${label}`)
      }
      childScope = `${scope}/function:${functionLabel(node, sourceFile)}`
    } else if (ts.isClassDeclaration(node) || ts.isClassExpression(node)) {
      childScope = `${scope}/class:${node.name ? node.name.text : 'anonymous'}`
    }

    if (ts.isCallExpression(node)) {
      add(node.getStart(sourceFile), 'call', `call:${compact(node.expression.getText(sourceFile))}`)
    } else if (ts.isNewExpression(node)) {
      add(node.getStart(sourceFile), 'construct', `new:${compact(node.expression.getText(sourceFile))}`)
    } else if (ts.isAwaitExpression(node)) {
      add(node.getStart(sourceFile), 'await', 'await')
    } else if (ts.isReturnStatement(node)) {
      add(node.getStart(sourceFile), 'return', 'return')
    } else if (ts.isIfStatement(node)) {
      add(node.getStart(sourceFile), 'branch', 'if')
    } else if (ts.isConditionalExpression(node)) {
      add(node.getStart(sourceFile), 'branch', 'ternary')
    } else if (ts.isSwitchStatement(node)) {
      add(node.getStart(sourceFile), 'branch', 'switch')
    } else if (ts.isCaseClause(node)) {
      add(node.getStart(sourceFile), 'branch', 'case')
    } else if (ts.isDefaultClause(node)) {
      add(node.getStart(sourceFile), 'branch', 'default')
    } else if (ts.isForStatement(node) || ts.isForInStatement(node) || ts.isForOfStatement(node)
      || ts.isWhileStatement(node) || ts.isDoStatement(node)) {
      const text = ts.SyntaxKind[node.kind].replace('Statement', '').toLowerCase()
      add(node.getStart(sourceFile), 'branch', text)
    } else if (ts.isVariableDeclaration(node)) {
      add(node.getStart(sourceFile), 'assignment', `assign:${bindingName(node.name, sourceFile)}`)
    } else if (ts.isBinaryExpression(node)) {
      const operator = node.operatorToken.getText(sourceFile)
      const at = node.operatorToken.getStart(sourceFile)
      const left = compact(node.left.getText(sourceFile), 42)
      if (ASSIGNMENTS.has(operator)) {
        add(at, 'assignment', `assign:${left}`)
      } else if (COMPARISONS.has(operator)) {
        add(at, 'comparison', `compare:${operator}:${left}`)
      } else if (LOGICAL.has(operator)) {
        add(at, 'branch', `branch:${operator}`)
      }
    } else if ((ts.isPrefixUnaryExpression(node) || ts.isPostfixUnaryExpression(node))
      && (node.operator === ts.SyntaxKind.PlusPlusToken || node.operator === ts.SyntaxKind.MinusMinusToken)) {
      add(node.getStart(sourceFile), 'assignment', `update:${compact(node.operand.getText(sourceFile), 42)}`)
    }

    ts.forEachChild(node, child => visit(child, childScope))
  }
  visit(sourceFile, baseScope)
}

function parseEmbeddedCode(raw, absoluteStart, records, positions, scope) {
  if (!raw.trim()) return
  const file = `${positions.file}#template.ts`
  const sourceFile = ts.createSourceFile(file, raw, ts.ScriptTarget.Latest, true, ts.ScriptKind.TS)
  addParseGaps(records, positions, sourceFile.parseDiagnostics, sourceFile, absoluteStart, scope)
  analyzeTypeScript(sourceFile, records, positions, scope, absoluteStart)
}

function directiveArgument(directive) {
  const argument = directive.key.argument
  if (!argument) return ''
  if (argument.type === 'VIdentifier') return argument.name
  return argument.type === 'VExpressionContainer' ? `[${directiveArgumentText(argument)}]` : '?'
}

function directiveArgumentText(container) {
  const expression = container.expression
  return expression ? expression.type : '?'
}

function parseExpressionContainer(container, scope, records, positions, source) {
  const expression = container?.expression
  if (!expression) {
    const raw = container ? source.slice(container.range[0], container.range[1]).replace(/^["']|["']$/g, '').trim() : ''
    if (raw) addRecord(records, positions, container.range[0], scope, 'gap', 'gap:expression', { detail: 'expression was not parsed' })
    return
  }
  if (expression.type === 'VSlotScopeExpression') {
    addRecord(records, positions, expression.range[0], scope, 'gap', 'gap:slot-scope', { detail: 'slot scope defaults were not split from binding patterns' })
    return
  }
  if (expression.type === 'VFilterSequenceExpression' || expression.type === 'VGenericExpression') {
    addRecord(records, positions, expression.range[0], scope, 'gap', 'gap:expression-kind', { detail: expression.type })
    return
  }
  const target = expression.type === 'VForExpression' ? expression.right : expression
  if (!target?.range) {
    addRecord(records, positions, container.range[0], scope, 'gap', 'gap:expression-range', { detail: 'expression range unavailable' })
    return
  }
  parseEmbeddedCode(source.slice(target.range[0], target.range[1]), target.range[0], records, positions, scope)
}

function analyzeVueTemplate(template, records, positions, source) {
  const walk = (node, parentPath) => {
    if (node.type === 'VExpressionContainer') {
      const owner = parentPath.join('>') || 'root'
      addRecord(records, positions, node.range[0], `template:${owner}`, 'vue-interpolation', 'interpolate')
      parseExpressionContainer(node, `template:${owner}`, records, positions, source)
      return
    }
    if (node.type !== 'VElement') return
    const path = [...parentPath, node.rawName || node.name]
    const scope = `template:${path.join('>')}`
    for (const attribute of node.startTag?.attributes ?? []) {
      if (!attribute.directive) continue
      const kind = attribute.key.name.name
      const argument = directiveArgument(attribute)
      const modifiers = (attribute.key.modifiers ?? []).map(item => item.name)
      const suffix = modifiers.length ? `.${modifiers.join('.')}` : ''
      const label = kind === 'on' ? `@${argument}${suffix}` : kind === 'bind' ? `:${argument}${suffix}` : `v-${kind}${argument ? `:${argument}` : ''}${suffix}`
      const op = kind === 'on' ? 'vue-event' : 'vue-binding'
      addRecord(records, positions, attribute.range[0], scope, op, `${op}:${label}`)
      if (attribute.key.argument?.type === 'VExpressionContainer') {
        parseExpressionContainer(attribute.key.argument, scope, records, positions, source)
      }
      if (attribute.value) parseExpressionContainer(attribute.value, scope, records, positions, source)
    }
    for (const child of node.children ?? []) walk(child, path)
  }
  walk(template, [])
}

function staticAttribute(element, name) {
  const attribute = element.startTag?.attributes?.find(item => !item.directive && item.key.name === name)
  return attribute?.value?.value
}

function analyzeVue(source, filePath, records, positions) {
  let parsed
  try {
    parsed = vueParser.parseForESLint(source, {
      filePath,
      sourceType: 'module',
      ecmaVersion: 'latest',
      parser: typescriptEslint.parser,
      parserOptions: { sourceType: 'module', ecmaVersion: 'latest' },
    })
  } catch (error) {
    addRecord(records, positions, 0, 'vue', 'gap', 'gap:vue-parse', { detail: String(error?.message ?? error) })
    return
  }

  let documentNode = null
  try {
    documentNode = parsed.services?.getDocumentFragment?.() ?? null
  } catch (error) {
    addRecord(records, positions, 0, 'vue', 'gap', 'gap:vue-document', { detail: String(error?.message ?? error) })
  }

  if (documentNode) {
    let scriptIndex = 0
    for (const element of documentNode.children ?? []) {
      if (element.type !== 'VElement' || element.name.toLowerCase() !== 'script') continue
      scriptIndex++
      const setup = element.startTag?.attributes?.some(item => !item.directive && item.key.name === 'setup')
      const scope = `vue-script:${setup ? 'setup' : 'default'}${scriptIndex > 1 ? `#${scriptIndex}` : ''}`
      const at = element.range?.[0] ?? 0
      if (staticAttribute(element, 'src')) {
        addRecord(records, positions, at, scope, 'gap', 'gap:vue-script-src', { detail: 'external script source is not analyzed' })
        continue
      }
      const lang = (staticAttribute(element, 'lang') || 'js').toLowerCase()
      const kind = TS_KINDS.get(`.${lang}`)
      if (!kind) {
        addRecord(records, positions, at, scope, 'gap', 'gap:vue-script-lang', { detail: `unsupported script lang: ${lang}` })
        continue
      }
      const start = element.startTag?.range?.[1]
      const end = element.endTag?.range?.[0] ?? source.length
      if (typeof start !== 'number' || end <= start) continue
      const masked = source.slice(0, start).replace(/[^\r\n]/g, ' ')
        + source.slice(start, end)
        + source.slice(end).replace(/[^\r\n]/g, ' ')
      const sourceFile = ts.createSourceFile(filePath, masked, ts.ScriptTarget.Latest, true, kind)
      addParseGaps(records, positions, sourceFile.parseDiagnostics, sourceFile, 0, scope)
      analyzeTypeScript(sourceFile, records, positions, `${scope}/module`)
    }
  }

  const template = parsed.ast?.templateBody
  if (template) {
    analyzeVueTemplate(template, records, positions, source)
    for (const error of template.errors ?? []) {
      const at = typeof error.index === 'number' ? error.index : (error.node?.range?.[0] ?? 0)
      addRecord(records, positions, at, 'template:vue', 'gap', 'gap:vue-template', { detail: error.message || String(error) })
    }
    return
  }

  const declared = documentNode?.children?.find(item => item.type === 'VElement' && item.name.toLowerCase() === 'template')
  if (declared) {
    const lang = (staticAttribute(declared, 'lang') || 'html').toLowerCase()
    addRecord(records, positions, declared.range?.[0] ?? 0, 'template:vue', 'gap', 'gap:vue-template-lang', { detail: `unsupported template lang: ${lang}` })
  }
}

function finalize(records) {
  records.sort((left, right) => left._offset - right._offset || left._sequence - right._sequence)
  return records.map(({ _offset, _sequence, ...record }) => ({ ...record, name: compact(record.name, 96) }))
}

export function analyzeSource(source, filePath, displayPath = cleanPath(filePath)) {
  const positions = new SourcePositions(source)
  positions.file = displayPath
  const records = []
  const extension = extname(filePath).toLowerCase()
  const kind = TS_KINDS.get(extension)
  if (extension === '.vue') {
    analyzeVue(source, filePath, records, positions)
  } else if (kind) {
    const sourceFile = ts.createSourceFile(filePath, source, ts.ScriptTarget.Latest, true, kind)
    addParseGaps(records, positions, sourceFile.parseDiagnostics, sourceFile, 0, 'module')
    analyzeTypeScript(sourceFile, records, positions, 'module')
  } else {
    addRecord(records, positions, 0, 'file', 'gap', 'gap:extension', { detail: `unsupported extension: ${extension || '(none)'}` })
  }
  return finalize(records)
}

export function analyzeFile(filePath, cwd = process.cwd()) {
  const absolute = resolve(cwd, filePath)
  const relativePath = relative(cwd, absolute).replaceAll('\\', '/')
  const displayPath = relativePath && !relativePath.startsWith('..') ? relativePath : cleanPath(filePath)
  try {
    return analyzeSource(readFileSync(absolute, 'utf8'), absolute, displayPath)
  } catch (error) {
    return [{
      location: `${displayPath}:1`,
      column: 1,
      scope: 'file',
      op: 'gap',
      name: 'gap:read',
      detail: String(error?.message ?? error),
    }]
  }
}

function runCli(args) {
  if (!args.length) {
    process.stderr.write(`usage: node ${basename(process.argv[1])} FILE [FILE...]\n`)
    process.exitCode = 2
    return
  }
  for (const file of args) {
    for (const record of analyzeFile(file)) process.stdout.write(`${JSON.stringify(record)}\n`)
  }
}

if (process.argv[1] && import.meta.url === pathToFileURL(resolve(process.argv[1])).href) {
  runCli(process.argv.slice(2))
}
