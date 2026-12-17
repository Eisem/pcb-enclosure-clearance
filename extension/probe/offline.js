// Application-side transport for the packaged viewer. No loopback service.
let geometryWorker
const asset=async name=>{
  const file=await eda.sys_FileSystem.getExtensionFile('assets/'+name)
  if(!file) throw Error('缺少内置文件 '+name)
  return file
}
async function compute(path,body){
  let bytes
  if(!geometryWorker){
    bytes=await (await asset('occt.wasm')).arrayBuffer()
    const url=URL.createObjectURL(new Blob([workerSource],{type:'text/javascript'}))
    try {geometryWorker=new Worker(url)}
    finally {URL.revokeObjectURL(url)}
  }
  return new Promise((resolve,reject)=>{
    const stop=message=>{
      clearTimeout(timer)
      geometryWorker.terminate()
      geometryWorker=null
      reject(Error(message+'，请重新导入。'))
    }
    const timer=setTimeout(()=>stop('计算超时'),90000)
    geometryWorker.onerror=e=>stop(e.message||'计算线程异常')
    geometryWorker.onmessage=({data})=>{
      clearTimeout(timer)
      if(data.error) reject(Error(data.error))
      else resolve(data.value)
    }
    geometryWorker.postMessage({path,body,bytes},bytes?[bytes]:[])
  })
}
window.addEventListener('pagehide',()=>{geometryWorker?.terminate();geometryWorker=null})
async function confirmSnapshot(snapshot,ref) {
  const current=await readSelection()
  const matches=board=>board.components.filter(c=>c.designator===ref)
  const before=matches(snapshot), after=matches(current)
  if(current.pcbId!==snapshot.pcbId || current.component.primitiveId!==snapshot.component.primitiveId ||
     before.length!==1 || after.length!==1 ||
     ['primitiveId','layer','rotationDeg','xMil','yMil'].some(k=>before[0][k]!==after[0][k]))
    throw Error('选择或器件布局已变化，请重新打开检查窗口。')
}
window.clearanceBridge.local=async function(path,body) {
  if(path==='/load'){
    this.live=!body.example
    if(this.live){
      const components=this.snapshot.components.map(c=>({ref:c.designator,angle:c.rotationDeg,
        layer:c.layer,x:c.xMil*.0254,y:c.yMil*.0254,footprint:c.supplierId||''}))
      const files=body.files.slice(1).map(f=>({name:f.name,base64:f.data}))
      body={files,components,options:body.options}
    } else {
      const names=['housing-v1.step']
      if(body.example==='rib') names.push('j2-rib.step')
      const files=await Promise.all(names.map(async name=>({name,base64:(await fileData(await asset(name))).data})))
      const options=JSON.parse(await (await asset('alignment.json')).text())
      options.rules=JSON.parse(await (await asset('rules.json')).text()).checks.filter(r=>r.designator==='J2')
      body={files,options,components:[{ref:'J2',x:71.12,y:25.4,angle:0,layer:1}]}
    }
  }
  const ref=body.rule?.designator||this.ref
  if(this.live) await confirmSnapshot(this.snapshot,ref)
  const value=await compute(path,body)
  if(this.live) await confirmSnapshot(this.snapshot,ref)
  return value
}
