import { existsSync, readFileSync, realpathSync } from 'node:fs'
import { dirname, resolve, sep } from 'node:path'
import ts from 'typescript-eslint'

// Facts from the current file only. Do not import application modules or evaluate computed keys.
function staticValue(node, state, cache) {
  if (!node) return
  if (node.type === 'Identifier') {
    const definition = state.resolveBinding(node)?.defs[0]
    if (definition?.parent?.kind === 'const' && definition.node.id.type === 'Identifier') {
      if (cache.has(definition)) return cache.get(definition)
      cache.set(definition, undefined)
      const value = staticValue(definition.node.init, state, cache)
      cache.set(definition, value)
      return value
    }
  }
  if (node.type === 'Literal' && ['string', 'number'].includes(typeof node.value))
    return node.value
  if (node.type === 'TemplateLiteral' && !node.expressions.length)
    return node.quasis[0].value.cooked
  if (node.type === 'BinaryExpression' && node.operator === '+') {
    const left = staticValue(node.left, state, cache)
    const right = staticValue(node.right, state, cache)
    if (left !== undefined && right !== undefined) return left + right
  }
}

function staticKey(node, state) {
  const value = staticValue(node, state, new Map())
  if (value !== undefined) return String(value)
}

function inspectRegistry(node, report, state) {
  const owner = node.parent
  if (owner.type !== 'VariableDeclarator' || !/(?:Registry|Components|ById|ByName)$/.test(owner.id?.name)) return
  const keys = new Set()
  for (const property of node.properties) {
    if (property.type !== 'Property' || property.kind !== 'init') continue
    const name = property.computed ? staticKey(property.key, state) : property.key.name ?? staticKey(property.key, state)
    if (name === undefined) continue
    if (keys.has(name))
      report(property.key, 'duplicate-registration', name, 'Duplicate key in ' + owner.id.name)
    keys.add(name)
  }
}

function inspectDocumentation(node, source, report) {
  let owner = node
  if (owner.parent.type === 'VariableDeclarator') owner = owner.parent.parent
  if (owner.parent.type === 'MethodDefinition' || owner.parent.type === 'Property') owner = owner.parent
  if (owner.parent.type === 'ExportNamedDeclaration' || owner.parent.type === 'ExportDefaultDeclaration') owner = owner.parent
  const comment = source.getCommentsBefore(owner).at(-1)
  if (!comment || comment.type !== 'Block' || !comment.value.startsWith('*')) return
  const name = node.id?.name ?? node.parent.id?.name ?? node.parent.key?.name
  if (!name) return
  const body = comment.value.replace(/^\s*\*\s?/gm, '').trim()
  const prose = body.replace(/`[^`]*`/g, '').replace(/@\w+\s+\{[^}]*\}/g, '')
  if (/^(do the work|perform the operation|handle the specified operation|process the given data)\.?(?:\s*@|$)/i.test(body)
      || /\p{Script=Han}/u.test(prose))
    report(comment, 'jsdoc-content', name, 'Explain the observable effect in English.')
  const args = node.params.map(param => {
    if (param.type === 'AssignmentPattern') return param.left.name
    if (param.type === 'RestElement') return param.argument.name
    return param.name
  })
  const seen = new Set()
  for (const match of body.matchAll(/@param\s+(?:\{[^}]*\}\s*)?\[?([\w$]+)(?![\w$.])/g)) {
    const key = match[1]
    if (seen.has(key) || (args.every(Boolean) && !args.includes(key)))
      report(comment, 'jsdoc-param', key, 'Document each declared parameter at most once.')
    seen.add(key)
  }
  if (node.returnType?.typeAnnotation?.type === 'TSVoidKeyword' && /@returns?\s+(?!\{void\})\S/.test(body))
    report(comment, 'jsdoc-return', name, 'A void function cannot document a returned value.')
}

function inspectPublicCall(node, report, state) {
  const callee = node.callee
  const method = callee.property?.name
  const receiver = callee.object?.name
  if (!['addCustomEventListener', 'removeCustomEventListener', 'getItem', 'setItem', 'removeItem', 'callTool'].includes(method)) return
  const key = staticKey(node.arguments[0], state)
  if (key == null) return
  if (['addCustomEventListener', 'removeCustomEventListener'].includes(method) && key.startsWith('astrophoto.')
    && !/^astrophoto(?:\.[a-z][a-z0-9_]*)+$/.test(key))
    report(node.arguments[0], 'protocol-name', key, 'Use a dotted AstroPhoto event name.')
  if (['getItem', 'setItem', 'removeItem'].includes(method) && ['localStorage', 'sessionStorage'].includes(receiver)
    && /^astrophoto\./i.test(key) && !/^AstroPhoto(?:\.[A-Za-z][A-Za-z0-9]*)+$/.test(key))
    report(node.arguments[0], 'protocol-name', key, 'Preserve the AstroPhoto settings namespace and property segments.')
  if (method === 'callTool' && !/^[a-z][a-z0-9]*(?:_[a-z0-9]+)*$/.test(key))
    report(node.arguments[0], 'protocol-name', key, 'Use the declared MCP tool spelling.')
}

function inspectErrorCode(node, report, state) {
  if (node.arguments[0]?.type !== 'ObjectExpression') return
  const definition = state.resolveBinding(node.callee)?.defs[0]
  if (definition?.node.imported?.name !== 'ApiError') return
  const source = definition.parent.source.value.replace(/\.ts$/, '')
  if (source !== '@/api/errors' && !(source.startsWith('.')
    && resolve(dirname(state.relativePath), source) === resolve('src/api/errors'))) return
  let kind, codeNode
  for (const prop of node.arguments[0].properties) {
    const key = prop.computed ? staticKey(prop.key, state) : prop.key?.name ?? staticKey(prop.key, state)
    if (key === undefined) {
      kind = undefined
      codeNode = undefined
    } else if (key === 'kind') kind = staticKey(prop.value, state)
    else if (key === 'code') codeNode = prop.value
  }
  if (kind !== 'http' || !codeNode) return
  const code = staticKey(codeNode, state)
  if (code !== undefined && !/^[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)*$/.test(code))
    report(codeNode, 'protocol-name', code, 'Use the public error code spelling.')
}

export function contractVisitors(sourceCode, report, state) {
  const inspect = node => inspectDocumentation(node, sourceCode, report)
  return {
    ObjectExpression: node => inspectRegistry(node, report, state),
    NewExpression: node => inspectErrorCode(node, report, state),
    'CallExpression:exit': node => inspectPublicCall(node, report, state),
    ':matches(FunctionDeclaration, FunctionExpression, ArrowFunctionExpression)': inspect,
  }
}

// Follow local type-only edges on demand. The cache lives for one linted file.
export function importedTypes(root, filename, program) {
  const directory = resolve(root, 'src')
  const modules = new Map()
  const imports = new Map()
  for (const statement of program.body) {
    if (statement.type !== 'ImportDeclaration') continue
    for (const specifier of statement.specifiers)
      if (specifier.type === 'ImportSpecifier' && (specifier.importKind === 'type' || statement.importKind === 'type'))
        imports.set(specifier.local.name, [statement.source.value, specifier.imported.name])
  }
  function resolveExport(owner, path, name, visited) {
    if (!path.startsWith('.') && !path.startsWith('@/')) return
    const stem = path.startsWith('@/') ? resolve(directory, path.slice(2)) : resolve(dirname(owner), path)
    if (!stem.startsWith(directory + sep)) return
    const file = [stem + '.ts', resolve(stem, 'index.ts')].find(existsSync)
    if (!file || visited.has(file) || !realpathSync(file).startsWith(realpathSync(directory) + sep)) return
    visited.add(file)
    if (!modules.has(file)) {
      const { ast: tree } = ts.parser.parseForESLint(readFileSync(file, 'utf8'), { filePath: file, sourceType: 'module' })
      modules.set(file, tree.body.filter(statement => statement.type === 'ExportNamedDeclaration'))
    }
    for (const statement of modules.get(file)) {
      if (statement.declaration?.id?.name === name) return statement.declaration
      if (!statement.source) continue
      const specifier = statement.specifiers.find(binding => binding.exported.name === name)
      if (specifier) return resolveExport(file, statement.source.value, specifier.local.name, visited)
    }
  }
  return name => {
    const entry = imports.get(name)
    if (entry) return resolveExport(filename, ...entry, new Set())
  }
}
