import { readFileSync } from 'node:fs'
import { URL } from 'node:url'

const vocabulary = JSON.parse(readFileSync(new URL('../../../scripts/standards/vocabulary.json', import.meta.url), 'utf8'))
const fillerEndings = new Set(vocabulary.fillerEndings)
const numericPlaceholders = new Set(vocabulary.numericPlaceholders)
const opposingDirections = new Set(Object.values(vocabulary.directions).flatMap(
  ([first, second]) => [first + '_' + second, second + '_' + first],
))
const units = new Map(Object.entries(vocabulary.units).flatMap(([unit, names]) => names.map(name => [name, unit])))
export const NAMING_RULE_ID = 'astrophotoNaming/naming'

export function validateNamingBaseline(rawBaseline) {
  if (!rawBaseline || typeof rawBaseline !== 'object' || Array.isArray(rawBaseline))
    throw new TypeError('Naming baseline must be an object keyed by relative file path.')
  for (const [relativePath, fingerprints] of Object.entries(rawBaseline)) {
    if (typeof relativePath !== 'string' || !relativePath || relativePath.startsWith('/') || relativePath.includes('\\'))
      throw new TypeError('Naming baseline paths must be normalized relative POSIX paths.')
    if (!Array.isArray(fingerprints) || fingerprints.some(fingerprint => typeof fingerprint !== 'string' || !fingerprint))
      throw new TypeError(`Naming baseline entries for ${relativePath} must be non-empty fingerprint strings.`)
  }
  return rawBaseline
}

const OPAQUE_FINAL_WORDS = new Set([
  'data', 'info', 'information', 'payload', 'thing', 'stuff', 'flag',
  'temp', 'temporary', 'unknown', 'anything', 'something', 'foo', 'bar', 'baz', 'misc',
])

const OPAQUE_ANYWHERE_WORDS = new Set([
  'data', 'info', 'information', 'payload', 'thing', 'stuff', 'flag',
  'temp', 'temporary', 'unknown', 'anything', 'something', 'foo', 'bar', 'baz', 'misc',
])

const OPAQUE_QUALIFIER_WORDS = new Set([
  'data', 'info', 'information', 'payload', 'raw', 'current', 'temp', 'temporary',
  'generic', 'simple', 'common', 'misc', 'value', 'item', 'object', 'thing', 'stuff',
])

const GENERIC_ROLE_WORDS = new Set([
  'item', 'items', 'value', 'values', 'result', 'results', 'entry', 'entries',
  'record', 'records', 'element', 'elements', 'session', 'listener', 'handler',
  'callback', 'manager', 'service', 'controller', 'processor', 'provider', 'factory',
  'adapter', 'helper', 'utility', 'tool', 'wrapper', 'component', 'form', 'page',
  'dialog', 'panel', 'menu', 'card', 'field', 'header', 'footer', 'toolbar',
  'input', 'output', 'source', 'target', 'request', 'response', 'message', 'error',
  'failure', 'event', 'action', 'control', 'model', 'view', 'state', 'status',
  'mode', 'type', 'kind', 'option', 'options', 'config', 'settings', 'context',
  'definition', 'collection', 'list', 'map', 'set', 'array', 'queue', 'stack',
  'tree', 'graph', 'store', 'cache', 'index', 'table', 'layout', 'client',
  'session', 'props', 'attrs', 'slots',
])

const NON_SEMANTIC_QUALIFIER_WORDS = new Set([
  'my', 'your', 'our', 'their', 'this', 'that', 'these', 'those', 'some', 'any',
  'other', 'another', 'new', 'old', 'first', 'second', 'last', 'main', 'default',
  'raw', 'temp', 'temporary', 'generic', 'simple', 'basic', 'common', 'shared',
  'misc', 'foo', 'bar', 'baz',
])

const VAGUE_ACTION_WORDS = new Set([
  'handle', 'process', 'manage', 'perform', 'control', 'deal', 'invoke', 'call',
])

const ACTION_WORDS = new Set([
  'upload', 'download', 'revoke', 'return', 'recheck', 'extract', 'exclude', 'combine', 'lock',
  'repair', 'expand', 'collapse', 'generate', 'prepare', 'activate', 'deactivate', 'list', 'end', 'take',
  'get', 'set', 'read', 'write', 'load', 'save', 'parse', 'validate', 'verify',
  'format', 'normalize', 'ensure', 'resolve', 'create', 'build', 'construct', 'open',
  'close', 'start', 'stop', 'mount', 'unmount', 'bind', 'unbind', 'subscribe',
  'unsubscribe', 'register', 'unregister', 'provide', 'inject', 'use', 'watch',
  'observe', 'select', 'choose', 'add', 'append', 'prepend', 'insert', 'replace',
  'remove', 'delete', 'clear', 'update', 'apply', 'reset', 'refresh', 'reload',
  'retry', 'cancel', 'abort', 'finish', 'complete', 'submit', 'commit', 'rollback',
  'restore', 'collect', 'flush', 'find', 'search', 'filter', 'sort', 'group', 'split',
  'join', 'merge', 'copy', 'move', 'count', 'compute', 'calculate', 'measure', 'clamp',
  'fit', 'scale', 'resize', 'focus', 'blur', 'navigate', 'back', 'emit', 'notify',
  'invalidate', 'accept', 'reject', 'request', 'dispatch', 'run', 'execute', 'setup',
  'initialize', 'install', 'dispose', 'connect', 'disconnect', 'expose', 'define',
  'produce', 'detect', 'probe', 'check', 'confirm', 'dismiss', 'enable', 'disable',
  'toggle', 'change', 'changed', 'saved', 'deleted', 'accepted', 'reloaded', 'created',
  'updated', 'removed', 'selected', 'failed', 'passed', 'opened', 'closed', 'mounted',
  'unmounted', 'shown', 'hidden', 'published', 'render', 'draw', 'place', 'position',
  'zoom', 'pan', 'highlight', 'scroll', 'preview', 'deduplicate', 'summarize',
  'compare', 'reconcile', 'recover', 'persist', 'discard', 'release', 'claim', 'import',
  'export', 'encode', 'decode', 'serialize', 'deserialize', 'transform', 'convert',
  'map', 'reduce', 'pick', 'omit', 'assign', 'clone', 'wait', 'listen', 'edit', 'show',
  'hide', 'remember', 'forget', 'attach', 'detach', 'wire', 'unwire', 'fetch', 'send',
  'publish', 'schedule', 'resume', 'reconnect', 'inspect', 'display', 'scan', 'visit',
  'browse', 'switch', 'wake', 'ask', 'begin', 'proceed', 'continue', 'click', 'wheel',
  'undo', 'redo', 'revalidate', 'hydrate', 'sanitize', 'evaluate', 'derive', 'infer',
  'project', 'gather', 'enrich', 'retrieve', 'lookup', 'query', 'store', 'pause', 'guard',
  'allow', 'block', 'prevent', 'round', 'ceil', 'floor', 'sum', 'average', 'partition',
  'dedupe', 'truncate', 'limit', 'duplicate', 'drag', 'paint', 'iterate', 'walk',
])

const EVENT_ACTION_WORDS = new Set([
  ...ACTION_WORDS, 'click', 'dblclick', 'focus', 'blur', 'submit', 'input', 'change',
  'request', 'refresh', 'loadMore', 'loadmore', 'verifyExport', 'verifyexport',
])

const EVENT_PARTICIPLE_WORDS = new Set([
  'changed', 'saved', 'accepted', 'deleted', 'reloaded', 'created', 'updated', 'removed',
  'selected', 'failed', 'passed', 'opened', 'closed', 'mounted', 'unmounted', 'shown',
  'hidden', 'requested', 'confirmed', 'canceled', 'cancelled', 'loaded', 'ready',
  'finished', 'submitted', 'published', 'invalidated', 'completed', 'aborted',
])

const PREDICATE_PREFIXES = new Set([
  'is', 'has', 'can', 'should', 'will', 'did', 'was', 'were', 'needs', 'allows',
  'requires', 'supports', 'must', 'may', 'contains', 'matches', 'valid', 'known',
])

const BOOLEAN_STATES = new Set([
  'ready', 'busy', 'idle', 'loading', 'saving', 'enabled', 'disabled', 'available',
  'unavailable', 'visible', 'hidden', 'open', 'closed', 'active', 'inactive',
  'selected', 'unselected', 'expanded', 'collapsed', 'checked', 'unchecked', 'failed',
  'succeeded', 'completed', 'pending', 'offline', 'online', 'mounted', 'unmounted',
  'changed', 'unchanged', 'dirty', 'clean', 'valid', 'invalid', 'required', 'optional',
  'readonly', 'editable', 'locked', 'unlocked', 'focused', 'blurred', 'hovered',
  'shown', 'present', 'missing', 'stale', 'fresh', 'paired', 'aligned', 'narrow',
  'wide', 'exact', 'reversed', 'automatic', 'manual', 'connected', 'disconnected',
  'running', 'stopped', 'full', 'empty', 'saved', 'deleted', 'confirmed',
  'unconfirmed', 'compact', 'dense', 'responsive', 'fixed', 'blocked', 'cancellable',
  'retryable', 'verifying', 'checking', 'waiting', 'blocking', 'readable', 'editable',
  'visible', 'original', 'fit',
])

const CALLBACK_ROLE_WORDS = new Set([
  'callback', 'cb', 'handler', 'listener', 'fn', 'func', 'callable', 'subscriber',
  'observer',
])

const TIME_UNIT_WORDS = new Set([
  ...vocabulary.units.seconds, ...vocabulary.units.ms, ...vocabulary.units.ns,
  'ms', 'millisecond', 'milliseconds', 's', 'sec', 'secs', 'second', 'seconds',
  'minute', 'minutes', 'min', 'mins', 'hour', 'hours', 'tick', 'ticks',
])

const DURATION_WORDS = new Set([
  'timeout', 'delay', 'interval', 'duration', 'period', 'ttl', 'deadline', 'cooldown',
  'debounce', 'throttle', 'wait', 'elapsed', 'remaining', 'latency', 'age', 'expiry',
  'expires',
])

const CAPACITY_WORDS = new Set([
  'memory', 'storage', 'capacity', 'quota', 'budget', 'allocation',
])

const BYTE_UNIT_WORDS = new Set([
  ...vocabulary.units.bytes, ...vocabulary.units.mib, ...vocabulary.units.gib,
  'byte', 'bytes', 'kb', 'kib', 'mb', 'mib', 'gb', 'gib', 'tb', 'tib',
])

const COLLECTION_TERMS = new Set([
  'list', 'map', 'set', 'array', 'collection', 'record', 'index', 'lookup', 'table',
  'tree', 'graph', 'queue', 'stack', 'dictionary', 'registry', 'store', 'cache',
  'history', 'catalog', 'metadata', 'layout', 'props', 'slots',
])

const SHORT_SPECIAL_NAMES = new Set([
  'i', 'j', 'k', 'x', 'y', 'z', 'w', 'h', 'e', 'dx', 'dy', 'cx', 'cy', 'rx', 'ry',
  'id', 'url', 'uri', 'zh', 'en',
])

const KEY_IDENTITY_WORDS = new Set([
  'key', 'id', 'uid', 'uuid', 'name', 'title', 'path', 'index', 'ordinal', 'token',
  'revision', 'generation', 'version', 'timestamp', 'counter', 'serial', 'code', 'slug',
])

const HOST_PROTOCOL_NAMES = new Set([
  'constructor', 'toString', 'valueOf', 'toJSON', 'then', 'catch', 'finally',
  'addEventListener', 'removeEventListener', 'addCustomEventListener',
  'removeCustomEventListener', 'availableStorageTarget', 'runtimeTarget', 'storageTarget',
  'registerExtension', 'getCustomWidgets', 'rootGraphOrUndefined', 'dispatchEvent',
  'execute', 'render', 'dispose', 'setup',
])

const STANDARD_PROPS = new Set([
  'modelValue', 'class', 'style', 'id', 'key', 'ref', 'slot', 'title', 'label', 'value',
  'name', 'type', 'placeholder', 'disabled', 'required', 'readonly', 'min', 'max', 'step',
  'open', 'size', 'variant', 'icon', 'alt', 'role', 'tabindex', 'autocomplete',
  'spellcheck', 'multiple', 'checked', 'selected', 'expanded', 'hidden', 'dir', 'lang',
  'for', 'form', 'href', 'src', 'target', 'rel', 'download', 'accept', 'capture',
  'pattern', 'maxlength', 'minlength', 'rows', 'cols', 'wrap', 'contenteditable',
  'draggable', 'enterkeyhint', 'inputmode', 'loading', 'dense', 'busy',
])

const DOM_EVENTS = new Set([
  'abort', 'animationcancel', 'animationend', 'animationiteration', 'animationstart',
  'auxclick', 'beforeinput', 'blur', 'cancel', 'canplay', 'canplaythrough', 'change',
  'click', 'close', 'compositionend', 'compositionstart', 'compositionupdate',
  'contextmenu', 'copy', 'cuechange', 'cut', 'dblclick', 'drag', 'dragend', 'dragenter',
  'dragleave', 'dragover', 'dragstart', 'drop', 'durationchange', 'emptied', 'ended',
  'error', 'focus', 'focusin', 'focusout', 'formdata', 'gotpointercapture', 'input',
  'invalid', 'keydown', 'keypress', 'keyup', 'load', 'loadeddata', 'loadedmetadata',
  'loadstart', 'lostpointercapture', 'mousedown', 'mouseenter', 'mouseleave',
  'mousemove', 'mouseout', 'mouseover', 'mouseup', 'paste', 'pause', 'play', 'playing',
  'pointercancel', 'pointerdown', 'pointerenter', 'pointerleave', 'pointermove',
  'pointerout', 'pointerover', 'pointerup', 'progress', 'ratechange', 'reset', 'resize',
  'scroll', 'scrollend', 'securitypolicyviolation', 'seeked', 'seeking', 'select',
  'selectionchange', 'selectstart', 'slotchange', 'stalled', 'submit', 'suspend',
  'timeupdate', 'toggle', 'touchcancel', 'touchend', 'touchmove', 'touchstart',
  'transitioncancel', 'transitionend', 'transitionrun', 'transitionstart', 'volumechange',
  'waiting', 'wheel', 'visibilitychange', 'beforeunload', 'unload', 'hashchange',
  'popstate', 'storage', 'message', 'online', 'offline',
])

const GENERIC_FILE_STEMS = new Set([
  'data', 'info', 'information', 'item', 'items', 'value', 'values', 'result', 'results',
  'object', 'thing', 'stuff', 'temp', 'tmp', 'misc', 'common', 'shared', 'helper',
  'helpers', 'util', 'utils', 'utility', 'utilities', 'service', 'manager', 'controller',
  'processor', 'handler', 'listener', 'callback', 'session', 'component', 'form', 'page',
  'dialog', 'panel', 'menu', 'card', 'field', 'props', 'options',
])

const PLACEHOLDER_TEST_TITLES = new Set([
  'test', 'tests', 'works', 'does stuff', 'todo', 'foo', 'bar', 'data', 'session',
  'item', 'value', 'result', 'handles it',
])

const GEOMETRY_HANDLE_PARTS = new Set([
  'center', 'bounds', 'point', 'edge', 'corner', 'position', 'size', 'offset',
])

export function splitIdentifier(identifier) {
  const withoutPrefix = identifier.replace(/^[#_]+/, '')
  if (!withoutPrefix)
    return []
  if (/^[A-Z0-9_]+$/.test(withoutPrefix))
    return withoutPrefix.toLowerCase().split('_').filter(Boolean)
  return withoutPrefix
    .replace(/([a-z0-9])([A-Z])/g, '$1 $2')
    .replace(/([A-Z]+)([A-Z][a-z])/g, '$1 $2')
    .replace(/[^A-Za-z0-9]+/g, ' ')
    .trim()
    .toLowerCase()
    .split(/\s+/)
    .filter(Boolean)
}

export function toCamelCaseEvent(identifier) {
  if (identifier.includes(':'))
    return identifier
  return identifier.replace(/-([a-z0-9])/gi, (_, letter) => letter.toUpperCase())
}

export function isProtocolKey(identifier) {
  return identifier.includes(':')
    || identifier.startsWith('$')
    || STANDARD_PROPS.has(identifier)
}

function isCamelCase(identifier) {
  return /^[a-z][A-Za-z0-9]*$/.test(identifier)
}

function isPascalCase(identifier) {
  return /^[A-Z][A-Za-z0-9]*$/.test(identifier)
}

function isUpperSnakeCase(identifier) {
  return /^[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)*$/.test(identifier)
}

function hasMeaningfulQualifier(tokens) {
  return tokens.some(token => !OPAQUE_QUALIFIER_WORDS.has(token) && !NON_SEMANTIC_QUALIFIER_WORDS.has(token))
}

function isPluralToken(token) {
  return token.endsWith('s') && !token.endsWith('ss') && token !== 'is'
}

function isGeometryHandleCompound(tokens, context) {
  if (tokens[0] !== 'handle' || !GEOMETRY_HANDLE_PARTS.has(tokens[1]))
    return false
  return (context.domainTokens ?? []).some(token => ['geometry', 'nodeeditor', 'editor', 'coordinates', 'handle'].includes(token))
}

function checkVagueAction(tokens, context) {
  if (!VAGUE_ACTION_WORDS.has(tokens[0]) || isGeometryHandleCompound(tokens, context))
    return false
  return true
}

function semanticWordViolation(tokens) {
  for (const token of tokens) {
    if (OPAQUE_ANYWHERE_WORDS.has(token) && !(token === 'bar' && tokens.indexOf(token) > 0))
      return 'opaque-object'
  }
  const finalToken = tokens[tokens.length - 1]
  if (tokens.length === 1 && (OPAQUE_FINAL_WORDS.has(finalToken) || GENERIC_ROLE_WORDS.has(finalToken)))
    return 'generic-name'
  if (tokens.length > 1 && GENERIC_ROLE_WORDS.has(finalToken) && !hasMeaningfulQualifier(tokens.slice(0, -1)))
    return 'generic-name'
  return null
}

function checkFunctionTokens(tokens, context) {
  if (tokens.length === 0)
    return 'missing-action'
  if (isGeometryHandleCompound(tokens, context))
    return null
  if (checkVagueAction(tokens, context))
    return 'vague-action'
  const first = tokens[0]
  if (first === 'use' || first === 'on') {
    if (tokens.length === 1)
      return 'missing-action'
    if (!hasMeaningfulQualifier(tokens.slice(1)) && !ACTION_WORDS.has(tokens[1]) && !EVENT_PARTICIPLE_WORDS.has(tokens[1]))
      return 'generic-name'
    return semanticWordViolation(tokens.slice(1))
  }
  if (PREDICATE_PREFIXES.has(first)) {
    if (tokens.length === 1)
      return 'missing-action'
    return semanticWordViolation(tokens.slice(1))
  }
  if (!ACTION_WORDS.has(first))
    return 'missing-action'
  return semanticWordViolation(tokens.slice(1))
}

function checkPredicateTokens(tokens) {
  if (PREDICATE_PREFIXES.has(tokens[0]) || BOOLEAN_STATES.has(tokens[0]) || BOOLEAN_STATES.has(tokens[tokens.length - 1]))
    return null
  if (tokens.length > 1 && /(?:able|ible|ed|ing)$/.test(tokens[tokens.length - 1]))
    return null
  return 'boolean-semantics'
}

function checkCollectionTokens(tokens, rawIdentifier) {
  const finalToken = tokens[tokens.length - 1]
  if (isPluralToken(finalToken) || COLLECTION_TERMS.has(finalToken))
    return null
  if (/^(?:by|[a-z].*By)[A-Z]/.test(rawIdentifier) || finalToken === 'children')
    return null
  return 'collection-semantics'
}

function checkNumericTokens(tokens) {
  if (tokens.some(token => DURATION_WORDS.has(token)) && !tokens.some(token => TIME_UNIT_WORDS.has(token)))
    return 'unit-missing'
  if (tokens.some(token => CAPACITY_WORDS.has(token)) && !tokens.some(token => BYTE_UNIT_WORDS.has(token)))
    return 'unit-missing'
  return null
}

export function checkIdentifierName(identifier, kind, options = {}) {
  if (!identifier || options.protocol)
    return null
  if (/^_+$/.test(identifier) || (SHORT_SPECIAL_NAMES.has(identifier) && !options.facets?.resource && !options.facets?.unit))
    return null
  const clearingName = identifier.replace(/^_+/, '')
  if (!clearingName)
    return null
  const tokens = splitIdentifier(clearingName)
  if (tokens.length === 0)
    return null
  const context = options.context ?? { domainTokens: [] }
  const facets = options.facets ?? {}
  if (tokens.some(token => /\d$/.test(token) && numericPlaceholders.has(token.replace(/\d+$/, ''))))
    return { code: 'numeric-placeholder', message: 'State the role instead of appending an ordinal to a generic name.' }
  if (opposingDirections.has(tokens.slice(0, 2).join('_')))
    return { code: 'direction-conflict', message: 'Identify which side of the transfer, comparison or update this binding represents.' }
  if (tokens.length >= 4 && tokens[0] === tokens[2] && tokens[1] === tokens[3])
    return { code: 'repeated-phrase', message: 'Remove the repeated subject and qualifier.' }
  if (fillerEndings.has(tokens.slice(-2).join('_')) || fillerEndings.has(tokens.slice(-3).join('_')))
    return { code: 'semantic-filler', message: 'Name the quantity or business role instead of appending a generic suffix.' }

  if (kind === 'typeParameter') {
    if (isPascalCase(clearingName))
      return null
    return { code: 'casing', message: 'Type parameters use PascalCase, such as T or TResult.' }
  }

  if (kind === 'class' || kind === 'type' || kind === 'component' || kind === 'enum') {
    if (!isPascalCase(clearingName))
      return { code: 'casing', message: 'Types, classes, enums, and components use PascalCase.' }
    if (tokens.length === 1 && GENERIC_ROLE_WORDS.has(tokens[0]))
      return { code: 'domainless-role', message: 'Qualify the role with its domain instead of naming only the generic role.' }
    const opaque = semanticWordViolation(tokens)
    if (opaque)
      return { code: opaque, message: 'Replace generic object words with the domain object being named.' }
    return null
  }

  if (kind === 'enumMember') {
    if (!isPascalCase(clearingName) && !isUpperSnakeCase(clearingName))
      return { code: 'casing', message: 'Enum members use PascalCase or UPPER_SNAKE_CASE.' }
    const opaque = semanticWordViolation(tokens)
    if (opaque)
      return { code: opaque, message: 'Name the enum state or value rather than a generic object.' }
    return null
  }

  const constant = options.constant === true
  if (!isCamelCase(clearingName) && !(constant && isUpperSnakeCase(clearingName)))
    return { code: 'casing', message: 'Values, functions, parameters, and members use camelCase; compile-time constants may use UPPER_SNAKE_CASE.' }

  if (facets.callback && tokens.length === 1 && CALLBACK_ROLE_WORDS.has(tokens[0]))
    return { code: 'callback-name', message: 'Name callbacks by the event or action they handle.' }

  if (facets.callback && checkVagueAction(tokens, context))
    return { code: 'vague-action', message: 'Name the domain action or event instead of a generic callback verb.' }

  if (facets.callback && tokens.length > 1 && (CALLBACK_ROLE_WORDS.has(tokens[tokens.length - 1]) || EVENT_PARTICIPLE_WORDS.has(tokens[tokens.length - 1]))) {
    const callbackViolation = semanticWordViolation(tokens)
    if (callbackViolation)
      return { code: callbackViolation, message: 'Use a concrete domain object or event in the callback name.' }
    return null
  }

  if (kind === 'function' || facets.declaredFunction) {
    const actionViolation = checkFunctionTokens(tokens, context)
    if (actionViolation) {
      const messages = {
        'vague-action': 'Name the domain action instead of handle/process/manage controls.',
        'missing-action': 'Begin function names with the action they perform or an event predicate.',
        'opaque-object': 'Replace generic object words with the domain object being handled.',
        'generic-name': 'Qualify the role with a meaningful domain object.',
      }
      return { code: actionViolation, message: messages[actionViolation] }
    }
    if (facets.predicate && ['get', 'read', 'find', 'check', 'lookup', 'load'].includes(tokens[0]))
      return { code: 'predicate-function', message: 'Boolean predicates start with is/has/can/should/valid or another explicit predicate.' }
    return null
  }

  if (facets.function) {
    const first = tokens[0]
    if (first === 'on' || first === 'use' || PREDICATE_PREFIXES.has(first) || ACTION_WORDS.has(first)) {
      const actionViolation = checkFunctionTokens(tokens, context)
      if (actionViolation) {
        const messages = {
          'vague-action': 'Name the domain action instead of handle/process/manage controls.',
          'missing-action': 'Begin function names with the action they perform or an event predicate.',
          'opaque-object': 'Replace generic object words with the domain object being handled.',
          'generic-name': 'Qualify the role with a meaningful domain object.',
        }
        return { code: actionViolation, message: messages[actionViolation] }
      }
      if (facets.predicate && !tokens.some(token => PREDICATE_PREFIXES.has(token)))
        return { code: 'predicate-function', message: 'Boolean predicates start with is/has/can/should/valid or another explicit predicate.' }
      return null
    }
  }

  const last = tokens.at(-1)
  const roles = tokens.slice(-2).join('_')
  if (vocabulary.conflictingRoles.includes(roles) && ['identity_identifier', 'identifier_identity'].includes(roles)
    && (facets.numeric || facets.nonBoolean) && !facets.collection)
    return { code: 'role-conflict', message: 'Distinguish a lookup identifier from evidence of physical identity.' }
  if (facets.boolean && vocabulary.lifecycle.includes(last) && tokens.length === 1)
    return { code: 'boolean-semantics', message: 'Identify which object has reached this lifecycle stage.' }
  if (facets.resource && !facets.resource.includes(last))
    return { code: 'resource-role', message: 'Identify the resource as ' + facets.resource.join(' or ') + '.' }
  if (facets.nonBoolean && (['is', 'has', 'can', 'should'].includes(tokens[0]) || ['busy', 'ready'].includes(last)))
    return { code: 'boolean-conflict', message: 'This value holds a non-boolean result. Name the stored object or selection.' }
  if (facets.unit && units.has(last) && units.get(last) !== facets.unit)
    return { code: 'unit-conflict', message: 'The measured unit is ' + facets.unit + '.' }
  if (facets.css && last === 'pixels' && !tokens.includes('css'))
    return { code: 'coordinate-space', message: 'Distinguish CSS viewport pixels from source image pixels.' }
  if ((facets.elements && tokens.some(word => ['pixel', 'pixels', 'bytes'].includes(word)))
      || (facets.dtype && tokens.some(word => /^(?:float|u?int)\d+$/.test(word) && word !== facets.dtype)))
    return { code: 'pixel-representation', message: 'Distinguish sample format, element count, pixels and byte length.' }
  const semanticViolation = semanticWordViolation(tokens)
  if (semanticViolation) {
    return {
      code: semanticViolation,
      message: semanticViolation === 'opaque-object'
        ? 'Replace generic data/info/payload wording with the actual domain object.'
        : 'Qualify the generic role with its domain or concrete object.',
    }
  }

  if (facets.boolean) {
    const predicateViolation = checkPredicateTokens(tokens)
    if (predicateViolation)
      return { code: predicateViolation, message: 'Booleans express a predicate or state such as isReady, canSave, visible, or busy.' }
  }

  if (facets.collection && !facets.tuple) {
    const collectionViolation = checkCollectionTokens(tokens, clearingName)
    if (collectionViolation)
      return { code: collectionViolation, message: 'Collections use a plural name or a container suffix such as List, Map, Set, or Index.' }
  }

  if (facets.numeric) {
    const unitViolation = checkNumericTokens(tokens)
    if (unitViolation)
      return { code: unitViolation, message: 'Numeric durations and byte capacities state their unit, such as Ms, Seconds, or Bytes.' }
  }

  return null
}

export function checkEventName(rawName) {
  if (!rawName || isProtocolKey(rawName) || rawName.startsWith('update:') || rawName.includes('.'))
    return null
  const normalizedName = toCamelCaseEvent(rawName)
  const normalizedLower = normalizedName.toLowerCase()
  if (DOM_EVENTS.has(normalizedLower))
    return null
  const tokens = splitIdentifier(normalizedName)
  if (tokens.length === 0)
    return null
  if (checkVagueAction(tokens, { domainTokens: [] }))
    return { code: 'vague-action', message: 'Emit an event named for the domain change or user action, not handle/process.' }
  const opaque = semanticWordViolation(tokens)
  if (opaque)
    return { code: opaque, message: 'Use a concrete event or action name instead of a generic object.' }
  const first = tokens[0]
  const finalToken = tokens[tokens.length - 1]
  if (EVENT_ACTION_WORDS.has(first) || EVENT_ACTION_WORDS.has(normalizedLower) || EVENT_PARTICIPLE_WORDS.has(finalToken) || PREDICATE_PREFIXES.has(first))
    return null
  return { code: 'event-semantics', message: 'Custom events describe a domain action or completed change, such as assetSaved or openEditor.' }
}

export function checkPropName(identifier, facets = {}) {
  if (!identifier || STANDARD_PROPS.has(identifier) || isProtocolKey(identifier))
    return null
  return checkIdentifierName(identifier, 'prop', { facets })
}

export function checkMountKeyName(identifier) {
  if (!identifier)
    return null
  const tokens = splitIdentifier(identifier)
  const finalToken = tokens[tokens.length - 1]
  if (KEY_IDENTITY_WORDS.has(finalToken))
    return null
  return { code: 'mount-key-semantics', message: 'Vue mount keys use a stable identity such as Id, Key, Name, Path, or Revision.' }
}

export function checkTestTitle(title) {
  const trimmedTitle = title.trim()
  if (!trimmedTitle)
    return { code: 'test-title', message: 'Test titles describe the behavior and expected result in English.' }
  if (/[^\x20-\x7E]/.test(trimmedTitle) || !/[A-Za-z]/.test(trimmedTitle))
    return { code: 'test-language', message: 'Test titles and script descriptions use English.' }
  const simplified = trimmedTitle.toLowerCase().replace(/[^a-z0-9\s]/g, ' ').replace(/\s+/g, ' ').trim()
  if (PLACEHOLDER_TEST_TITLES.has(simplified))
    return { code: 'test-title', message: 'Replace placeholder test titles with the concrete behavior and expected result.' }
  return null
}

export function checkFileName(relativePath) {
  const segments = relativePath.split('/')
  const basename = segments[segments.length - 1]
  if (basename === 'frontend-entry.ts' || basename === 'env.d.ts' || basename === 'main.ts')
    return null
  if (/\.config\.(?:mts|cts|ts|js|mjs|cjs)$/.test(basename))
    return null

  const extension = basename.slice(basename.lastIndexOf('.') + 1)
  let stem = basename.slice(0, basename.lastIndexOf('.'))
  const isVueComponent = extension === 'vue'
  if (!isVueComponent) {
    stem = stem.replace(/(?:\.browser)?\.dom\.test$|(?:\.browser)?\.(?:test|bench)$|\.spec$/, '')
    if (stem === 'index' || stem === 'types')
      return null
  }

  const tokens = splitIdentifier(stem)
  if (isVueComponent) {
    if (!isPascalCase(stem))
      return { code: 'file-name', message: 'Vue component files use PascalCase domain names.' }
    if (tokens.length === 1 && (GENERIC_ROLE_WORDS.has(tokens[0]) || OPAQUE_FINAL_WORDS.has(tokens[0])))
      return { code: 'file-name', message: 'Component filenames include their domain and role, not only a generic role.' }
    if (OPAQUE_ANYWHERE_WORDS.has(tokens.at(-1)) && !(tokens.at(-1) === 'bar' && tokens.length > 1))
      return { code: 'file-name', message: 'Component filenames name the concrete domain object.' }
    return null
  }

  if (!isCamelCase(stem))
    return { code: 'file-name', message: 'TypeScript files use camelCase domain names.' }
  if (GENERIC_FILE_STEMS.has(tokens[0]) && tokens.length === 1)
    return { code: 'file-name', message: 'Replace generic filenames such as data, utils, or session with the domain responsibility.' }
  if (tokens.length === 1 && GENERIC_ROLE_WORDS.has(tokens[0]))
    return { code: 'file-name', message: 'File names include the domain object or responsibility.' }
  if (OPAQUE_ANYWHERE_WORDS.has(tokens[tokens.length - 1]))
    return { code: 'file-name', message: 'File names use the concrete domain object instead of data/info/payload.' }
  return null
}

export function formatNamingMessage(code, symbol, scope, explanation) {
  return `[naming/${code}] ${JSON.stringify(symbol)} @ ${JSON.stringify(scope)}: ${explanation}`
}

export function parseNamingMessage(message) {
  const match = /^\[naming\/([^\]]+)\] ("(?:\\.|[^"\\])*") @ ("(?:\\.|[^"\\])*"): /.exec(message)
  if (!match)
    return null
  return {
    code: match[1],
    symbol: JSON.parse(match[2]),
    scope: JSON.parse(match[3]),
  }
}

export function createNamingFingerprint(code, symbol, scope) {
  return `${NAMING_RULE_ID}|${code}|${JSON.stringify(scope)}|${JSON.stringify(symbol)}`
}

export function checkCallbackParameterName(identifier) {
  if (!identifier || SHORT_SPECIAL_NAMES.has(identifier))
    return null
  const tokens = splitIdentifier(identifier)
  if (tokens.length === 1 && CALLBACK_ROLE_WORDS.has(tokens[0]))
    return { code: 'callback-name', message: 'Name callbacks by the event or action they handle.' }
  return null
}

export function isHostProtocolName(identifier) {
  return HOST_PROTOCOL_NAMES.has(identifier)
}

export function isStandardProp(identifier) {
  return STANDARD_PROPS.has(identifier)
}

export function isDomEvent(identifier) {
  return DOM_EVENTS.has(identifier.toLowerCase())
}
