import {viewport} from './view.js'

const $=id=>document.getElementById(id)
const fields=[...document.querySelectorAll('.coords input')]
const layers=[...document.querySelectorAll('[data-layer]')]
let project, view, report, custom=false

function status(title, body, kind='') {
  $('status').className=kind
  $('status').textContent=title
  $('message').textContent=body
}
function clearResult(){
  view.show(null)
  report=null
  $('focus').disabled=!project
  $('detail').disabled=$('save').hidden=true
  status('待检查','请核对装配位置、插头包络和拔出方向。')
}
async function task(fn){
  $('panel').disabled=true
  clearResult()
  try{ await fn() }
  catch(error){ status('无法判定',error.message,'error') }
  finally{ $('panel').disabled=false }
}
async function request(path,body){
  if(window.clearanceBridge?.local) return window.clearanceBridge.local(path,body)
  const response=window.clearanceBridge
    ? await window.clearanceBridge.request(path,body)
    : await fetch(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)})
  const data=await response.json()
  if(!response.ok) throw Error(data.error||'本地服务出错')
  return data
}
function numeric(str){
  if(!str.trim()||!Number.isFinite(Number(str))) throw Error('请完整填写有效数字。')
  return Number(str)
}
function points(id){
  return $(id).value.trim().split(/\r?\n/).map(row=>{
    const values=row.trim().split(/[ ,，\t]+/).map(numeric)
    if(values.length!==3) throw Error('每行需要 X Y Z 三个坐标。')
    return values
  })
}
async function fileData(file){
  const data=await new Promise((resolve,reject)=>{
    const reader=new FileReader()
    reader.onload=()=>resolve(reader.result.split(',')[1])
    reader.onerror=()=>reject(reader.error)
    reader.readAsDataURL(file)
  })
  return {name:file.name,data}
}
async function input(){
  if(!custom) return {example:$('scene').value}
  const files=[window.clearanceBridge?.boardFile || $('pcb').files[0],...$('cad').files]
  if(!files[0]||files.length<2) throw Error('请选择一块 PCB 和至少一个 STEP。')
  if(window.clearanceBridge?.local && (files.length>65 || files.slice(1).reduce((n,f)=>n+f.size,0)>16*1024**2))
    throw Error('最多选择 64 个 STEP，合计不超过 16 MiB。')
  if(files.reduce((n,f)=>n+f.size,0)>71*1024**2) throw Error('文件合计不能超过 71 MiB。')
  const options={mode:$('mode').value,ref:$('linkref').value.trim()}
  if($('rules').files.length){
    const data=JSON.parse(await $('rules').files[0].text())
    options.rules=data.rule?[data.rule]:data.checks
    if(!Array.isArray(options.rules)) throw Error('请使用含 checks 数组或 rule 字段的 JSON。')
  }
  if(options.mode==='datums'){
    const source=points('source'),target=points('target')
    if(source.length!==target.length||source.length<3) throw Error('需要至少三对基准点。')
    options.datumPairs=source.map((cadMm,i)=>({cadMm,pcbMm:target[i]}))
    options.toleranceMm=.02
  }
  return {options,files:await Promise.all(files.map(fileData))}
}
function selected(){
  return project.components[Number($('ref').value)]
}
function select(){
  clearResult()
  const c=selected(),rule=project.rules.find(r=>r.designator===c.ref)
  view.mark(c)
  $('position').textContent=[c.layer===1?'顶层':'底层',c.angle+'°','X '+c.x.toFixed(3),'Y '+c.y.toFixed(3),c.footprint].filter(Boolean).join('  ·  ')
  $('direction').value=rule?.withdrawalDirection||''
  $('travel').value=rule?.withdrawalMm??''
  const b=rule?.plugAtSeatMm
  const values=b?[...b.minMm,...b.maxMm]:[]
  fields.forEach((field,i)=>field.value=values[i]??'')
}
async function check(){
  const c=selected(),v=fields.map(f=>numeric(f.value))
  if(!$('direction').value) throw Error('请选择拔出方向。')
  const rule={id:'selected',designator:c.ref,rotationDeg:c.angle,layer:c.layer,
    withdrawalMm:numeric($('travel').value),withdrawalDirection:$('direction').value,
    plugAtSeatMm:{minMm:v.slice(0,3),maxMm:v.slice(3)}}
  status('求交中','正在计算插头全行程与各个外壳实体的交集。')
  const result=await request('/check',{token:project.token,rule})
  displayResult(c,rule,result)
}
function displayResult(c,rule,result){
  view.show(result)
  const r=result.check,blocked=r.status==='blocked'
  const summary=r.pathCollisions.map(h=>h.solid+'  ·  '+Number(h.overlapVolumeMm3.toPrecision(6))+' mm³').join('　 /　')
  const phase=[r.seatedCollisions.length?'插到底时受阻':'就位无干涉',
    r.blockedOnlyInTransit?'仅途中受阻':'',r.entryCollisions.length?'外端受阻':'外端无干涉'].filter(Boolean).join('　·　')
  status(c.ref+(blocked?'　路径受阻':'　路径通过'),(summary?summary+'\n':'')+phase,r.status)
  report={project:$('name').textContent,registration:project.registration,component:c,rule,boxes:result.boxes,check:r}
  $('focus').disabled=$('save').hidden=false
  $('detail').disabled=!blocked
}
function invalidate(){
  project=null
  clearResult()
  view.load({components:[],outline:[],shell:[]})
  $('settings').hidden=true
  $('name').textContent=custom?'自有工程':'公开工程'
  $('meta').textContent=''
  status('等待导入','先对齐 PCB 与 STEP，再选择接口。')
}
async function load(){
  invalidate()
  status('解析中','读取 PCB 和 STEP，生成三维网格…')
  const payload=await input()
  project=await request('/load',payload)
  view.load(project)
  for(const el of layers){el.checked=true;view.toggle(el.dataset.layer,true)}
  $('name').textContent=custom?payload.files.map(f=>f.name).join(' + '):$('scene').selectedOptions[0].text
  const residual=project.registration.maxResidualMm
  $('meta').textContent=project.components.length+' 个位号　/　'+project.shell.length+' 个实体　/　'+
    (residual!=null?'最大基准偏差 '+residual.toFixed(4)+' mm':'平移 '+project.registration.translationMm.map(n=>Number(n.toFixed(3))).join(', '))+
    '　/　PCB 仅示意位置'
  const labels=new Map(project.rules.map(r=>[r.designator,r.label]))
  const rank=c=>labels.has(c.ref)?0:/^(J|USB|CN|P|X)\d/i.test(c.ref)?1:2
  project.components.sort((a,b)=>rank(a)-rank(b)||a.ref.localeCompare(b.ref,'en',{numeric:true}))
  $('ref').replaceChildren(...project.components.map((c,i)=>new Option(c.ref+'　'+(labels.get(c.ref)||c.footprint||''),i)))
  if(!custom) $('ref').value=project.components.findIndex(c=>c.ref===(project.rules.find(r=>r.id==='usb')||project.rules[0]).designator)
  else if(window.clearanceBridge?.ref){
    const i=project.components.findIndex(c=>c.ref===window.clearanceBridge.ref)
    if(i<0) throw Error('未找到所选位号')
    $('ref').value=i
  }
  $('settings').hidden=false
  select()
  if(!custom) await check()
}
function tab(own){
  custom=own
  $('preset').hidden=own
  $('upload').hidden=!own
  $('own').classList.toggle('active',own)
  $('sample').classList.toggle('active',!own)
  if(own) invalidate()
  else task(load)
}
$('sample').onclick=()=>tab(false)
$('own').onclick=()=>tab(true)
$('scene').onchange=$('load').onclick=()=>task(load)
$('upload').oninput=invalidate
$('alignment').onchange=async()=>{
  const file=$('alignment').files[0]
  if(!file) return
  $('source').value=$('target').value=''
  try{
    const {datumPairs}=JSON.parse(await file.text())
    $('source').value=datumPairs.map(p=>p.cadMm.join(' ')).join('\n')
    $('target').value=datumPairs.map(p=>p.pcbMm.join(' ')).join('\n')
  }catch{status('读取失败','请核对 alignment.json 的 datumPairs。','error')}
}
$('mode').onchange=()=>{
  $('datums').hidden=$('mode').value!=='datums'
  $('linked').hidden=$('mode').value!=='linked'
}
$('ref').onchange=select
$('settings').oninput=clearResult
$('check').onclick=()=>task(check)
$('all').onclick=()=>view.fit()
$('focus').onclick=()=>view.fit(report?'path':'marker')
$('detail').onclick=()=>view.fit('hit')
for(const el of layers) el.onchange=()=>view.toggle(el.dataset.layer,el.checked)
$('save').onclick=()=>{
  if(window.clearanceBridge){
    const blob=new Blob([JSON.stringify(report,null,2)],{type:'application/json'})
    return eda.sys_FileSystem.saveFile(blob,'clearance.json')
  }
  const link=document.createElement('a')
  link.href=URL.createObjectURL(new Blob([JSON.stringify(report,null,2)],{type:'application/json'}))
  link.download='clearance.json'
  link.click()
  setTimeout(()=>URL.revokeObjectURL(link.href),1000)
}
try{
  view=viewport($('model'))
  if(window.clearanceBridge) {
    tab(true)
    $('panel').disabled=true
    window.clearanceBridge.connect().catch(e=>status('无法读取',e.message,'error'))
      .finally(()=>{$('panel').disabled=false})
  } else task(load)
}catch(e){
  $('panel').disabled=true
  status('无法显示',e.message,'error')
}
