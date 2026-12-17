// Use the actual packaged kernel and API, with a snapshot-backed PCB host.
const fs=require('node:fs')
const vm=require('node:vm')
const path=require('node:path')
const assert=require('node:assert/strict')
const root=path.resolve(__dirname,'../..')
const read=name=>fs.readFileSync(path.join(root,name))
const json=name=>JSON.parse(read(name))
const api={}
let board,loads=0
const eda={
  sys_ExternalApi:{register(ns,name,fn){assert.equal(ns,'clearance');api[name]=fn}},
  sys_FileSystem:{getExtensionFile(name){
    if(name==='assets/occt.wasm') loads++
    return new Blob([fs.readFileSync(name)])
  }},
  dmt_SelectControl:{getCurrentDocumentInfo:()=>({uuid:board.pcbId,tabId:'test',documentType:3})},
  pcb_PrimitiveComponent:{getAll:()=>board.components.map(c=>({
    getState_Designator:()=>c.designator,getState_PrimitiveId:()=>c.primitiveId,
    getState_X:()=>c.xMil,getState_Y:()=>c.yMil,getState_Rotation:()=>c.rotationDeg,
    getState_Layer:()=>c.layer
  }))}
}
const context=vm.createContext({eda,Blob,TextEncoder,TextDecoder,atob,performance,crypto,console},
  {codeGeneration:{strings:false,wasm:true}})
vm.runInContext(fs.readFileSync('dist/index.js','utf8'),context)
const file=name=>({name,base64:read('step-demo/'+name).toString('base64')})
const alignment=json('step-demo/alignment.json')
const rules=json('step-demo/rules.json').checks
const expected=json('step-demo/report.json').cases
async function verify(){
  assert.equal((await api.capabilities()).step,true)
  for(const [name,reference] of Object.entries(expected)){
    board=json(name==='pcb-only'?'side-demo/blocked.json':'side-demo/before.json').value
    const files=[file(name==='shell-only'?'housing-v2.step':'housing-v1.step')]
    for(const rule of rules){
      const result=await api.check({alignment,files,rule})
      assert.ok(result.ok,JSON.stringify(result))
      const target=reference.checks[rule.id], actual=result.check
      assert.equal(actual.designator,target.designator)
      assert.equal(actual.direction,target.direction)
      assert.equal(actual.solidCount,reference.solidCount)
      assert.equal(actual.status,target.status)
      assert.equal(actual.blockedOnlyInTransit,target.blockedOnlyInTransit)
      for(const field of ['pathCollisions','entryCollisions','seatedCollisions']){
        const hits=JSON.parse(JSON.stringify(actual[field]))
        for(const hit of hits) hit.solid=hit.solid.replace(/^1 · /,'')
        assert.deepEqual(hits,target[field])
      }
    }
  }
  board=json('side-demo/before.json').value
  const request={rule:rules[1],alignment,files:[file('housing-v1.step'),file('j2-rib.step')]}
  const pending=api.check(request)
  assert.equal((await api.check(request)).error.code,'BUSY')
  const {check}=await pending
  assert.equal(check.pathCollisions[0].overlapVolumeMm3,13.6)
  assert.equal(check.blockedOnlyInTransit,true)
  assert.equal(loads,1)
  for(const withdrawalMm of [0,-1,NaN]){
    const rule={...request.rule,withdrawalMm}
    assert.equal((await api.check({...request,rule})).error.code,'INVALID_INPUT')
  }
  const broken=structuredClone(alignment)
  broken.datumPairs[3].pcbMm[0]++
  assert.equal((await api.check({...request,alignment:broken})).error.code,'INVALID_INPUT')
  const bad=await api.check({...request,files:[{name:'bad.step',base64:'YmFk'}]})
  assert.equal(bad.error.code,'GEOMETRY_FAILED')
  assert.equal((await api.check(request)).check.status,'blocked')
}
verify().catch(error=>{console.error(error);process.exitCode=1})
