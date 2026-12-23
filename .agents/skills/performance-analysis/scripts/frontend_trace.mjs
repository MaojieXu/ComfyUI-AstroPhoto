import { createHash } from 'node:crypto'
import { createRequire } from 'node:module'
import { extname } from 'node:path'

export const TRACE_CHANNEL = '__astrophoto_frontend_trace_v1_8d4c2f__'

let cachedTypeScript

export function loadTypeScript() {
  if (!cachedTypeScript) {
    const frontendRequire = createRequire(new URL('../../../../src/frontend/package.json', import.meta.url))
    cachedTypeScript = frontendRequire('typescript')
  }
  return cachedTypeScript
}

export function instrument(source, filename, options = {}) {
  if (typeof source !== 'string') throw new TypeError('source must be a string')
  if (typeof filename !== 'string' || !filename) throw new TypeError('filename must be a non-empty string')
  const ts = options.typescript ?? loadTypeScript()
  if (extname(filename).toLowerCase() === '.vue') return instrumentVue(source, filename, ts)

  const state = createState(source, filename, ts)
  const language = scriptLanguage(filename)
  const transformed = transformScript(source, 0, filename, language, state)
  return finishResult(source, transformed.source, filename, language, state)
}

export function createCollector(instrumentations, options = {}) {
  const results = Array.isArray(instrumentations) ? instrumentations : [instrumentations]
  const handlers = Object.create(null)
  const events = []
  const clock = options.now ?? defaultClock
  let active = false
  let hadPrevious = false
  let previous
  let sequence = 0

  for (const result of results) {
    if (!result || !Array.isArray(result.sites)) throw new TypeError('collector expects instrument() results')
    for (const site of result.sites) {
      addHandler(site.enterKey, site, 'enter')
      addHandler(site.exitKey, site, 'exit')
    }
  }

  function addHandler(key, site, edge) {
    if (typeof key !== 'string' || !key) throw new TypeError('site key is missing')
    if (handlers[key]) throw new Error(`duplicate trace key: ${key}`)
    handlers[key] = () => {
      const sample = clock()
      if (typeof sample !== 'number' || !Number.isFinite(sample)) throw new TypeError('clock must return finite milliseconds')
      events.push({
        sequence: sequence++,
        timeNs: Math.round(sample * 1_000_000),
        edge,
        siteId: site.id,
        file: site.file,
        line: site.line,
        column: site.column,
        kind: site.kind,
        operation: site.operation,
      })
    }
  }

  const collector = {
    events,
    activate() {
      if (active) return collector
      hadPrevious = Object.prototype.hasOwnProperty.call(globalThis, TRACE_CHANNEL)
      previous = globalThis[TRACE_CHANNEL]
      globalThis[TRACE_CHANNEL] = handlers
      active = true
      return collector
    },
    dispose() {
      if (!active) return
      if (globalThis[TRACE_CHANNEL] === handlers) {
        if (hadPrevious) globalThis[TRACE_CHANNEL] = previous
        else delete globalThis[TRACE_CHANNEL]
      }
      active = false
    },
    clear() {
      events.length = 0
      sequence = 0
    },
  }
  return collector
}

function defaultClock() {
  return globalThis.performance?.now?.() ?? Date.now()
}

function createState(source, filename, ts) {
  return {
    source,
    filename,
    ts,
    lineStarts: buildLineStarts(source),
    sites: [],
    gaps: [],
    diagnostics: [],
    ordinal: 0,
  }
}

function finishResult(originalSource, transformedSource, filename, language, state) {
  state.sites.sort((left, right) => left.offset - right.offset || left.ordinal - right.ordinal)
  state.gaps.sort((left, right) => left.offset - right.offset)
  return {
    source: transformedSource,
    filename,
    language,
    sites: state.sites,
    gaps: state.gaps,
    diagnostics: state.diagnostics,
    transformed: transformedSource !== originalSource,
  }
}

function instrumentVue(source, filename, ts) {
  const state = createState(source, filename, ts)
  const blocks = findScriptBlocks(source)
  const patches = []
  let language = 'vue'

  const template = /<template\b/i.exec(source)
  if (template) recordGap(state, 'vue-template', template.index, 'Vue template expressions are outside script instrumentation')

  for (const block of blocks) {
    const content = source.slice(block.start, block.end)
    const blockLanguage = scriptLanguageFromAttributes(block.attributes)
    const result = transformScript(content, block.start, filename, blockLanguage, state)
    if (result.changed) patches.push({ start: block.start, end: block.end, text: result.source })
  }

  let output = source
  for (const patch of patches.sort((left, right) => right.start - left.start)) {
    output = output.slice(0, patch.start) + patch.text + output.slice(patch.end)
  }
  if (!blocks.length) recordGap(state, 'vue-script-missing', 0, 'Vue source contains no script block')
  return finishResult(source, output, filename, language, state)
}

function findScriptBlocks(source) {
  const blocks = []
  const open = /<script\b([^>]*)>/gi
  let match
  while ((match = open.exec(source))) {
    const start = open.lastIndex
    const close = /<\/script\s*>/gi
    close.lastIndex = start
    const endMatch = close.exec(source)
    if (!endMatch) break
    blocks.push({ start, end: endMatch.index, attributes: match[1] ?? '' })
    open.lastIndex = endMatch.index + endMatch[0].length
  }
  return blocks
}

function scriptLanguage(filename) {
  switch (extname(filename).toLowerCase()) {
    case '.tsx': return 'tsx'
    case '.jsx': return 'jsx'
    case '.js':
    case '.mjs':
    case '.cjs': return 'javascript'
    default: return 'typescript'
  }
}

function scriptLanguageFromAttributes(attributes) {
  const match = /\blang\s*=\s*(?:"([^"]+)"|'([^']+)'|([^\s>]+))/i.exec(attributes)
  const lang = (match?.[1] ?? match?.[2] ?? match?.[3] ?? '').toLowerCase()
  if (lang === 'tsx') return 'tsx'
  if (lang === 'jsx') return 'jsx'
  if (lang === 'js' || lang === 'javascript') return 'javascript'
  return 'typescript'
}

function scriptKind(language, ts) {
  if (language === 'tsx') return ts.ScriptKind.TSX
  if (language === 'jsx') return ts.ScriptKind.JSX
  if (language === 'javascript') return ts.ScriptKind.JS
  return ts.ScriptKind.TS
}

function transformScript(text, baseOffset, filename, language, state) {
  const { ts } = state
  if (/\bglobalThis\b/.test(text)) {
    recordGap(state, 'globalThis-shadowed', baseOffset, 'Source mentions globalThis, so zero-argument probes cannot assume the global binding is unshadowed', text)
    return { source: text, changed: false }
  }
  if (text.includes(TRACE_CHANNEL)) {
    recordGap(state, 'already-instrumented', baseOffset, 'Source already contains the trace channel')
    return { source: text, changed: false }
  }

  const sourceFile = ts.createSourceFile(filename, text, ts.ScriptTarget.Latest, true, scriptKind(language, ts))
  const parseDiagnostics = Array.isArray(sourceFile.parseDiagnostics) ? sourceFile.parseDiagnostics : []
  const errors = parseDiagnostics.filter(diagnostic => diagnostic.category === ts.DiagnosticCategory.Error)
  for (const diagnostic of errors) {
    const offset = baseOffset + (diagnostic.start ?? 0)
    const location = positionAt(state.lineStarts, offset)
    const message = ts.flattenDiagnosticMessageText(diagnostic.messageText, '\n')
    state.diagnostics.push({ code: diagnostic.code, file: filename, ...location, offset, message })
    state.gaps.push({ code: 'parse-error', file: filename, ...location, offset, message })
  }
  if (errors.length) return { source: text, changed: false }

  const parents = collectParents(sourceFile, ts)
  const callNodes = []
  const isolatedCalls = new WeakSet()
  const factory = ts.factory
  const questionDot = factory.createToken(ts.SyntaxKind.QuestionDotToken)

  const locationOf = node => locationForNode(node, sourceFile, state.lineStarts, baseOffset)

  function recordSite(kind, operation, node) {
    const location = locationOf(node)
    const ordinal = state.ordinal++
    const enterKey = traceKey(filename, ordinal, 'enter')
    const exitKey = traceKey(filename, ordinal, 'exit')
    const site = {
      id: `${filename}:${location.line}:${location.column}:${kind}:${ordinal}`,
      ordinal,
      file: filename,
      ...location,
      kind,
      operation,
      enterKey,
      exitKey,
    }
    state.sites.push(site)
    return site
  }

  function probeStatement(key) {
    const registry = factory.createElementAccessExpression(factory.createIdentifier('globalThis'), factory.createStringLiteral(TRACE_CHANNEL))
    const handler = factory.createElementAccessChain(registry, questionDot, factory.createStringLiteral(key))
    return factory.createExpressionStatement(factory.createCallChain(handler, questionDot, undefined, []))
  }

  function wrapStatement(statement, site) {
    return [
      probeStatement(site.enterKey),
      factory.createTryStatement(
        factory.createBlock([statement], true),
        undefined,
        factory.createBlock([probeStatement(site.exitKey)], true),
      ),
    ]
  }

  function visit(node) {
    if (ts.isCallExpression(node) || ts.isNewExpression(node) || ts.isTaggedTemplateExpression(node)) callNodes.push(node)

    if (ts.isArrowFunction(node) && !ts.isBlock(node.body)) {
      const parameters = node.parameters.map(parameter => visit(parameter))
      const expression = visit(node.body)
      const site = recordSite('function', describeFunction(node, ts), node)
      const body = factory.createBlock([
        probeStatement(site.enterKey),
        factory.createTryStatement(
          factory.createBlock([factory.createReturnStatement(expression)], true),
          undefined,
          factory.createBlock([probeStatement(site.exitKey)], true),
        ),
      ], true)
      return factory.updateArrowFunction(node, node.modifiers, node.typeParameters, parameters, node.type, node.equalsGreaterThanToken, body)
    }

    if (ts.isBlock(node)) {
      const parent = parents.get(node)
      const isFunctionBody = parent && ts.isFunctionLike(parent) && parent.body === node
      const directiveCount = isFunctionBody || ts.isSourceFile(parent) ? countDirectives(node.statements, ts) : 0
      const directives = node.statements.slice(0, directiveCount)
      const statements = instrumentStatements(node.statements.slice(directiveCount), parent, isFunctionBody)
      if (!isFunctionBody) return factory.updateBlock(node, [...directives, ...statements])

      const site = recordSite('function', describeFunction(parent, ts), parent)
      return factory.updateBlock(node, [
        ...directives,
        probeStatement(site.enterKey),
        factory.createTryStatement(
          factory.createBlock(statements, true),
          undefined,
          factory.createBlock([probeStatement(site.exitKey)], true),
        ),
      ])
    }

    if (ts.isSourceFile(node)) {
      const directiveCount = countDirectives(node.statements, ts)
      const directives = node.statements.slice(0, directiveCount)
      const statements = instrumentStatements(node.statements.slice(directiveCount), node, false)
      return factory.updateSourceFile(
        node,
        [...directives, ...statements],
        node.isDeclarationFile,
        node.referencedFiles,
        node.typeReferenceDirectives,
        node.hasNoDefaultLib,
        node.libReferenceDirectives,
      )
    }

    if (ts.isCaseClause(node)) {
      const expression = visit(node.expression)
      const statements = instrumentStatements(node.statements, node, false)
      return factory.updateCaseClause(node, expression, statements)
    }
    if (ts.isDefaultClause(node)) {
      return factory.updateDefaultClause(node, instrumentStatements(node.statements, node, false))
    }
    if (ts.isModuleBlock(node)) {
      recordGapAtNode(state, ts, 'namespace-body', node, sourceFile, baseOffset, 'Namespace statement list is left as one untimed block')
    }
    return ts.visitEachChild(node, visit, context)
  }

  function instrumentStatements(statements, parent, isFunctionBody) {
    const result = []
    for (const statement of statements) {
      const unsafe = unsafeStatementReason(statement, parent, ts)
      if (unsafe) {
        recordGapAtNode(state, ts, unsafe.code, statement, sourceFile, baseOffset, unsafe.message)
        result.push(visit(statement))
        continue
      }

      const expression = ts.isExpressionStatement(statement) ? unwrapExpression(statement.expression, ts) : undefined
      let kind = 'statement'
      let operation = statementOperation(statement, ts)
      if (expression && ts.isAwaitExpression(expression)) {
        kind = 'await'
        operation = 'await'
      } else if (expression && isCallLike(expression, ts)) {
        kind = 'call'
        operation = describeCall(expression, ts)
        isolatedCalls.add(expression)
      }
      const site = recordSite(kind, operation, statement)
      result.push(...wrapStatement(visit(statement), site))
    }
    return result
  }

  let context
  const transformer = transformContext => {
    context = transformContext
    return node => visit(node)
  }
  const transformed = ts.transform(sourceFile, [transformer])
  try {
    for (const node of callNodes) {
      if (!isolatedCalls.has(node)) {
        recordGapAtNode(
          state,
          ts,
          'call-not-isolated',
          node,
          sourceFile,
          baseOffset,
          'Call is covered only by its enclosing function/statement interval; isolating it could change receiver binding or evaluation order',
        )
      }
    }
    const printer = ts.createPrinter({ newLine: ts.NewLineKind.LineFeed, removeComments: false })
    const output = printer.printFile(transformed.transformed[0])
    return { source: output, changed: output !== text }
  } finally {
    transformed.dispose()
  }
}

function unsafeStatementReason(statement, parent, ts) {
  if (ts.isEmptyStatement(statement)) return { code: 'empty-statement', message: 'Empty statements have no executable work' }
  if (ts.isLabeledStatement(statement)) return { code: 'labeled-statement', message: 'Wrapping a labeled statement can invalidate break/continue targets' }
  if (ts.isImportDeclaration(statement) || ts.isImportEqualsDeclaration(statement)
    || ts.isExportDeclaration(statement) || ts.isExportAssignment(statement)) {
    return { code: 'module-syntax', message: 'Module syntax cannot be wrapped in a try/finally statement list'}
  }
  if (ts.isVariableStatement(statement)) {
    const flags = statement.declarationList.flags
    const lexical = (ts.NodeFlags.Let ?? 0) | (ts.NodeFlags.Const ?? 0) | (ts.NodeFlags.Using ?? 0) | (ts.NodeFlags.AwaitUsing ?? 0)
    if (flags & lexical) return { code: 'statement-scope', message: 'Wrapping a lexical declaration would change its scope' }
    return undefined
  }
  if (ts.isFunctionDeclaration(statement) || ts.isClassDeclaration(statement)) {
    return { code: 'declaration-hoisting', message: 'Declaration statement is not wrapped; its executable body is instrumented separately' }
  }
  if (ts.isInterfaceDeclaration(statement) || ts.isTypeAliasDeclaration(statement) || ts.isEnumDeclaration(statement)
    || ts.isModuleDeclaration(statement)) {
    return { code: 'non-runtime-declaration', message: 'Declaration has no directly instrumentable runtime body' }
  }
  return undefined
}

function countDirectives(statements, ts) {
  let count = 0
  while (count < statements.length) {
    const statement = statements[count]
    if (!ts.isExpressionStatement(statement) || !ts.isStringLiteral(statement.expression)) break
    count++
  }
  return count
}

function unwrapExpression(expression, ts) {
  let current = expression
  while (true) {
    if (ts.isParenthesizedExpression(current) || ts.isAsExpression(current) || ts.isSatisfiesExpression(current)
      || ts.isNonNullExpression(current) || ts.isTypeAssertionExpression(current)) {
      current = current.expression
      continue
    }
    return current
  }
}

function isCallLike(node, ts) {
  return ts.isCallExpression(node) || ts.isNewExpression(node) || ts.isTaggedTemplateExpression(node)
}

function describeCall(node, ts) {
  const prefix = ts.isNewExpression(node) ? 'new' : ts.isTaggedTemplateExpression(node) ? 'tag' : 'call'
  const target = ts.isTaggedTemplateExpression(node) ? node.tag : node.expression
  if (ts.isIdentifier(target)) return `${prefix} ${target.text}`
  if (ts.isPropertyAccessExpression(target)) return `${prefix} .${target.name.text}`
  if (target.kind === ts.SyntaxKind.SuperKeyword) return `${prefix} super`
  if (target.kind === ts.SyntaxKind.ImportKeyword) return `${prefix} import`
  return prefix
}

function describeFunction(node, ts) {
  const isAsync = node.modifiers?.some(modifier => modifier.kind === ts.SyntaxKind.AsyncKeyword) ?? false
  let prefix = 'function'
  if (ts.isArrowFunction(node)) prefix = 'arrow'
  else if (ts.isConstructorDeclaration(node)) prefix = 'constructor'
  else if (ts.isGetAccessorDeclaration(node)) prefix = 'getter'
  else if (ts.isSetAccessorDeclaration(node)) prefix = 'setter'
  else if (ts.isMethodDeclaration(node)) prefix = 'method'
  if (isAsync) prefix = `async ${prefix}`
  const name = node.name
  if (name && ts.isIdentifier(name)) return `${prefix} ${name.text}`
  if (name && ts.isPrivateIdentifier(name)) return `${prefix} <private>`
  if (name) return `${prefix} <computed>`
  return prefix
}

function statementOperation(statement, ts) {
  if (ts.isExpressionStatement(statement)) return 'expression'
  if (ts.isVariableStatement(statement)) return 'variable'
  return ts.SyntaxKind[statement.kind]
    .replace(/Statement$/, '')
    .replace(/([a-z])([A-Z])/g, '$1-$2')
    .toLowerCase()
}

function traceKey(filename, ordinal, edge) {
  return createHash('sha256').update(`${filename}\0${ordinal}\0${edge}`).digest('hex').slice(0, 24)
}

function collectParents(sourceFile, ts) {
  const parents = new WeakMap()
  const walk = node => {
    ts.forEachChild(node, child => {
      parents.set(child, node)
      walk(child)
    })
  }
  walk(sourceFile)
  return parents
}

function locationForNode(node, sourceFile, lineStarts, baseOffset) {
  const offset = baseOffset + node.getStart(sourceFile)
  return { ...positionAt(lineStarts, offset), offset }
}

function recordGapAtNode(state, ts, code, node, sourceFile, baseOffset, message) {
  const offset = baseOffset + node.getStart(sourceFile)
  recordGap(state, code, offset, message)
}

function recordGap(state, code, offset, message, relativeTo) {
  const absolute = relativeTo ? offset : offset
  const location = positionAt(state.lineStarts, absolute)
  state.gaps.push({ code, file: state.filename, ...location, offset: absolute, message })
}

function buildLineStarts(text) {
  const starts = [0]
  for (let index = 0; index < text.length; index++) {
    const code = text.charCodeAt(index)
    if (code === 13) {
      if (text.charCodeAt(index + 1) === 10) index++
      starts.push(index + 1)
    } else if (code === 10) {
      starts.push(index + 1)
    }
  }
  return starts
}

function positionAt(starts, offset) {
  let low = 0
  let high = starts.length - 1
  while (low <= high) {
    const middle = (low + high) >> 1
    if (starts[middle] <= offset) low = middle + 1
    else high = middle - 1
  }
  const lineIndex = Math.max(0, high)
  return { line: lineIndex + 1, column: offset - starts[lineIndex] + 1 }
}
