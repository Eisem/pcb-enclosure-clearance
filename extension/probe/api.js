// Read-only prototype. No UI, network or external file access on the CLI path.
const version = '0.3.0'
async function wasmProbe() {
  const info = {worker:typeof Worker, wasm:typeof WebAssembly}
  try {
    const file = await eda.sys_FileSystem.getExtensionFile('assets/add.wasm')
    if (!file) throw Error('assets/add.wasm missing')
    const bytes = await file.arrayBuffer()
    info.bytes = bytes.byteLength
    const {instance} = await WebAssembly.instantiate(bytes)
    info.value = instance.exports.add(19,23)
    info.ok = info.value === 42
  } catch(e) {
    info.ok = false
    info.error = String(e.message || e)
  }
  return info
}

async function capabilities() {
  return {version, apiVersion:1, methods:['capabilities','inspect'],
    step:false, runtime:await wasmProbe()}
}

const failure = (code,message) => ({ok:false,error:{code,message}})
async function inspect(options={}) {
  if (!options || typeof options !== 'object' || Array.isArray(options) ||
      Object.keys(options).some(k=>!['pcbId','designator'].includes(k) ||
        typeof options[k] !== 'string' || !options[k].trim()))
    return failure('INVALID_ARGUMENT','请提供非空字符串 pcbId 或 designator。')
  try {
    const current = () => eda.dmt_SelectControl.getCurrentDocumentInfo()
    const doc = await current()
    if (doc?.documentType !== 3 || !doc.uuid || !doc.tabId)
      return failure('NO_PCB','请先打开 PCB 编辑页。')
    if (options.pcbId && options.pcbId !== doc.uuid)
      return failure('PCB_MISMATCH','当前 PCB 与请求不符。')
    const items = await eda.pcb_PrimitiveComponent.getAll()
    let ref = options.designator
    if (!ref) {
      const ids = await eda.pcb_SelectControl.getAllSelectedPrimitives_PrimitiveId()
      if (ids.length === 1)
        ref = items.find(c=>c.getState_PrimitiveId()===ids[0])?.getState_Designator()
      if (!ref) return failure('NO_SELECTION','请指定 designator 或选中一个器件。')
    }
    const matches = items.filter(c=>c.getState_Designator()===ref)
    if (!matches.length) return failure('NOT_FOUND','未找到该位号。')
    if (matches.length!==1) return failure('AMBIGUOUS','位号重复。')
    const c=matches[0], x=c.getState_X(), y=c.getState_Y(), rotationDeg=c.getState_Rotation()
    const layer=c.getState_Layer()
    if (![x,y,rotationDeg].every(Number.isFinite) || ![1,2].includes(layer))
      return failure('INVALID_COMPONENT','坐标、层或角度无效。')
    const after = await current()
    if (after?.tabId!==doc.tabId || after.uuid!==doc.uuid)
      return failure('DOCUMENT_CHANGED','读取时文档已切换。')
    return {ok:true,pcbId:doc.uuid,componentCount:items.length,component:{
      designator:ref,primitiveId:c.getState_PrimitiveId(),layer,rotationDeg,
      xMil:x,yMil:y,xMm:x*0.0254,yMm:y*0.0254}}
  } catch(e) { return failure('EDA_ERROR',String(e.message || e)) }
}

let registered=false
function activate() {
  if (registered) return
  const api=eda.sys_ExternalApi
  api.register('clearance','capabilities',capabilities,{
    title:'装得上 · 能力检测',description:'执行包内 WASM 加法自检，不进行 STEP 求交。',
    params:[],returns:{type:'Promise<object>',description:'版本、支持的方法与后台自检结果'}})
  api.register('clearance','inspect',inspect,{
    title:'装得上 · 查询 PCB 器件',description:'只读查询。示例 external.clearance.inspect({designator:"J2"})',
    params:[{name:'pcbId',type:'string',required:false,description:'校验当前 PCB'},
      {name:'designator',type:'string',required:false,description:'省略时使用当前选择'}],
    returns:{type:'Promise<object>',description:'位号、图元 ID、层、角度和毫米坐标或错误码'}})
  registered=true
}
async function runtimeTest() {
  activate()
  return eda.sys_IFrame.openIFrame('/iframe/index.html',680,460,'clearance-runtime',
    {title:'装得上 · 离线运行环境自检'})
}
