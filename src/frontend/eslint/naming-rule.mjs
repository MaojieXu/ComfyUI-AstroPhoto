import { contractVisitors, importedTypes } from './naming-contracts.mjs'
import { statSync } from 'node:fs'
import { dirname, relative, resolve, sep } from 'node:path'
import { fileURLToPath } from 'node:url'
import {
  checkEventName,
  checkFileName,
  checkIdentifierName,
  checkMountKeyName,
  checkPropName,
  checkTestTitle,
  createNamingFingerprint,
  formatNamingMessage,
  isDomEvent,
  isHostProtocolName,
  isProtocolKey,
  splitIdentifier,
  toCamelCaseEvent,
  validateNamingBaseline,
} from './naming-semantics.mjs'

const FRONTEND_ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..')
export const NAMING_TARGET_FILES = [
  'frontend-entry.ts',
  'src/**/*.{ts,tsx,vue,mts,cts}',
  'tests/**/*.{ts,tsx,vue,mts,cts}',
  '*.mts',
]
const baselineCache = new WeakMap()

const GENERIC_PATH_SEGMENTS = new Set([
  'src', 'frontend', 'features', 'shared', 'components', 'component', 'composables',
  'composable', 'services', 'service', 'model', 'models', 'host', 'runtime', 'api', 'app',
  'contracts', 'contract', 'i18n', 'styles', 'style', 'tests', 'test', 'integration',
  'e2e', 'support', 'performance', 'eslint', 'node_modules',
])

const PROTOCOL_TYPE_NAME_SUFFIXES = ['Response', 'Request', 'Payload', 'Receipt', 'Query', 'Input', 'Output']

const PIXEL_ARRAY = /^(?:Float(?:32|64)|U?Int(?:8|16|32)|Uint(?:8|16|32))Array$/
const COMPARISON_OPERATORS = new Set([
  '==', '!=', '===', '!==', '<', '<=', '>', '>=', 'in', 'instanceof',
])

const ARITHMETIC_OPERATORS = new Set([
  '+', '-', '*', '/', '%', '**', '&', '|', '^', '<<', '>>', '>>>',
])

const BOOLEAN_CALL_METHODS = new Set([
  'some', 'every', 'includes', 'has', 'test', 'startsWith', 'endsWith', 'contains',
  'matches', 'isFinite', 'isInteger', 'isNaN', 'isSafeInteger',
])

const COLLECTION_CALL_METHODS = new Set([
  'map', 'filter', 'splice', 'flat', 'flatMap', 'split', 'entries',
  'keys', 'values', 'from', 'fromEntries', 'matchAll',
])

const NUMERIC_CALL_METHODS = new Set([
  'indexOf', 'lastIndexOf', 'findIndex', 'getTime', 'getFullYear', 'getMonth',
  'getDate', 'getHours', 'getMinutes', 'getSeconds',
])

const NUMERIC_CALLS = new Set([
  'Number', 'parseInt', 'parseFloat', 'Date.now', 'Math.abs', 'Math.ceil', 'Math.floor',
  'Math.round', 'Math.min', 'Math.max', 'Math.pow', 'Math.sqrt', 'Math.trunc',
])

const FUNCTION_FACTORY_METHODS = new Set(['fn', 'spyOn'])

export function getBaselineCounts(rawBaseline, relativePath) {
  if (!rawBaseline || typeof rawBaseline !== 'object')
    return new Map()
  let normalizedBaseline = baselineCache.get(rawBaseline)
  if (!normalizedBaseline) {
    validateNamingBaseline(rawBaseline)
    normalizedBaseline = new Map()
    for (const [filePath, fingerprints] of Object.entries(rawBaseline)) {
      const counts = new Map()
      for (const fingerprint of fingerprints)
        counts.set(fingerprint, (counts.get(fingerprint) ?? 0) + 1)
      normalizedBaseline.set(filePath, counts)
    }
    baselineCache.set(rawBaseline, normalizedBaseline)
  }
  return new Map(normalizedBaseline.get(relativePath) ?? [])
}

function normalizeRelativePath(rootDir, filename) {
  return relative(rootDir, filename).split(sep).join('/')
}

export function permitsNamingHistory(relativePath, options) {
  return Boolean(options.baseline)
    && !relativePath.split('/').includes('core')
    && !(options.zeroBaselinePaths ?? []).some(prefix =>
      relativePath === prefix || relativePath.startsWith(prefix.endsWith('/') ? prefix : prefix + '/'))
}

function walkAst(node, callback) {
  if (!node || typeof node !== 'object')
    return
  if (Array.isArray(node)) {
    for (const child of node)
      walkAst(child, callback)
    return
  }
  if (typeof node.type === 'string')
    callback(node)
  for (const [key, value] of Object.entries(node)) {
    if (key === 'parent' || key === 'loc' || key === 'range' || key === 'tokens' || key === 'comments')
      continue
    if (value && typeof value === 'object')
      walkAst(value, callback)
  }
}

function unwrapExpression(node) {
  let current = node
  while (current && [
    'ChainExpression', 'TSAsExpression', 'TSTypeAssertion', 'TSNonNullExpression',
    'TSSatisfiesExpression', 'ParenthesizedExpression',
  ].includes(current.type))
    current = current.expression
  return current
}

function getTypeAnnotationNode(node) {
  if (!node)
    return null
  const annotation = node.typeAnnotation
  if (!annotation)
    return null
  return annotation.type === 'TSTypeAnnotation' ? annotation.typeAnnotation : annotation
}

function getTypeArgumentNodes(node) {
  const typeArguments = node?.typeArguments ?? node?.typeParameters
  return typeArguments?.params ?? []
}

function getPropertyKeyName(keyNode) {
  if (!keyNode)
    return null
  if (keyNode.type === 'Identifier' || keyNode.type === 'PrivateIdentifier')
    return keyNode.name
  if (keyNode.type === 'Literal' && typeof keyNode.value === 'string')
    return keyNode.value
  return null
}

function getStaticString(node) {
  const expression = unwrapExpression(node)
  if (!expression)
    return null
  if (expression.type === 'Literal' && typeof expression.value === 'string')
    return expression.value
  if (expression.type === 'TemplateLiteral' && expression.expressions.length === 0)
    return expression.quasis[0]?.value?.cooked ?? expression.quasis[0]?.value?.raw ?? null
  return null
}

function getCalleeName(node) {
  const callee = unwrapExpression(node)
  if (!callee)
    return null
  if (callee.type === 'Identifier')
    return callee.name
  if (callee.type === 'MemberExpression') {
    const propertyName = getPropertyKeyName(callee.property)
    const objectName = getCalleeName(callee.object)
    return objectName && propertyName ? `${objectName}.${propertyName}` : propertyName
  }
  if (callee.type === 'CallExpression')
    return getCalleeName(callee.callee)
  return null
}

function getCallableRootName(candidate, state) {
  const node = unwrapExpression(candidate)
  if (!node)
    return null
  if (node.type === 'Identifier') {
    const definition = state.resolveBinding(node)?.defs[0]
    if (!definition) return node.name
    if (definition.parent?.source?.value === 'vitest')
      return definition.node.imported?.name
    return null
  }
  if (node.type === 'MemberExpression') {
    const propertyName = getPropertyKeyName(node.property)
    if (['each', 'only', 'skip', 'todo', 'concurrent', 'sequential', 'fails'].includes(propertyName))
      return getCallableRootName(node.object, state)
    const definition = state.resolveBinding(node.object)?.defs[0]
    if (definition?.parent?.source?.value === 'vitest' && definition.node.type === 'ImportNamespaceSpecifier')
      return propertyName
  }
  if (node.type === 'CallExpression')
    return getCallableRootName(node.callee, state)
  return null
}

function mergeFacets(...groups) {
  const result = Object.assign({}, ...groups)
  if (result.numeric || result.collection || result.tuple)
    result.nonBoolean = true
  if (result.boolean && result.nonBoolean)
    return {}
  return result
}

function commonFacets(...groups) {
  const first = groups[0] ?? {}
  return Object.fromEntries(Object.entries(first).filter(([key, value]) => groups.every(group => {
    const other = group[key]
    return other === value || (Array.isArray(value) && Array.isArray(other)
      && value.length === other.length && value.every((role, index) => role === other[index]))
  })))
}

function inferTypeFacets(typeNode, typeDefinitions, visitedTypes = new Set()) {
  if (!typeNode || typeof typeNode !== 'object')
    return {}
  if (typeNode.type === 'TSTypeAnnotation' || typeNode.type === 'TSParenthesizedType')
    return inferTypeFacets(typeNode.typeAnnotation, typeDefinitions, visitedTypes)
  if (typeNode.type === 'TSTupleType')
    return { tuple: true, nonBoolean: true }
  if (typeNode.type === 'TSTypeOperator' && typeNode.operator === 'readonly')
    return inferTypeFacets(typeNode.typeAnnotation, typeDefinitions, visitedTypes)
  if (typeNode.type === 'TSStringKeyword')
    return { nonBoolean: true }
  if (typeNode.type === 'TSBooleanKeyword')
    return { boolean: true }
  if (typeNode.type === 'TSNumberKeyword')
    return { numeric: true }
  if (typeNode.type === 'TSFunctionType')
    return { function: true, callback: true }
  if (typeNode.type === 'TSArrayType')
    return { collection: true }
  if (typeNode.type === 'TSLiteralType') {
    if (typeof typeNode.literal?.value === 'string')
      return { nonBoolean: true }
    if (typeof typeNode.literal?.value === 'boolean')
      return { boolean: true }
    if (typeof typeNode.literal?.value === 'number')
      return { numeric: true }
    return {}
  }
  if (typeNode.type === 'TSUnionType') {
    const members = typeNode.types.filter(member => !['TSUndefinedKeyword', 'TSNullKeyword'].includes(member.type))
    if (!members.length)
      return {}
    const memberFacets = members.map(member => inferTypeFacets(member, typeDefinitions, visitedTypes))
    return commonFacets(...memberFacets.map(group => mergeFacets(group)))
  }
  if (typeNode.type === 'TSIntersectionType') {
    const memberFacets = typeNode.types.map(member => inferTypeFacets(member, typeDefinitions, visitedTypes))
    return mergeFacets(...memberFacets)
  }
  if (typeNode.type === 'TSTypeReference') {
    const typeName = typeNode.typeName?.type === 'Identifier' ? typeNode.typeName.name : null
    const typeArguments = typeNode.typeArguments?.params ?? []
    if (typeName === 'AbortController') return { resource: ['controller'] }
    if (typeName === 'AbortSignal') return { resource: ['signal'] }
    if (typeName === 'ArrayBuffer') return { buffer: true }
    if (PIXEL_ARRAY.test(typeName))
      return { dtype: typeName.slice(0, -5).toLowerCase(), nonBoolean: true }
    if (['Array', 'ReadonlyArray', 'Set', 'ReadonlySet', 'Map', 'ReadonlyMap', 'WeakMap', 'WeakSet', 'Record'].includes(typeName))
      return { collection: true }
    if (['Partial', 'Required', 'Readonly', 'NonNullable', 'Ref', 'ShallowRef', 'ComputedRef', 'WritableComputedRef'].includes(typeName))
      return mergeFacets(...typeArguments.map(argument => inferTypeFacets(argument, typeDefinitions, visitedTypes)))
    if (typeName && !visitedTypes.has(typeName)) {
      if (!typeDefinitions.has(typeName)) {
        const imported = typeDefinitions.resolveImport?.(typeName)
        if (imported?.type === 'TSTypeAliasDeclaration')
          return inferTypeFacets(imported.typeAnnotation, new Map())
        return {}
      }
      const nextVisited = new Set(visitedTypes).add(typeName)
      const definition = typeDefinitions.get(typeName)
      if (definition.type === 'TSTypeAliasDeclaration')
        return inferTypeFacets(definition.typeAnnotation, typeDefinitions, nextVisited)
      if (definition.type === 'TSInterfaceDeclaration')
        return {}
    }
  }
  return {}
}

function inferCallFacets(node, state) {
  const callee = unwrapExpression(node.callee)
  const calleeName = state.resolveCall(callee)
  if (['Date.now', 'Date.parse', 'performance.now'].includes(calleeName))
    return { numeric: true, unit: 'ms' }
  if (['setTimeout', 'setInterval', 'window.setTimeout', 'window.setInterval'].includes(calleeName))
    return { resource: ['timer', 'interval', 'handle', 'id', 'timeout'] }
  const typeArguments = getTypeArgumentNodes(node)
  if (callee?.type === 'Identifier') {
    if (['ref', 'shallowRef', 'computed', 'reactive'].includes(calleeName)) {
      const fromType = typeArguments.length ? inferTypeFacets(typeArguments[0], state.typeDefinitions) : {}
      if (calleeName === 'computed' && node.arguments.length) {
        const callback = unwrapExpression(node.arguments[0])
        if (callback?.type === 'ArrowFunctionExpression' || callback?.type === 'FunctionExpression')
          return typeArguments.length ? fromType : inferExpressionFacets(callback.body, state, true)
      }
      if (node.arguments.length && calleeName !== 'computed')
        return typeArguments.length ? fromType : inferExpressionFacets(node.arguments[0], state, false)
      return fromType
    }
    if (calleeName === 'defineModel')
      return typeArguments.length ? inferTypeFacets(typeArguments[0], state.typeDefinitions) : {}
    if (calleeName === 'Boolean')
      return { boolean: true }
    if (['Number', 'parseInt', 'parseFloat'].includes(calleeName))
      return { numeric: true }
    if (['Array', 'Set', 'Map', 'WeakSet', 'WeakMap'].includes(calleeName))
      return { collection: true }
    if (NUMERIC_CALLS.has(calleeName))
      return { numeric: true }
  }
  if (callee?.type === 'MemberExpression') {
    const propertyName = getPropertyKeyName(callee.property)
    const objectName = getCalleeName(callee.object)
    if (BOOLEAN_CALL_METHODS.has(propertyName))
      return { boolean: true }
    if (propertyName === 'slice' || propertyName === 'concat') {
      const receiver = inferExpressionFacets(callee.object, state, false)
      if (receiver.collection || receiver.tuple) return { collection: true }
      if (propertyName === 'slice' && receiver.dtype) return { dtype: receiver.dtype, nonBoolean: true }
      return {}
    }
    if (COLLECTION_CALL_METHODS.has(propertyName))
      return { collection: true }
    if (NUMERIC_CALL_METHODS.has(propertyName))
      return { numeric: true }
    if (objectName === 'Object' && ['entries', 'values', 'keys', 'fromEntries'].includes(propertyName))
      return { collection: true }
    if (objectName === 'Array' && propertyName === 'from')
      return { collection: true }
    if (FUNCTION_FACTORY_METHODS.has(propertyName))
      return { function: true, callback: true }
  }
  return {}
}

function inferExpressionFacets(rawNode, state, allowReturn) {
  const node = unwrapExpression(rawNode)
  if (!node)
    return {}
  if (node.type === 'Identifier')
    return state.bindingFacts.get(state.resolveBinding(node)) ?? {}
  if (node.type === 'ArrowFunctionExpression' || node.type === 'FunctionExpression')
    return { function: true, callback: true, predicate: inferFunctionPredicate(node, state) }
  if (node.type === 'Literal') {
    if (typeof node.value === 'string')
      return { nonBoolean: true }
    if (typeof node.value === 'boolean')
      return { boolean: true }
    if (typeof node.value === 'number')
      return { numeric: true }
    return {}
  }
  if (node.type === 'ArrayExpression')
    return { collection: true }
  if (node.type === 'NewExpression') {
    const calleeName = state.resolveCall(node.callee)
    if (calleeName === 'ArrayBuffer') return { buffer: true }
    if (calleeName === 'AbortController')
      return { resource: ['controller'] }
    if (PIXEL_ARRAY.test(calleeName))
      return { dtype: calleeName.slice(0, -5).toLowerCase(), nonBoolean: true }
    if (['Array', 'Set', 'Map', 'WeakSet', 'WeakMap'].includes(calleeName))
      return { collection: true }
    return {}
  }
  if (node.type === 'UnaryExpression') {
    if (node.operator === '!')
      return { boolean: true }
    if (['+', '-', '~'].includes(node.operator))
      return { numeric: true }
    return {}
  }
  if (node.type === 'BinaryExpression') {
    if (COMPARISON_OPERATORS.has(node.operator))
      return { boolean: true }
    if (ARITHMETIC_OPERATORS.has(node.operator)) {
      const left = inferExpressionFacets(node.left, state, false)
      const right = inferExpressionFacets(node.right, state, false)
      if (node.operator === '/' && left.unit === 'ms' && node.right.value === 1000)
        return { numeric: true, unit: 'seconds' }
      if (node.operator === '*' && left.unit === 'seconds' && node.right.value === 1000)
        return { numeric: true, unit: 'ms' }
      if (node.operator === '-' && left.unit && left.unit === right.unit)
        return left
      return node.operator !== '+' || (left.numeric && right.numeric) ? { numeric: true } : {}
    }
    return {}
  }
  if (node.type === 'LogicalExpression')
    return commonFacets(inferExpressionFacets(node.left, state, false), inferExpressionFacets(node.right, state, false))
  if (node.type === 'ConditionalExpression') {
    const consequent = inferExpressionFacets(node.consequent, state, allowReturn)
    const alternate = inferExpressionFacets(node.alternate, state, allowReturn)
    return commonFacets(consequent, alternate)
  }
  if (node.type === 'CallExpression')
    return inferCallFacets(node, state)
  if (node.type === 'MemberExpression') {
    const propertyName = getPropertyKeyName(node.property)
    const owner = unwrapExpression(node.object)
    if (owner?.type === 'CallExpression' && getCalleeName(owner.callee)?.endsWith('.getBoundingClientRect')
      && ['width', 'height', 'x', 'y', 'top', 'left', 'bottom', 'right'].includes(propertyName))
      return { numeric: true, css: true }
    if (['length', 'byteLength', 'signal', 'value'].includes(propertyName)) {
      const origin = inferExpressionFacets(owner, state, false)
      if (propertyName === 'byteLength' && (origin.dtype || origin.buffer))
        return { numeric: true, unit: 'bytes' }
      if (propertyName === 'length' && origin.dtype)
        return { numeric: true, elements: true }
      if (propertyName === 'signal' && origin.resource?.includes('controller'))
        return { resource: ['signal'] }
      if (propertyName === 'value' && origin.reactive)
        return { ...origin, reactive: false }
    }
    if (['length', 'size', 'devicePixelRatio'].includes(propertyName))
      return { numeric: true }
  }
  if (node.type === 'BlockStatement' && allowReturn) {
    const last = node.body.at(-1)
    if (last?.type === 'ReturnStatement' && !node.body.slice(0, -1).some(statement => statement.type !== 'VariableDeclaration'))
      return inferExpressionFacets(last.argument, state, false)
  }
  if (node.type === 'ReturnStatement' && allowReturn)
    return inferExpressionFacets(node.argument, state, allowReturn)
  return {}
}

function inferFunctionPredicate(functionNode, state) {
  const returnAnnotation = getTypeAnnotationNode(functionNode.returnType)
  const annotationFacets = returnAnnotation ? inferTypeFacets(returnAnnotation, state.typeDefinitions) : {}
  if (annotationFacets.boolean)
    return true
  if (functionNode.expression && functionNode.body && inferExpressionFacets(functionNode.body, state, false).boolean)
    return true
  if (!functionNode.body)
    return false
  const returns = []
  const collectReturns = node => {
    if (!node || typeof node !== 'object' || returns.length > 32)
      return
    if (Array.isArray(node)) {
      for (const child of node)
        collectReturns(child)
      return
    }
    if (['FunctionDeclaration', 'FunctionExpression', 'ArrowFunctionExpression'].includes(node.type))
      return
    if (node.type === 'ReturnStatement')
      returns.push(node)
    for (const [key, value] of Object.entries(node)) {
      if (key === 'parent' || key === 'loc' || key === 'range' || key === 'tokens' || key === 'comments')
        continue
      if (value && typeof value === 'object')
        collectReturns(value)
    }
  }
  collectReturns(functionNode.body)
  return returns.length > 0 && returns.every(returnNode => inferExpressionFacets(returnNode.argument, state, false).boolean)
}

function inferBindingFacets(node, initializer, state) {
  const annotation = getTypeAnnotationNode(node)
  const typeFacets = annotation ? inferTypeFacets(annotation, state.typeDefinitions) : {}
  const expressionFacets = initializer ? inferExpressionFacets(initializer, state, false) : {}
  const facets = mergeFacets(expressionFacets, typeFacets)
  if (initializer?.type === 'CallExpression' && ['ref', 'shallowRef', 'computed', 'defineModel'].includes(state.resolveCall(initializer.callee)))
    facets.reactive = true
  return facets
}

function resolveTypeMembers(typeNode, state, visited = new Set()) {
  if (!typeNode || visited.has(typeNode))
    return []
  visited.add(typeNode)
  if (typeNode.type === 'TSTypeLiteral')
    return typeNode.members
  if (typeNode.type === 'TSIntersectionType' || typeNode.type === 'TSUnionType')
    return typeNode.types.flatMap(member => resolveTypeMembers(member, state, visited))
  if (typeNode.type === 'TSTypeReference' && typeNode.typeName?.type === 'Identifier') {
    const typeName = typeNode.typeName.name
    const definition = state.typeDefinitions.get(typeName)
    if (!definition)
      return []
    if (definition.type === 'TSInterfaceDeclaration')
      return definition.body.body
    if (definition.type === 'TSTypeAliasDeclaration')
      return resolveTypeMembers(definition.typeAnnotation, state, visited)
  }
  return []
}

function isTransportMember(path, owner, key, member) {
  if (!key)
    return true
  const wireModule = /(?:^|\/)(?:api|contracts|host|schemas|runtime\/services)\//.test(path)
  const wireType = PROTOCOL_TYPE_NAME_SUFFIXES.some(suffix => owner.endsWith(suffix))
  const snakeKey = /^[a-z][a-z0-9]*(?:_[a-z0-9]+)+$/
  if (member.type !== 'TSPropertySignature')
    return false
  const peers = member.parent?.body ?? member.parent?.members ?? []
  if (snakeKey.test(key)) {
    if (wireType) return true
    if (owner.endsWith('Options') || !(wireModule || /\/model\/types\.ts$/.test(path))) return false
    const nested = member.parent?.parent?.type
    return peers.some(peer => peer !== member && peer.type === 'TSPropertySignature'
      && /^[a-z][a-z0-9_]*$/.test(getPropertyKeyName(peer.key) ?? ''))
      || ['TSTypeAnnotation', 'TSIntersectionType', 'TSArrayType'].includes(nested)
  }
  return wireModule && wireType && /^[a-z][a-z0-9]*$/.test(key)
    && peers.some(peer => peer.type === 'TSPropertySignature' && snakeKey.test(getPropertyKeyName(peer.key) ?? ''))
}

function isExternalComponent(node) {
  const path = node.parent.source?.value ?? ''
  const name = node.exported?.name ?? node.local?.name
  return (/^(?:@comfyorg\/design-system(?:\/|$)|reka-ui$)/.test(path) || path.endsWith('.vue'))
    && /^[A-Z][a-zA-Z0-9]*$/.test(name)
}

function createDomainTokens(relativePath) {
  const pathSegments = relativePath.split('/').slice(0, -1)
  const basename = relativePath.split('/').at(-1) ?? ''
  const stem = basename.replace(/\.[^.]+$/, '')
  const tokens = []
  for (const segment of pathSegments) {
    if (!GENERIC_PATH_SEGMENTS.has(segment.toLowerCase()))
      tokens.push(...splitIdentifier(segment))
  }
  if (!['index', 'types', 'main', 'frontend-entry', 'env'].includes(stem) && !/\.config\b/.test(stem))
    tokens.push(...splitIdentifier(stem.replace(/(?:\.browser)?\.dom\.test$|\.browser\.test$|\.test$|\.spec$/, '')))
  return [...new Set(tokens)]
}

function getFunctionScopeName(node) {
  if (node.id?.name)
    return node.id.name
  const parent = node.parent
  if (!parent)
    return null
  if (parent.type === 'VariableDeclarator' && parent.id?.type === 'Identifier')
    return parent.id.name
  if (['PropertyDefinition', 'MethodDefinition', 'TSAbstractMethodDefinition', 'Property'].includes(parent.type))
    return getPropertyKeyName(parent.key)
  if (parent.type === 'AssignmentPattern' && parent.left?.type === 'Identifier')
    return parent.left.name
  return null
}

function inferKeysFromType(typeNode, state) {
  const members = resolveTypeMembers(typeNode, state)
  const keys = []
  for (const member of members) {
    if (member.type === 'TSPropertySignature') {
      const keyName = getPropertyKeyName(member.key)
      if (keyName)
        keys.push({ node: member.key, name: keyName, member })
    } else if (member.type === 'TSCallSignatureDeclaration') {
      const firstParameter = member.params?.[0]
      const literalType = firstParameter?.typeAnnotation?.typeAnnotation
      if (literalType?.type === 'TSLiteralType' && typeof literalType.literal?.value === 'string')
        keys.push({ node: literalType.literal, name: literalType.literal.value, member })
    }
  }
  return keys
}

export const namingRule = {
  meta: {
    type: 'suggestion',
    docs: {
      description: 'Enforce AstroPhoto domain and three-layer semantic naming for TypeScript and Vue code.',
    },
    schema: [{
      type: 'object',
      properties: {
        baseline: { type: 'object' },
        rootDir: { type: 'string' },
        zeroBaselinePaths: { type: 'array', items: { type: 'string' } },
        disabled: { type: 'boolean' },
      },
    }],
  },
  create(context) {
    const options = context.options[0] ?? {}
    if (options.disabled)
      return {}
    const rootDir = options.rootDir ?? FRONTEND_ROOT
    const relativePath = normalizeRelativePath(rootDir, context.filename)
    const sourceCode = context.sourceCode
    const fileDomainTokens = createDomainTokens(relativePath)
    const violations = []
    const seenViolations = new Set()
    const scopeStack = ['module']
    const classTokenStack = []
    const handledTypeMembers = new Set()
    const state = {
      relativePath,
      typeDefinitions: new Map(),
      bindingFacts: new WeakMap(),
      resolveBinding(node) {
        if (node?.type !== 'Identifier') return undefined
        for (let scope = sourceCode.getScope(node); scope; scope = scope.upper) {
          const binding = scope.set.get(node.name)
          if (binding) return binding
        }
      },
      resolveCall(node) {
        const name = getCalleeName(node)
        const root = node?.type === 'MemberExpression' ? node.object : node
        const definition = this.resolveBinding(root)?.defs[0]
        if (!definition) return name
        if (definition.parent?.source?.value !== 'vue') return null
        return node.type === 'MemberExpression' ? getPropertyKeyName(node.property) : definition.node.imported?.name
      },
      fileDomainTokens,
      classTokenStack,
    }

    function currentScope() {
      return scopeStack[scopeStack.length - 1]
    }

    function currentDomainTokens() {
      return [...fileDomainTokens, ...classTokenStack.flat()]
    }

    function recordViolation(node, code, symbol, explanation, scope = currentScope()) {
      const start = node?.range?.[0] ?? `${node?.loc?.start?.line ?? 0}:${node?.loc?.start?.column ?? 0}`
      const dedupeKey = `${start}|${code}|${symbol}|${scope}`
      if (seenViolations.has(dedupeKey))
        return
      seenViolations.add(dedupeKey)
      violations.push({
        node: node ?? sourceCode.ast,
        code,
        symbol,
        scope,
        explanation,
        fingerprint: createNamingFingerprint(code, symbol, scope),
      })
    }

    function validateIdentifier(node, kind, validationOptions = {}) {
      if (!node)
        return
      const identifier = node.name ?? getStaticString(node)
      if (!identifier)
        return
      const finding = checkIdentifierName(identifier, kind, {
        ...validationOptions,
        context: { domainTokens: currentDomainTokens() },
      })
      if (finding)
        recordViolation(node, finding.code, identifier, finding.message, validationOptions.scope)
    }

    function validatePropIdentifier(node, name, facets) {
      const finding = checkPropName(name, facets)
      if (finding)
        recordViolation(node, finding.code, name, finding.message, 'module')
    }

    function validateEventNode(node, rawName) {
      const finding = checkEventName(rawName)
      if (finding)
        recordViolation(node, finding.code, rawName, finding.message, 'module')
    }

    function validateBindingPattern(pattern, kind, bindingOptions = {}) {
      if (!pattern)
        return
      if (pattern.type === 'Identifier') {
        const facets = inferBindingFacets(pattern, bindingOptions.initializer, state)
        if (kind === 'parameter' && pattern.typeAnnotation) {
          const binding = state.resolveBinding(pattern)
          if (binding && !binding.references.some(reference => reference.isWrite()))
            state.bindingFacts.set(binding, facets)
        }
        if (bindingOptions.protocol)
          return
        if (kind === 'prop') {
          const finding = checkPropName(pattern.name, facets)
          if (finding)
            recordViolation(pattern, finding.code, pattern.name, finding.message, bindingOptions.scope)
          return
        }
        if (facets.function)
          facets.callback = true
        if (kind === 'parameter' && ['event', 'e', 'error', 'reason'].includes(pattern.name)) {
          if (!/^[a-z][A-Za-z0-9]*$/.test(pattern.name))
            validateIdentifier(pattern, kind, { facets })
          return
        }
        validateIdentifier(pattern, kind, {
          facets,
          constant: bindingOptions.constant,
          scope: bindingOptions.scope,
        })
        return
      }
      if (pattern.type === 'AssignmentPattern') {
        validateBindingPattern(pattern.left, kind, {
          ...bindingOptions,
          initializer: pattern.right,
        })
        return
      }
      if (pattern.type === 'RestElement') {
        validateBindingPattern(pattern.argument, kind, bindingOptions)
        return
      }
      if (pattern.type === 'TSParameterProperty') {
        validateBindingPattern(pattern.parameter, kind, bindingOptions)
        return
      }
      if (pattern.type === 'ObjectPattern') {
        for (const property of pattern.properties) {
          const propertyOptions = { ...bindingOptions, initializer: undefined }
          if (property.type === 'RestElement')
            validateBindingPattern(property.argument, kind, propertyOptions)
          else
            validateBindingPattern(property.value, kind, propertyOptions)
        }
        return
      }
      if (pattern.type === 'ArrayPattern') {
        for (const element of pattern.elements)
          validateBindingPattern(element, kind, { ...bindingOptions, initializer: undefined })
      }
    }

    function isBrowserObserverStub(declaration) {
      if (declaration.type !== 'ClassDeclaration') return false
      const binding = sourceCode.getDeclaredVariables(declaration).find(variable => variable.scope.type !== 'class')
      return binding?.references.some(({ identifier }) => {
        const call = identifier.parent
        if (call.type !== 'CallExpression' || call.arguments[1] !== identifier
          || call.callee.type !== 'MemberExpression' || call.callee.computed
          || call.callee.property.name !== 'stubGlobal') return false
        const imported = state.resolveBinding(call.callee.object)?.defs[0]
        return imported?.parent?.source?.value === 'vitest' && imported.node.imported?.name === 'vi'
          && ['IntersectionObserver', 'MutationObserver', 'PerformanceObserver', 'ReportingObserver'].includes(getStaticString(call.arguments[0]))
      })
    }

    function externalMethod(node) {
      const method = node.type === 'FunctionExpression' ? node.parent : node
      if (!['MethodDefinition', 'TSMethodSignature'].includes(method.type)) return false
      const name = getPropertyKeyName(method.key)
      const declaration = method.parent.parent
      if (name === 'takeRecords' && method.kind === 'method' && !method.static && !method.value?.params.length)
        return isBrowserObserverStub(declaration)
      if (!isHostProtocolName(name)) return false
      if (declaration.type === 'TSInterfaceDeclaration')
        return /^(?:Host|Comfy)/.test(declaration.id?.name)
      const base = declaration.superClass
      if (base?.name === 'EventTarget' && /^(add|remove)(Custom)?EventListener$/.test(name)) return true
      const definition = state.resolveBinding(base)?.defs[0]
      return definition?.parent?.source?.value === '@comfyorg/comfyui-frontend-types'
    }

    function validateFunctionParameters(node) {
      const external = externalMethod(node)
      for (const [index, parameter] of node.params.entries()) {
        if (external && index < 2 && /^(add|remove)(Custom)?EventListener$/.test(getFunctionScopeName(node))) continue
        validateBindingPattern(parameter, 'parameter', {
          callback: true,
        })
      }
    }

    function pushClassContext(node) {
      const className = node.id?.name ?? ''
      classTokenStack.push(className ? splitIdentifier(className) : [])
      scopeStack.push(className || currentScope())
    }

    function popClassContext() {
      scopeStack.pop()
      classTokenStack.pop()
    }

    function pushFunctionContext(node) {
      const scopeName = getFunctionScopeName(node)
      scopeStack.push(scopeName || currentScope())
    }

    function popFunctionContext() {
      scopeStack.pop()
    }

    function validateTypeAliasOrInterface(node) {
      validateIdentifier(node.id, node.type === 'TSEnumDeclaration' ? 'enum' : 'type')
      scopeStack.push(node.id?.name ?? currentScope())
    }

    function popTypeAliasOrInterface() {
      scopeStack.pop()
    }

    function inspectTemplateAttribute(node) {
      if (!node.directive || !node.key)
        return
      const directiveName = node.key.name?.name
      const argumentNode = node.key.argument
      const argumentName = typeof argumentNode?.name === 'string'
        ? argumentNode.name
        : argumentNode?.name?.name
      if (directiveName === 'bind' && argumentName === 'key') {
        inspectMountKeyExpression(node.value?.expression)
        return
      }
      if (directiveName === 'on' && argumentName) {
        const eventName = String(argumentName)
        if (eventName.startsWith('update:') || eventName.startsWith('vue:') || isDomEvent(toCamelCaseEvent(eventName)))
          return
        const finding = checkEventName(eventName)
        if (finding)
          recordViolation(argumentNode, finding.code, eventName, finding.message, 'template')
        return
      }
    }

    function validateTemplateLoopPattern(pattern) {
      if (!pattern)
        return
      if (Array.isArray(pattern)) {
        for (const item of pattern) validateTemplateLoopPattern(item)
        return
      }
      if (pattern.type === 'VIdentifier' || pattern.type === 'Identifier') {
        const name = pattern.name
        if (['index', 'key'].includes(name))
          return
        const finding = checkIdentifierName(name, 'variable', { context: { domainTokens: currentDomainTokens() } })
        if (finding)
          recordViolation(pattern, finding.code, name, finding.message, 'template')
        return
      }
      if (pattern.type === 'AssignmentPattern') {
        validateTemplateLoopPattern(pattern.left)
        return
      }
      if (pattern.type === 'RestElement') {
        validateTemplateLoopPattern(pattern.argument)
        return
      }
      if (pattern.type === 'ObjectPattern') {
        for (const property of pattern.properties) {
          if (property.type === 'RestElement')
            validateTemplateLoopPattern(property.argument)
          else
            validateTemplateLoopPattern(property.value)
        }
        return
      }
      if (pattern.type === 'ArrayPattern') {
        for (const element of pattern.elements)
          validateTemplateLoopPattern(element)
      }
    }

    function inspectMountKeyExpression(rawExpression) {
      const expression = unwrapExpression(rawExpression)
      if (!expression)
        return
      if (expression.type === 'Identifier') {
        const finding = checkMountKeyName(expression.name)
        if (finding)
          recordViolation(expression, finding.code, expression.name, finding.message, 'template')
        return
      }
      if (expression.type === 'MemberExpression') {
        const keyName = expression.computed ? getStaticString(expression.property) : getPropertyKeyName(expression.property)
        const finding = checkMountKeyName(keyName)
        if (finding)
          recordViolation(expression.property, finding.code, keyName, finding.message, 'template')
        return
      }
      if (expression.type === 'ConditionalExpression') {
        inspectMountKeyExpression(expression.consequent)
        inspectMountKeyExpression(expression.alternate)
        return
      }
      if (expression.type === 'LogicalExpression') {
        inspectMountKeyExpression(expression.left)
        inspectMountKeyExpression(expression.right)
        return
      }
      if (expression.type === 'BinaryExpression') {
        inspectMountKeyExpression(expression.left)
        inspectMountKeyExpression(expression.right)
        return
      }
      if (expression.type === 'TemplateLiteral') {
        for (const embedded of expression.expressions)
          inspectMountKeyExpression(embedded)
      }
    }

    function preScanAst() {
      state.typeDefinitions.resolveImport = importedTypes(rootDir, context.filename, sourceCode.ast)
      walkAst(sourceCode.ast, node => {
        if (['TSInterfaceDeclaration', 'TSTypeAliasDeclaration'].includes(node.type)) {
          const typeName = node.id?.name
          if (typeName)
            state.typeDefinitions.set(typeName, node)
        }
      })
      walkAst(sourceCode.ast, node => {
        if (node.type !== 'CallExpression')
          return
        const rootName = getCallableRootName(node.callee, state)
        if (['describe', 'it', 'test', 'bench'].includes(rootName)) {
          const title = getStaticString(node.arguments?.[0])
          if (title !== null) {
            const finding = checkTestTitle(title)
            if (finding)
              recordViolation(node.arguments[0], finding.code, title, finding.message, 'test')
          }
          return
        }
        if (rootName === 'defineProps')
          inspectDefineProps(node)
        else if (rootName === 'defineEmits')
          inspectDefineEmits(node)
        else if (rootName === 'defineModel')
          inspectDefineModel(node)
        else if (rootName === 'defineSlots') {
          for (const member of resolveTypeMembers(getTypeArgumentNodes(node)[0], state)) {
            if (!member.key) continue
            handledTypeMembers.add(member)
            validateIdentifier(member.key, 'member')
          }
        }
      })
      walkAst(sourceCode.ast.templateBody, node => {
        if (node.type === 'VAttribute')
          inspectTemplateAttribute(node)
        else if (node.type === 'VForExpression')
          validateTemplateLoopPattern(node.left)
        else if (node.type === 'VSlotScopeExpression')
          validateTemplateLoopPattern(node.params)
        else if (node.type === 'CallExpression')
          inspectEmitCall(node)
      })
    }

    function inspectDefineProps(node) {
      const typeArgument = getTypeArgumentNodes(node)[0]
      if (typeArgument) {
        for (const { node: keyNode, name, member } of inferKeysFromType(typeArgument, state)) {
          handledTypeMembers.add(member)
          const annotation = getTypeAnnotationNode(member)
          const facets = annotation ? inferTypeFacets(annotation, state.typeDefinitions) : {}
          validatePropIdentifier(keyNode, name, facets)
        }
        return
      }
      const argument = unwrapExpression(node.arguments?.[0])
      if (argument?.type !== 'ObjectExpression')
        return
      for (const property of argument.properties) {
        if (property.type !== 'Property')
          continue
        const keyName = getPropertyKeyName(property.key)
        if (!keyName)
          continue
        const facets = inferExpressionFacets(property.value, state, false)
        validatePropIdentifier(property.key, keyName, facets)
      }
    }

    const emitBindings = new Set()
    function inspectEmitCall(node) {
      if (!emitBindings.has(getCalleeName(node.callee))) return
      const eventName = getStaticString(node.arguments[0])
      if (eventName) validateEventNode(node.arguments[0], eventName)
    }

    function inspectDefineEmits(node) {
      if (node.parent.type === 'VariableDeclarator' && node.parent.id.type === 'Identifier')
        emitBindings.add(node.parent.id.name)
      const typeArgument = getTypeArgumentNodes(node)[0]
      if (typeArgument) {
        for (const { node: keyNode, name, member } of inferKeysFromType(typeArgument, state)) {
          handledTypeMembers.add(member)
          validateEventNode(keyNode, name)
          for (const element of getTypeAnnotationNode(member)?.elementTypes ?? []) {
            if (element.type === 'TSNamedTupleMember')
              validateIdentifier(element.label, 'parameter', { facets: inferTypeFacets(element.elementType, state.typeDefinitions) })
          }
        }
        return
      }
      const argument = unwrapExpression(node.arguments?.[0])
      if (argument?.type === 'ArrayExpression') {
        for (const element of argument.elements) {
          const eventName = getStaticString(element)
          if (eventName)
            validateEventNode(element, eventName)
        }
        return
      }
      if (argument?.type !== 'ObjectExpression')
        return
      for (const property of argument.properties) {
        if (property.type !== 'Property')
          continue
        const keyName = getPropertyKeyName(property.key)
        if (keyName)
          validateEventNode(property.key, keyName)
      }
    }

    function inspectDefineModel(node) {
      const modelName = getStaticString(node.arguments?.[0])
      if (!modelName)
        return
      validatePropIdentifier(node.arguments[0], modelName, {})
    }

    function reportViolations() {
      const componentPath = relativePath.replace(/(?:\.(?:browser|dom))?\.(?:test|spec)\.ts$/, '.vue')
      const isComponentTest = componentPath !== relativePath
        && statSync(resolve(rootDir, componentPath), { throwIfNoEntry: false })?.isFile()
      const fileFinding = checkFileName(isComponentTest ? componentPath : relativePath)
      if (fileFinding) {
        const fileName = relativePath.split('/').at(-1) ?? relativePath
        recordViolation(sourceCode.ast, fileFinding.code, fileName, fileFinding.message, 'file')
      }
      const canUseBaseline = permitsNamingHistory(relativePath, options)
      const remaining = canUseBaseline ? getBaselineCounts(options.baseline, relativePath) : new Map()
      for (const violation of violations) {
        const count = remaining.get(violation.fingerprint) ?? 0
        if (count > 0) {
          remaining.set(violation.fingerprint, count - 1)
          continue
        }
        context.report({
          node: violation.node,
          message: formatNamingMessage(violation.code, violation.symbol, violation.scope, violation.explanation),
        })
      }
    }

    return {
      ...contractVisitors(sourceCode, recordViolation, state),
      Program(node) {
        preScanAst()
        state.program = node
      },
      'Program:exit'() {
        reportViolations()
      },
      FunctionDeclaration(node) {
        if (node.id)
          validateIdentifier(node.id, 'function', { facets: { predicate: inferFunctionPredicate(node, state) } })
        pushFunctionContext(node)
        validateFunctionParameters(node)
      },
      'FunctionDeclaration:exit'() {
        popFunctionContext()
      },
      FunctionExpression(node) {
        if (node.id)
          validateIdentifier(node.id, 'function', { facets: { callback: true } })
        pushFunctionContext(node)
        validateFunctionParameters(node)
      },
      'FunctionExpression:exit'() {
        popFunctionContext()
      },
      ArrowFunctionExpression(node) {
        pushFunctionContext(node)
        validateFunctionParameters(node)
      },
      'ArrowFunctionExpression:exit'() {
        popFunctionContext()
      },
      VariableDeclarator(node) {
        const declarationKind = node.parent?.type === 'VariableDeclaration' ? node.parent.kind : 'let'
        const initializer = node.init ? unwrapExpression(node.init) : null
        const calleeName = initializer?.type === 'CallExpression' ? getCalleeName(initializer.callee) : null
        if (node.id.type === 'Identifier') {
          if (initializer?.type === 'ClassExpression') {
            validateIdentifier(node.id, 'class')
            return
          }
          if (calleeName === 'defineProps' || calleeName === 'defineEmits' || calleeName === 'defineSlots') {
            if (['props', 'emit', 'slots'].includes(node.id.name))
              return
          }
          const facets = inferBindingFacets(node.id, initializer, state)
          const binding = state.resolveBinding(node.id)
          if (binding && declarationKind === 'const')
            state.bindingFacts.set(binding, facets)
          const isFunctionValue = facets.function === true
          if (['ArrowFunctionExpression', 'FunctionExpression'].includes(initializer?.type))
            facets.declaredFunction = true
          if (isFunctionValue) {
            validateIdentifier(node.id, 'variable', {
              facets: { ...facets, callback: true },
              constant: declarationKind === 'const',
            })
          } else {
            validateIdentifier(node.id, 'variable', {
              facets,
              constant: declarationKind === 'const',
            })
          }
          return
        }
        const kind = calleeName === 'defineProps' ? 'prop' : 'variable'
        validateBindingPattern(node.id, kind, {
          initializer,
          constant: declarationKind === 'const',
        })
      },
      ClassDeclaration(node) {
        if (node.id)
          validateIdentifier(node.id, 'class')
        pushClassContext(node)
      },
      'ClassDeclaration:exit'() {
        popClassContext()
      },
      ClassExpression(node) {
        if (node.id)
          validateIdentifier(node.id, 'class')
        pushClassContext(node)
      },
      'ClassExpression:exit'() {
        popClassContext()
      },
      MethodDefinition(node) {
        const keyName = getPropertyKeyName(node.key)
        if (!keyName || keyName === 'constructor' || externalMethod(node))
          return
        const facets = inferExpressionFacets(node.value, state, false)
        if (node.kind === 'get' || node.kind === 'set')
          validateIdentifier(node.key, 'member', { facets })
        else
          validateIdentifier(node.key, 'function', { facets: { ...facets, callback: true } })
      },
      PropertyDefinition(node) {
        const keyName = getPropertyKeyName(node.key)
        if (!keyName || isProtocolKey(keyName))
          return
        const facets = inferBindingFacets(node, unwrapExpression(node.value), state)
        validateIdentifier(node.key, 'member', { facets })
      },
      TSParameterProperty(node) {
        validateBindingPattern(node.parameter, 'parameter')
      },
      TSTypeAliasDeclaration(node) {
        validateTypeAliasOrInterface(node)
      },
      'TSTypeAliasDeclaration:exit'() {
        popTypeAliasOrInterface()
      },
      TSInterfaceDeclaration(node) {
        validateTypeAliasOrInterface(node)
      },
      'TSInterfaceDeclaration:exit'() {
        popTypeAliasOrInterface()
      },
      TSEnumDeclaration(node) {
        validateTypeAliasOrInterface(node)
      },
      'TSEnumDeclaration:exit'() {
        popTypeAliasOrInterface()
      },
      TSTypeParameter(node) {
        const name = typeof node.name === 'string' ? node.name : node.name.name
        if (node.parent?.params?.length > 1 && /^[A-Z]$/.test(name))
          recordViolation(node, 'generic-role', name, 'Describe each type parameter by its role.')
        if (typeof node.name === 'string')
          validateIdentifier({ name: node.name, range: node.range, loc: node.loc }, 'typeParameter')
        else
          validateIdentifier(node.name, 'typeParameter')
      },
      ImportSpecifier(node) {
        if (node.local.name !== node.imported.name && !isExternalComponent(node))
          validateIdentifier(node.local, node.importKind === 'type' || node.parent.importKind === 'type' ? 'type' : 'variable',
            { constant: /^[A-Z0-9_]+$/.test(node.local.name) })
      },
      ExportSpecifier(node) {
        if (node.exported.name !== node.local.name && !isExternalComponent(node))
          validateIdentifier(node.exported, node.exportKind === 'type' || node.parent.exportKind === 'type' ? 'type' : 'variable',
            { constant: /^[A-Z0-9_]+$/.test(node.exported.name) })
      },
      TSEnumMember(node) {
        const keyName = getPropertyKeyName(node.id)
        if (keyName && node.id.type !== 'Literal')
          validateIdentifier(node.id, 'enumMember')
      },
      TSPropertySignature(node) {
        if (handledTypeMembers.has(node) || node.computed)
          return
        const keyName = getPropertyKeyName(node.key)
        if (isTransportMember(relativePath, currentScope(), keyName, node) || isProtocolKey(keyName))
          return
        const annotation = getTypeAnnotationNode(node)
        const facets = annotation ? inferTypeFacets(annotation, state.typeDefinitions) : {}
        validateIdentifier(node.key, 'member', { facets })
      },
      TSMethodSignature(node) {
        if (handledTypeMembers.has(node) || node.computed)
          return
        if (externalMethod(node))
          return
        validateIdentifier(node.key, 'function', { facets: { callback: true } })
      },
      CallExpression: inspectEmitCall,
      Property(node) {
        if (node.parent.type !== 'ObjectExpression' || node.shorthand) return
        const key = node.computed ? getStaticString(node.key) : getPropertyKeyName(node.key)
        let parent = node.parent.parent
        while (parent?.type === 'Property' && parent.parent?.type === 'ObjectExpression')
          parent = parent.parent.parent
        if (!key || isProtocolKey(key) || !['ArrowFunctionExpression', 'FunctionExpression'].includes(node.value?.type)) return
        if (parent?.type === 'ReturnStatement' || parent?.type === 'ArrowFunctionExpression')
          validateIdentifier(node.key, 'function', { facets: inferExpressionFacets(node.value, state, false) })
      },
      CatchClause(node) {
        if (node.param?.type === 'Identifier' && ['error', 'reason'].includes(node.param.name))
          return
        if (node.param?.type === 'Identifier')
          validateIdentifier(node.param, 'parameter')
      },
    }
  },
}
