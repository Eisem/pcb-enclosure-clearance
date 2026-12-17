const fs=require('node:fs')
const vm=require('node:vm')
const assert=require('node:assert/strict')
const external={clearance:{}}
let doc={uuid:'test',tabId:'tab',documentType:3}
const j2={getState_Designator:()=> 'J2',getState_PrimitiveId:()=> 'p',
  getState_X:()=>2800,getState_Y:()=>1000,getState_Layer:()=>1,getState_Rotation:()=>0}
let items=[j2], ids=[]
const eda={
  sys_Help:{help:()=>({clearance:{methods:Object.keys(external.clearance)}})},
  sys_ExternalApi:{register(ns,name,fn,help){
    assert.ok(help.title)
    assert.equal(external[ns][name],undefined)
    external[ns][name]=fn
  }},
  sys_FileSystem:{getExtensionFile:path=>new Blob([fs.readFileSync(path)])},
  dmt_SelectControl:{getCurrentDocumentInfo:()=>doc},
  pcb_PrimitiveComponent:{getAll:()=>items},
  pcb_SelectControl:{getAllSelectedPrimitives_PrimitiveId:()=>ids}
}
async function test(){
  const ctx=vm.createContext({eda,external,__CLI__:{args:{designator:'J2',pcbId:'test'}}})
  vm.runInContext(fs.readFileSync('dist/index.js','utf8'),ctx)
  ctx.edaEsbuildExportName.activate()
  const verify=fs.readFileSync(__dirname+'/verify.js','utf8')
  const result=await vm.runInContext('(async()=>{'+verify+'})()',ctx)
  assert.equal(result.capabilities.runtime.value,42)
  assert.equal(result.capabilities.step,false)
  assert.equal(result.inspection.component.xMm.toFixed(3),'71.120')
  assert.equal(result.inspection.component.yMm.toFixed(3),'25.400')
  const {inspect}=external.clearance
  assert.equal((await inspect()).error.code,'NO_SELECTION')
  assert.equal((await inspect({pcbId:'other'})).error.code,'PCB_MISMATCH')
  assert.equal((await inspect({designator:'J9'})).error.code,'NOT_FOUND')
  assert.equal((await inspect({designator:''})).error.code,'INVALID_ARGUMENT')
  ids=['p']
  assert.equal((await inspect()).component.designator,'J2')
  items=[j2,j2]
  assert.equal((await inspect()).error.code,'AMBIGUOUS')
  doc=null
  assert.equal((await inspect()).error.code,'NO_PCB')
  new vm.Script(fs.readFileSync('iframe/index.html','utf8').split('<script>')[1].split('</script>')[0])
}
test().catch(e=>{console.error(e);process.exitCode=1})
