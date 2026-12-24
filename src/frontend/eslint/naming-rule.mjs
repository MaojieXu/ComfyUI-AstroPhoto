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
  'tests/**/*.ts',
  '*.mts',
]
const baselineCache = new WeakMap()

const GENERIC_PATH_SEGMENTS = new Set([
  'src', 'frontend', 'features', 'shared', 'components', 'component', 'composables',
  'composable', 'services', 'service', 'model', 'models', 'host', 'runtime', 'api', 'app',
  'contracts', 'contract', 'i18n', 'styles', 'style', 'tests', 'test', 'integration',
  'e2e', 'support', 'performance', 'eslint', 'node_modules',
])

const PROTOCOL_TYPE_NAME_SUFFIXES = new Set([
  'Props', 'Emits', 'Options', 'Args', 'Response', 'Request', 'Payload', 'Receipt',
  'Plan', 'Impact', 'Summary', 'Detail', 'Query', 'Input', 'Definition', 'Frame',
  'Report', 'Page', 'Status', 'Config', 'Snapshot', 'Result',
])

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
  'map', 'filter', 'slice', 'splice', 'concat', 'flat', 'flatMap', 'split', 'entries',
  'keys', 'values', 'from', 'fromEntries', 'matchAll', 'reduceRight',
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

function getBaselineCounts(rawBaseline, relativePath) {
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

function isCorePath(relativePath) {
  return relativePath.split('/').includes('core')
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

function getCallableRootName(candidate) {
  const node = unwrapExpression(candidate)
  if (!node)
    return null
  if (node.type === 'Identifier')
    return node.name
  if (node.type === 'MemberExpression') {
    const propertyName = getPropertyKeyName(node.property)
    if (['each', 'only', 'skip', 'todo', 'concurrent', 'sequential', 'fails'].includes(propertyName))
      return getCallableRootName(node.object)
    return propertyName
  }
  if (node.type === 'CallExpression')
    return getCallableRootName(node.callee)
  return null
}

function getRootCallName(node) {
  return getCallableRootName(node.callee)
}

function mergeFacets(...facetGroups) {
  return facetGroups.reduce((merged, group) => {
    for (const key of ['function', 'callback', 'predicate', 'boolean', 'collection', 'numeric']) {
      if (group?.[key])
        merged[key] = true
    }
    return merged
  }, {})
}

function inferTypeFacets(typeNode, typeDefinitions, visitedTypes = new Set()) {
  if (!typeNode || typeof typeNode !== 'object')
    return {}
  if (typeNode.type === 'TSTypeAnnotation' || typeNode.type === 'TSParenthesizedType')
    return inferTypeFacets(typeNode.typeAnnotation, typeDefinitions, visitedTypes)
  if (typeNode.type === 'TSBooleanKeyword')
    return { boolean: true }
  if (typeNode.type === 'TSNumberKeyword')
    return { numeric: true }
  if (typeNode.type === 'TSFunctionType')
    return { function: true, callback: true }
  if (typeNode.type === 'TSArrayType')
    return { collection: true }
  if (typeNode.type === 'TSLiteralType') {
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
    if (memberFacets.every(facets => facets.boolean))
      return { boolean: true }
    if (memberFacets.every(facets => facets.numeric))
      return { numeric: true }
    if (memberFacets.every(facets => facets.function))
      return { function: true, callback: true }
    if (memberFacets.every(facets => facets.collection))
      return { collection: true }
    return mergeFacets(...memberFacets)
  }
  if (typeNode.type === 'TSIntersectionType') {
    const memberFacets = typeNode.types.map(member => inferTypeFacets(member, typeDefinitions, visitedTypes))
    return mergeFacets(...memberFacets)
  }
  if (typeNode.type === 'TSTypeReference') {
    const typeName = typeNode.typeName?.type === 'Identifier' ? typeNode.typeName.name : null
    const typeArguments = typeNode.typeArguments?.params ?? []
    if (['Array', 'ReadonlyArray', 'Set', 'ReadonlySet', 'Map', 'ReadonlyMap', 'WeakMap', 'WeakSet', 'Record'].includes(typeName))
      return { collection: true }
    if (['Partial', 'Required', 'Readonly', 'NonNullable', 'Ref', 'ShallowRef', 'ComputedRef', 'WritableComputedRef'].includes(typeName))
      return mergeFacets(...typeArguments.map(argument => inferTypeFacets(argument, typeDefinitions, visitedTypes)))
    if (typeName && typeDefinitions.has(typeName) && !visitedTypes.has(typeName)) {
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
  const calleeName = getCalleeName(node.callee)
  const callee = unwrapExpression(node.callee)
  const typeArguments = getTypeArgumentNodes(node)
  if (callee?.type === 'Identifier') {
    if (calleeName === 'ref' || calleeName === 'shallowRef' || calleeName === 'computed' || calleeName === 'reactive') {
      const fromType = typeArguments.length ? inferTypeFacets(typeArguments[0], state.typeDefinitions) : {}
      if (calleeName === 'computed' && node.arguments.length) {
        const callback = unwrapExpression(node.arguments[0])
        if (callback?.type === 'ArrowFunctionExpression' || callback?.type === 'FunctionExpression')
          return mergeFacets(fromType, inferExpressionFacets(callback.body, state, true))
      }
      if (node.arguments.length && calleeName !== 'computed')
        return mergeFacets(fromType, inferExpressionFacets(node.arguments[0], state, false))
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
  if (node.type === 'ArrowFunctionExpression' || node.type === 'FunctionExpression')
    return { function: true, callback: true, predicate: inferFunctionPredicate(node, state) }
  if (node.type === 'Literal') {
    if (typeof node.value === 'boolean')
      return { boolean: true }
    if (typeof node.value === 'number')
      return { numeric: true }
    return {}
  }
  if (node.type === 'ArrayExpression')
    return { collection: true }
  if (node.type === 'NewExpression') {
    const calleeName = getCalleeName(node.callee)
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
      if (node.operator === '+' && (left.numeric || right.numeric) && !left.boolean && !right.boolean)
        return { numeric: true }
      return mergeFacets(left, right)
    }
    return {}
  }
  if (node.type === 'LogicalExpression')
    return mergeFacets(inferExpressionFacets(node.left, state, false), inferExpressionFacets(node.right, state, false))
  if (node.type === 'ConditionalExpression') {
    const consequent = inferExpressionFacets(node.consequent, state, allowReturn)
    const alternate = inferExpressionFacets(node.alternate, state, allowReturn)
    return mergeFacets(consequent, alternate)
  }
  if (node.type === 'CallExpression')
    return inferCallFacets(node, state)
  if (node.type === 'MemberExpression') {
    const propertyName = getPropertyKeyName(node.property)
    if (['length', 'size', 'devicePixelRatio'].includes(propertyName))
      return { numeric: true }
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
  return mergeFacets(typeFacets, expressionFacets)
}

function resolveTypeMembers(typeNode, state) {
  if (!typeNode)
    return []
  if (typeNode.type === 'TSTypeLiteral')
    return typeNode.members
  if (typeNode.type === 'TSIntersectionType' || typeNode.type === 'TSUnionType')
    return typeNode.types.flatMap(member => resolveTypeMembers(member, state))
  if (typeNode.type === 'TSTypeReference' && typeNode.typeName?.type === 'Identifier') {
    const typeName = typeNode.typeName.name
    const definition = state.typeDefinitions.get(typeName)
    if (!definition)
      return []
    if (definition.type === 'TSInterfaceDeclaration')
      return definition.body.body
    if (definition.type === 'TSTypeAliasDeclaration')
      return resolveTypeMembers(definition.typeAnnotation, state)
  }
  return []
}

function isProtocolShapePath(relativePath) {
  return /(?:^|\/)(?:api|contracts|host)\//.test(relativePath)
    || /(?:^|\/)schemas\//.test(relativePath)
    || /(?:^|\/)runtime\/services\//.test(relativePath)
    || /(?:^|\/)model\/types\.ts$/.test(relativePath)
    || /(?:^|\/)types\.ts$/.test(relativePath)
    || relativePath.endsWith('.d.ts')
}

function isProtocolTypeName(typeName) {
  if (!typeName)
    return false
  return [...PROTOCOL_TYPE_NAME_SUFFIXES].some(suffix => typeName.endsWith(suffix))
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
      const identifier = node.name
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
          if (property.type === 'RestElement')
            validateBindingPattern(property.argument, kind, bindingOptions)
          else
            validateBindingPattern(property.value, kind, bindingOptions)
        }
        return
      }
      if (pattern.type === 'ArrayPattern') {
        for (const element of pattern.elements)
          validateBindingPattern(element, kind, bindingOptions)
      }
    }

    function validateFunctionParameters(node) {
      if (isHostProtocolName(getFunctionScopeName(node)))
        return
      for (const parameter of node.params) {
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
        if (!expression.computed) {
          const keyName = getPropertyKeyName(expression.property)
          if (keyName) {
            const finding = checkMountKeyName(keyName)
            if (finding)
              recordViolation(expression.property, finding.code, keyName, finding.message, 'template')
          }
        } else {
          inspectMountKeyExpression(expression.property)
        }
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
        const rootName = getRootCallName(node)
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
      })
      walkAst(sourceCode.ast.templateBody, node => {
        if (node.type === 'VAttribute')
          inspectTemplateAttribute(node)
        else if (node.type === 'VForExpression')
          validateTemplateLoopPattern(node.left)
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

    function inspectDefineEmits(node) {
      const typeArgument = getTypeArgumentNodes(node)[0]
      if (typeArgument) {
        for (const { node: keyNode, name, member } of inferKeysFromType(typeArgument, state)) {
          handledTypeMembers.add(member)
          validateEventNode(keyNode, name)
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
      const fileFinding = checkFileName(relativePath)
      if (fileFinding) {
        const fileName = relativePath.split('/').at(-1) ?? relativePath
        recordViolation(sourceCode.ast, fileFinding.code, fileName, fileFinding.message, 'file')
      }
      const canUseBaseline = Boolean(options.baseline)
        && !isCorePath(relativePath)
        && !(options.zeroBaselinePaths ?? []).some(prefix => relativePath === prefix || relativePath.startsWith(prefix.endsWith('/') ? prefix : `${prefix}/`))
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
      Program(node) {
        preScanAst()
        state.program = node
      },
      'Program:exit'() {
        reportViolations()
      },
      FunctionDeclaration(node) {
        if (node.id)
          validateIdentifier(node.id, 'function')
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
          const isFunctionValue = facets.function === true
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
        if (!keyName || keyName === 'constructor' || isHostProtocolName(keyName))
          return
        const facets = inferExpressionFacets(node.value, state, false)
        if (node.kind === 'get' || node.kind === 'set')
          validateIdentifier(node.key, 'member', { facets })
        else
          validateIdentifier(node.key, 'function', { facets: { ...facets, callback: true } })
      },
      PropertyDefinition(node) {
        const keyName = getPropertyKeyName(node.key)
        if (!keyName || isProtocolKey(keyName) || isHostProtocolName(keyName))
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
        if (typeof node.name === 'string')
          validateIdentifier({ name: node.name, range: node.range, loc: node.loc }, 'typeParameter')
        else
          validateIdentifier(node.name, 'typeParameter')
      },
      TSEnumMember(node) {
        const keyName = getPropertyKeyName(node.id)
        if (keyName && node.id.type !== 'Literal')
          validateIdentifier(node.id, 'enumMember')
      },
      TSPropertySignature(node) {
        if (handledTypeMembers.has(node) || node.computed)
          return
        if (isProtocolShapePath(relativePath))
          return
        const keyName = getPropertyKeyName(node.key)
        if (!keyName || isProtocolKey(keyName))
          return
        const parentName = currentScope()
        if (isProtocolTypeName(parentName))
          return
        const annotation = getTypeAnnotationNode(node)
        const facets = annotation ? inferTypeFacets(annotation, state.typeDefinitions) : {}
        validateIdentifier(node.key, 'member', { facets })
      },
      TSMethodSignature(node) {
        if (handledTypeMembers.has(node) || node.computed)
          return
        if (isProtocolShapePath(relativePath))
          return
        const keyName = getPropertyKeyName(node.key)
        if (!keyName || isProtocolKey(keyName) || isHostProtocolName(keyName))
          return
        const parentName = currentScope()
        if (isProtocolTypeName(parentName))
          return
        validateIdentifier(node.key, 'function', { facets: { callback: true } })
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
