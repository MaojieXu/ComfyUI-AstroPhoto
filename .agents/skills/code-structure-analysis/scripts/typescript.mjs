/** @file Extract web syntax as data without evaluating workspace modules. */
import fs from 'node:fs'
import { createHash } from 'node:crypto'
import path from 'node:path'
import { createRequire } from 'node:module'

const require = createRequire(path.resolve('src/frontend/package.json'))
const ts = require('typescript')
const { parse } = require('vue/compiler-sfc')
const files = JSON.parse(fs.readFileSync(0, 'utf8'))
const output = {}
const sources = new Map()
const controls = new Set(['IfStatement','ForStatement','ForOfStatement','ForInStatement',
  'WhileStatement','DoStatement','TryStatement','SwitchStatement','ConditionalExpression'].map(k => ts.SyntaxKind[k]))
const config = ts.readConfigFile('src/frontend/tsconfig.json', ts.sys.readFile)
const options = ts.convertCompilerOptionsFromJson(config.config.compilerOptions, path.resolve('src/frontend')).options
Object.assign(options, {allowJs:true, noLib:true, types:[], baseUrl:path.resolve('src/frontend')})
/** Preserve offsets while parsing Vue script and template references separately. */
function prepare(file, raw) {
  const row = output[file] = {functions:[], top:[], classes:[], class_count:0, import_lines:0, comment_lines:0, docstring_lines:0}
  row.file_doc = raw.match(/^\s*(?:\/\*\*|<!--)\s*(?:\*\s*)?@file(?:overview)?\s+([^\r\n]*?)(?:\s*\*\/|\s*-->|\r?\n|$)/)?.[1]?.trim() || null
  let source = raw
  if (file.endsWith('.vue')) {
    const {descriptor:d, errors} = parse(raw, {filename:file})
    if (errors.length) throw new Error(errors.map(e=>e.message).join(', '))
    row.blocks = {}
    row.block_digests = {}
    source = raw.replace(/[^\r\n]/g, ' ')
    for (const b of [d.template,d.script,d.scriptSetup,...d.styles].filter(Boolean)) {
      row.blocks[b.type] = (row.blocks[b.type] || 0) + b.loc.end.line - b.loc.start.line + 1
      row.block_digests[b.type] = createHash('sha256').update(row.block_digests[b.type] || '').update(b.content).digest('hex')
      if (b.type === 'script') {
        source = source.slice(0,b.loc.start.offset) + b.content + source.slice(b.loc.end.offset)
      }
    }
    /** Capture event references which have no TypeScript call expression. */
    function template(node) {
      for (const p of node.props || []) {
        if (p.exp?.content) {
          const expr=p.exp.content.trim()
          const names=p.name==='on' && /^[\w$]+$/.test(expr) ? [expr] :
            Array.from(expr.matchAll(/(?<![\w$.])([a-zA-Z_$][\w$]*)\s*\(/g),m=>m[1])
          for (const name of names) row.top.push({name,line:p.exp.loc.start.line,kind:'unresolved',template:true})
        }
      }
      for (const child of node.children || []) template(child)
    }
    if (d.template?.ast) template(d.template.ast)
  }
  const abs = path.resolve(file + (file.endsWith('.vue') ? '.ts' : ''))
  sources.set(abs,{file,row,source})
}
for (const [file,raw] of Object.entries(files)) {
  try { prepare(file,raw) } catch(e) {output[file]={error:e.message}}
}
const host = ts.createCompilerHost(options)
host.fileExists = f => sources.has(path.resolve(f))
host.readFile = f => sources.get(path.resolve(f))?.source
host.getSourceFile = (f,version) => {
  const source = host.readFile(f)
  if (source !== undefined) return ts.createSourceFile(f,source,version,true)
}
const program = ts.createProgram([...sources.keys()],options,host)
const checker = program.getTypeChecker()
const ids = new Map()
const pending = []
/** Read the first documentation line attached to this declaration. */
function documentation(node) {
  const comment = ts.getJSDocCommentsAndTags(node).find(ts.isJSDoc)?.comment
  return ts.getTextOfJSDocComment(comment)?.trim().split(/\r?\n/)[0] || null
}
/** Identify test grouping callbacks without exempting individual test bodies. */
function suite(node) {
  if (!ts.isCallExpression(node.parent)) return false
  let target = node.parent.expression
  if (ts.isCallExpression(target)) target = target.expression
  while (ts.isPropertyAccessExpression(target)) target = target.expression
  return ts.isIdentifier(target) && ['describe', 'suite'].includes(target.text)
}
/** Describe statement ranges and exemptions for the Python budget checker. */
function describe(node,line,sf) {
  const doc = documentation(node)
  const body = ts.isBlock(node.body) ? node.body.statements : [node.body]
  const blocks = body.map(item => [ts.SyntaxKind[item.kind], line(item.getStart(sf)), line(item.end-1)])
  const getter = ts.isGetAccessorDeclaration(node) && body.length === 1 && ts.isReturnStatement(body[0])
  return {doc, blocks, getter, suite:suite(node)}
}
/** Track owners and build symbol links before resolving cross-file references. */
function analyze(sf, file, row) {
  /** Convert parser offsets to one-based lines. */
  const line = i => sf.getLineAndCharacterOfPosition(i).line + 1
  /** Align TS UTF-16 source offsets with Python's UTF-8 byte columns. */
  const column = i => Buffer.byteLength(files[file].slice(sf.text.lastIndexOf('\n', i-1)+1,i))
  const comments = new Set()
  const imports = new Set()
  /** Collect function-local control depth and bind each call to its lexical owner. */
  function inspect(node,scope='',fn=null,depth=0) {
    const start = line(node.getStart(sf)), end = line(Math.max(node.end-1,0))
    for (const c of ts.getLeadingCommentRanges(sf.text,node.pos) || []) {
      if (!sf.text.slice(sf.text.lastIndexOf('\n',c.pos-1)+1,c.pos).trim()) {
        for (let i=line(c.pos);i<=line(c.end-1);i++) comments.add(i)
      }
    }
    if (ts.isImportDeclaration(node)) for(let i=start;i<=end;i++) imports.add(i)
    if (ts.isClassLike(node)) {
      row.class_count++
      scope += (node.name?.getText(sf) || '<class>')+'.'
      row.classes.push({name:scope.slice(0,-1), start, end, start_col:column(node.getStart(sf)), end_col:column(node.end), doc:documentation(node)})
    }
    if (ts.isFunctionLike(node) && node.body) {
      const label = node.name?.getText(sf) || (ts.isConstructorDeclaration(node)?'constructor':node.parent.name?.getText(sf)) || '<callback@'+start+'_'+node.pos+'>'
      const name = scope+label
      let begin=node.getStart(sf)
      if (ts.isVariableDeclaration(node.parent) && node.parent.parent.declarations?.length===1) {
        const decl = node.parent.parent.parent
        if (ts.isVariableStatement(decl) && line(decl.getStart(sf))===start) begin=decl.getStart(sf)
      }
      fn = {id:file+':'+start+':'+node.getStart(sf)+':'+name,name,start,end,start_col:column(begin),end_col:column(node.end),
        parent:fn?.id || null,anonymous:label.startsWith('<callback@'),params:node.parameters.length,depth:0,calls:[],...describe(node,line,sf)}
      row.functions.push(fn)
      ids.set(node,fn.id)
      if (node.parent.initializer===node) ids.set(node.parent,fn.id)
      scope=name+'.'
      depth=0
    }
    if (controls.has(node.kind)) depth++
    if (fn) fn.depth=Math.max(fn.depth,depth)
    if (ts.isCallExpression(node) || ts.isNewExpression(node)) {
      const expr=node.expression
      const call={name:expr.getText(sf).slice(0,96),line:start,kind:'unresolved'}
      ;(fn?.calls || row.top).push(call)
      let sym=checker.getSymbolAtLocation(expr)
      if (sym && (sym.flags & ts.SymbolFlags.Alias)) {
        const origin=sym.declarations?.[0]?.parent?.parent?.parent?.moduleSpecifier?.text
        if (origin && !origin.startsWith('.') && !origin.startsWith('@/')) call.kind='external'
        sym=checker.getAliasedSymbol(sym)
      }
      pending.push([call,sym?.valueDeclaration,expr])
    }
    ts.forEachChild(node,child=>inspect(child,scope,fn,depth))
  }
  inspect(sf)
  const lines=files[file].split('\n')
  row.comment_lines=[...comments].filter(i=>lines[i-1]?.trim()).length
  row.import_lines=imports.size
  for (const c of row.top) {
    if (!c.template) continue
    const hits=row.functions.filter(f=>f.name===c.name)
    if(hits.length===1) Object.assign(c,{target:hits[0].id,kind:'project'})
  }
}
for (const [abs,{file,row}] of sources) {
  const sf=program.getSourceFile(abs)
  if (sf.parseDiagnostics.length) output[file]={error:String(sf.parseDiagnostics[0].messageText)}
  else analyze(sf,file,row)
}
for (const [c,decl,expr] of pending) {
  const target=ids.get(decl) || ids.get(expr)
  if (target) Object.assign(c,{target,kind:'project'})
}
process.stdout.write(JSON.stringify(output))
