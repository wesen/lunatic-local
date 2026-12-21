// Parse a restricted TypeScript surface. Never evaluate the input file.
import { readFileSync } from 'node:fs'
import { pathToFileURL } from 'node:url'
import ts from 'typescript'
import { tk } from '../compiler-toolkit/packages/toolkit/src/index.ts'

export const fields = JSON.parse(readFileSync(new URL('../../crates/inference-programs/schema.json', import.meta.url)))
// Each CTK operation lowers to an emitter. A branch patches forward addresses
// only after its two children have emitted their bodies.
const ir = tk.ir('inference-program').use(tk.frag.cfg, tk.frag.ssa)
const attrs = { line: 'num', key: 'str' }
for (const [kind, args] of Object.entries({ read:0, edit:2, binary:2, sum:2, histogram:2, emit:1, remember:1, trigger:0, eventValue:2, pick:0, store:1, seq:2, branch:3, empty:0 })) {
  ir.op(kind, { args, attrs, eval: (operands, {line, key}) => ctx => {
    const run = i => operands[i](ctx)
    const emit = op => {
      if (ctx.code.length >= 256) throw Error('line ' + line + ': instruction budget exceeded')
      ctx.code.push({line, op})
    }
    const result = (op, ...args) => {
      const reg = ctx.next++
      if (reg >= 32) throw Error('line ' + line + ': register budget exceeded')
      emit({[op]:[reg,...args]})
      return reg
    }
    switch (kind) {
      case 'empty': return
      case 'read': return result(...JSON.parse(key))
      case 'binary': return result('binary', key, run(0), run(1))
      case 'trigger': emit({trigger:key});return
      case 'remember':
      case 'emit': {
        const args=[]
        const prev=ctx.args
        ctx.args=args
        run(0)
        ctx.args=prev
        emit({[kind]:args})
        return
      }
      case 'eventValue': run(0); ctx.args.push(run(1)); return
      case 'histogram': emit({histogram:[key,run(0),run(1)]});return
      case 'sum': emit({add:[key,run(0),run(1)]}); return
      case 'edit': emit({edit:[key,run(0),run(1)]});return
      case 'pick': emit({pick:key});return
      case 'store': emit({store:[key,run(0)]}); return
      case 'seq': run(0); ctx.next = 0; run(1); return
      case 'branch': {
        const skip = [run(0),0]
        emit({jump_false:skip})
        ctx.next = 0
        run(1)
        const end = {jump:0}
        emit(end)
        skip[1] = ctx.code.length
        ctx.next = 0
        run(2)
        end.jump = ctx.code.length
      }
    }
  }})
}

export function compile(source, name='input.ts') {
  const file = ts.createSourceFile(name,source,ts.ScriptTarget.Latest,true,ts.ScriptKind.TS)
  const line = n => 1 + file.getLineAndCharacterOfPosition(n.getStart(file)).line
  const fail = (n,msg) => { throw Error(name + ':' + line(n) + ': ' + msg) }
  if (file.parseDiagnostics.length) fail(file, 'invalid TypeScript syntax')
  const start = file.statements.findIndex(s => !ts.isVariableStatement(s))
  if (start < 0) fail(file, 'expected on(hook, handler)')
  const statements = file.statements.slice(0,start)
  const handlers = file.statements.slice(start).map(stmt => handler(stmt, statements, file, line, fail))
  if (new Set(handlers.map(h => h.hook)).size !== handlers.length) fail(file,'duplicate hook')
  return handlers.length===1 ? handlers[0] : {version:2,handlers}
}

function handler(last, statements, file, line, fail) {
  const vars = new Map()
  const call = last && ts.isExpressionStatement(last) && last.expression
  if (!call || !ts.isCallExpression(call) || !['on','shadow'].includes(call.expression.getText()) ||
      call.arguments.length !== 2 || !ts.isStringLiteral(call.arguments[0])) fail(file,'expected on(hook, handler)')
  const hook = call.arguments[0].text
  if (hook === 'transform_logit' || hook === 'logits') fail(call,hook + ' requires typed inference source')
  if (!Object.hasOwn(fields,hook)) fail(call,'unknown hook')
  const fn = call.arguments[1]
  if (!ts.isArrowFunction(fn) || fn.parameters.length !== 1 || !ts.isIdentifier(fn.parameters[0].name)) fail(fn,'expected one event parameter')
  const param = fn.parameters[0].name.text
  for (const stmt of statements) {
    if (!ts.isVariableStatement(stmt) || !(stmt.declarationList.flags & ts.NodeFlags.Const) ||
        stmt.declarationList.declarations.length !== 1) fail(stmt,'expected const declaration')
    const {name,initializer:init} = stmt.declarationList.declarations[0]
    if (!ts.isIdentifier(name) || vars.has(name.text) || name.text===param || !init ||
        !ts.isCallExpression(init) || !init.arguments.length || !init.arguments.every(ts.isStringLiteral))
      fail(stmt,'invalid map declaration')
    const kind = init.expression.getText()
    if (!['counterMap','counter','state','histogramMap'].includes(kind)) fail(init,'unknown map type')
    vars.set(name.text,{kind,key:init.arguments[0].text})
  }
  return compileHandler(hook, call.expression.getText()==='shadow', b => {
    const make=(kind,n,key,...children)=>b[kind](...children,line(n),key)
    const load=(n,...args)=>make('read',n,JSON.stringify(args))
    function expr(n) {
      if (ts.isParenthesizedExpression(n)) return expr(n.expression)
      if (ts.isPrefixUnaryExpression(n) && n.operator===ts.SyntaxKind.MinusToken)
        return make('binary',n,'-',load(n,'const',0),expr(n.operand))
      if (ts.isNumericLiteral(n)) return load(n,'const',Number(n.text))
      if (ts.isIdentifier(n) && vars.get(n.text)?.kind==='state') return load(n,'load',vars.get(n.text).key)
      if (ts.isPropertyAccessExpression(n) && n.expression.getText()===param) {
        if (!fields[hook].includes(n.name.text)) fail(n,hook+' has no field '+n.name.text)
        return load(n,'field',n.name.text)
      }
      if (ts.isCallExpression(n) && n.expression.getText()===param+'.has' && n.arguments.length===1 && hook==='select_verify_width') {
        return make('binary',n,'>=',load(n,'field','available'),expr(n.arguments[0]))
      }
      if (ts.isBinaryExpression(n)) {
        const op = n.operatorToken.getText()
        if (!['+','-','*','<','>','<=','>=','==','!='].includes(op)) fail(n,'unsupported operator')
        return make('binary',n,op,expr(n.left),expr(n.right))
      }
      fail(n,'unsupported expression')
    }
    function stmt(n) {
      const empty=()=>make('empty',n,'')
      if (ts.isBlock(n)) return n.statements.reduce((a,c)=>make('seq',c,'',a,stmt(c)),empty())
      if (ts.isIfStatement(n)) return make('branch',n,'',expr(n.expression),stmt(n.thenStatement),n.elseStatement?stmt(n.elseStatement):empty())
      if (ts.isExpressionStatement(n)) return stmt(n.expression)
      if (ts.isReturnStatement(n) && n.expression) {
        const e=n.expression
        if (ts.isCallExpression(e) && e.expression.getText()===param+'.native' && !e.arguments.length) return make('pick',n,'native')
        if (ts.isCallExpression(e) && e.expression.getText()===param+'.pick' && e.arguments.length===1 &&
            (ts.isStringLiteral(e.arguments[0])||ts.isNumericLiteral(e.arguments[0]))) return make('pick',n,e.arguments[0].text)
        fail(n,'expected pick(action) or native()')
      }
      if (ts.isBinaryExpression(n) && n.operatorToken.getText()==='=') {
        const state=vars.get(n.left.getText())
        if (state?.kind==='state') return make('store',n,state.key,expr(n.right))
      }
      if ((hook==='before_sample' || hook==='before_route') && ts.isCallExpression(n) && ts.isPropertyAccessExpression(n.expression) && n.expression.expression.getText()===param) {
        const op=n.expression.name.text, args=n.arguments
        if ((op==='bias' || (hook==='before_route' && op==='rank_scale')) && args.length===2)
          return make('edit',n,op,expr(args[0]),expr(args[1]))
        if (hook==='before_route') fail(n,'expected bias(expert, delta) or rank_scale(expert, gain)')
        if (['mask','temperature','min_p','top_k','top_p'].includes(op) && args.length===1)
          return make('edit',n,op,expr(args[0]),load(n,'const',0))
        if (['square','fuse'].includes(op) && !args.length) return make('edit',n,op,load(n,'const',0),load(n,'const',0))
        fail(n,'unknown sampling transform')
      }
      if (ts.isCallExpression(n) && hook==='round_end' && n.expression.getText()==='trigger') {
        if (n.arguments.length!==1 || !ts.isStringLiteral(n.arguments[0])) fail(n,'expected trigger(reason literal)')
        return make('trigger',n,n.arguments[0].text)
      }
      if (ts.isCallExpression(n) && (n.expression.getText()==='emit' ||
          (n.expression.getText()==='remember' && hook==='round_end'))) {
        return make(n.expression.getText(),n,'',n.arguments.reduce((a,v)=>make('eventValue',n,'',a,expr(v)),empty()))
      }
      if (ts.isCallExpression(n) && ts.isPropertyAccessExpression(n.expression) && n.arguments.length===1) {
        const target=n.expression.expression
        const indexed=ts.isElementAccessExpression(target)
        const map=vars.get((indexed?target.expression:target).getText())
        if (indexed && map?.kind==='histogramMap' && n.expression.name.text==='observe')
          return make('histogram',n,map.key,expr(target.argumentExpression),expr(n.arguments[0]))
        if (map?.kind===(indexed?'counterMap':'counter') && n.expression.name.text==='add')
          return make('sum',n,map.key,indexed?expr(target.argumentExpression):load(target,'const',0),expr(n.arguments[0]))
      }
      fail(n,'unsupported statement')
    }
    return stmt(fn.body)
  })
}

// Both source languages build the same CTK operations and verified bytecode.
export function compileHandler(hook, shadow, build) {
  const mod=ir.module()
  mod.fn('program', [], b => b.ret(build(b)))
  mod.apply(tk.std.verifySSA)
  const ctx = {code:[],next:0}
  mod.run('program',[])(ctx)
  return {version:1,hook,shadow,code:ctx.code}
}
if (process.argv[1] && import.meta.url===pathToFileURL(process.argv[1]).href) {
  const name=process.argv[2]
  console.log(JSON.stringify(compile(readFileSync(name,'utf8'),name)))
}
