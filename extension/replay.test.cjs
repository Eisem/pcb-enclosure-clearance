const assert = require('node:assert/strict')
const fs = require('node:fs')
const vm = require('node:vm')

async function test() {
  const original = {pcbId:'board', primitiveId:'p2', designator:'J2',
    xMil:100, yMil:200, rotationDeg:0, layer:1}
  let current = original, input, displayed = 0
  const noop = () => {}
  const element = () => ({after:noop, append:noop, parentElement:{before:noop}})
  const context = {
    window:{}, File, $:element, layers:[], status:noop, task:fn=>fn(),
    document:{createElement:tag=>tag==='input' ? (input=element()) : element()},
    view:{load:noop, mark:noop}, displayResult:()=>displayed++,
    readSelection:async()=>({component:current, components:[current], pcbId:current.pcbId})
  }
  vm.runInNewContext(fs.readFileSync(__dirname+'/frame.js','utf8'),context)
  await context.window.clearanceBridge.connect()
  const report = {format:'clearance-scene-v1', selection:original, scene:{},
    sources:[], rule:{designator:'J2'}, result:{check:{designator:'J2'}}}
  input.files=[{text:async()=>JSON.stringify(report)}]
  for(const change of [{xMil:101},{primitiveId:'other'},{pcbId:'other'},{layer:2},{rotationDeg:90}]) {
    current={...original,...change}
    await assert.rejects(input.onchange(),/选中接口或布局已改变/)
  }
  assert.equal(displayed,0)
  current=original
  await input.onchange()
  assert.equal(displayed,1)
}

test().catch(error=>{ console.error(error); process.exitCode=1 })
