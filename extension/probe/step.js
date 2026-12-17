// OCCT runs entirely in the extension. All alignment vectors use millimetres.
function requireStep(condition, message) {
  if (!condition) throw Error(message)
}
function vector(v) {
  requireStep(Array.isArray(v) && v.length===3 && v.every(Number.isFinite),'Expected three finite coordinates')
  return v
}
const subtract=(a,b)=>a.map((v,i)=>v-b[i])
const dot=(a,b)=>a.reduce((sum,v,i)=>sum+v*b[i],0)
const cross=([a,b,c],[x,y,z])=>[b*z-c*y,c*x-a*z,a*y-b*x]
function unit(v) {
  const length=Math.hypot(...v)
  requireStep(length>1e-9 && Number.isFinite(length),'Degenerate datum frame')
  return v.map(x=>x/length)
}
function frame([a,b,c]) {
  const x=unit(subtract(b,a)), z=unit(cross(x,subtract(c,a)))
  return [x,cross(z,x),z]
}
function registration({datumPairs,toleranceMm}) {
  requireStep(Array.isArray(datumPairs) && datumPairs.length>=3 &&
    Number.isFinite(toleranceMm) && toleranceMm>0,'Invalid registration')
  const cad=datumPairs.map(p=>vector(p.cadMm)), pcb=datumPairs.map(p=>vector(p.pcbMm))
  const src=frame(cad), dst=frame(pcb)
  const rows=[0,1,2].map(i=>[0,1,2].map(j=>dot(dst.map(v=>v[i]),src.map(v=>v[j]))))
  const shift=subtract(pcb[0],rows.map(row=>dot(row,cad[0])))
  const residual=cad.reduce((max,p,i)=>Math.max(max,Math.hypot(...subtract(
    rows.map((row,k)=>dot(row,p)+shift[k]),pcb[i]))),0)
  requireStep(residual<=toleranceMm,'Datum residual exceeds tolerance')
  return {rotationCadToPcb:rows,translationMm:shift,maxResidualMm:residual,toleranceMm}
}

function travel(component,rule) {
  const {withdrawalDirection:dir,withdrawalMm:distance,plugAtSeatMm:box}=rule
  requireStep(component.layer===(rule.layer??1) && Number.isFinite(rule.rotationDeg) &&
    (component.rotationDeg-rule.rotationDeg)%360===0,'Placement orientation mismatch')
  requireStep(typeof dir==='string' && /^[+-][XYZ]$/.test(dir) &&
    Number.isFinite(distance) && distance>0,'Invalid direction or distance')
  const offset=[component.xMm,component.yMm,0]
  const seated=[vector(box.minMm),vector(box.maxMm)].map(p=>p.map((v,i)=>v+offset[i]))
  requireStep(seated[0].every((v,i)=>v<seated[1][i]),'Empty plug box')
  const axis='XYZ'.indexOf(dir[1])
  const entry=seated.map(p=>p.map((v,i)=>i===axis?v+(dir[0]==='+'?distance:-distance):v))
  const sweep=seated.map((p,j)=>p.map((v,i)=>(j?Math.max:Math.min)(v,entry[j][i])))
  return {sweep,entry,seated}
}

// Each scope owns its Embind handles. No shapes survive a request.
function scope(fn) {
  const handles=[]
  try { return fn(value=>{handles.push(value);return value}) }
  finally { for(const value of handles.reverse()) value.delete() }
}
// Mesh only for display, after the solid operations have finished.
function mesh(oc,shape,name) {
  return scope(own=>{
    const mesher=own(new oc.BRepMesh_IncrementalMesh(shape,0.035,false,0.24,false))
    requireStep(mesher.IsDone(),'Cannot mesh '+name)
    const {TopAbs_FACE,TopAbs_SHAPE}=oc.TopAbs_ShapeEnum
    const faces=own(new oc.TopExp_Explorer(shape,TopAbs_FACE,TopAbs_SHAPE))
    const points=[],indices=[]
    for(;faces.More();faces.Next()) scope(keep=>{
      const face=keep(oc.TopoDS.Face(keep(faces.Current())))
      const location=keep(new oc.TopLoc_Location())
      const data=keep(oc.BRep_Tool.Triangulation(face,location,0))
      const transform=keep(location.Transformation())
      const base=points.length/3-1
      const reversed=face.Orientation()===oc.TopAbs_Orientation.TopAbs_REVERSED
      const nodes=data.NbNodes(), triangles=data.NbTriangles()
      for(let i=1;i<=nodes;i++) scope(take=>{
        const p=take(take(data.Node(i)).Transformed(transform))
        points.push(p.X(),p.Y(),p.Z())
      })
      for(let i=1;i<=triangles;i++) scope(take=>{
        const t=take(data.Triangle(i))
        indices.push(base+t.Value(1),base+t.Value(reversed?3:2),base+t.Value(reversed?2:3))
      })
    })
    requireStep(indices.length && points.every(Number.isFinite),'Invalid mesh '+name)
    return {name,points,indices}
  })
}
function evaluate(oc,files,alignment,boxes,graphics={}) {
  const {TopAbs_SOLID,TopAbs_FACE,TopAbs_SHAPE}=oc.TopAbs_ShapeEnum
  const mass=shape=>scope(own=>{
    const props=own(new oc.GProp_GProps())
    oc.BRepGProp.VolumeProperties(shape,props,true,false,false)
    const volume=props.Mass()
    requireStep(Number.isFinite(volume) && volume>=-1e-7,'Invalid volume')
    return volume
  })
  const bounds=shape=>scope(own=>{
    const box=own(new oc.Bnd_Box())
    oc.BRepBndLib.AddOptimal(shape,box,false,false)
    return [own(box.CornerMin()),own(box.CornerMax())].map(p=>[p.X(),p.Y(),p.Z()])
  })
  const overlaps=([lo,hi],[a,b])=>lo.every((v,i)=>v<=b[i] && hi[i]>=a[i])
  return scope(own=>{
    const transform=own(new oc.gp_Trsf())
    transform.SetValues(...alignment.rotationCadToPcb.flatMap((r,i)=>[...r,alignment.translationMm[i]]))
    const probes=Object.entries(boxes).map(([name,box])=>{
      const maker=own(new oc.BRepPrimAPI_MakeBox(...box.map(p=>own(new oc.gp_Pnt(...p)))))
      return {name,box,shape:own(maker.Shape()),hits:[]}
    })
    let solidCount=0
    let remaining=16*1024*1024
    files.forEach((file,index)=>scope(keep=>{
      const bytes=Uint8Array.from(atob(file.base64),c=>c.charCodeAt(0))
      remaining-=bytes.length
      requireStep(remaining>=0 && bytes.length,'Invalid STEP input size')
      const path='/input.step'
      const reader=keep(new oc.STEPControl_Reader())
      oc.FS.writeFile(path,bytes)
      try {
        requireStep(reader.ReadFile(path)===oc.IFSelect_ReturnStatus.IFSelect_RetDone,'STEP read failed')
      } finally { oc.FS.unlink(path) }
      reader.SetSystemLengthUnit(1)
      const roots=reader.NbRootsForTransfer()
      requireStep(roots>0 && reader.TransferRoots()===roots,'Incomplete STEP transfer')
      const shape=keep(reader.OneShape())
      requireStep(!keep(new oc.TopExp_Explorer(shape,TopAbs_FACE,TopAbs_SOLID)).More(),'Loose faces')
      const solids=keep(new oc.TopExp_Explorer(shape,TopAbs_SOLID,TopAbs_SHAPE))
      requireStep(solids.More(),'No STEP solids')
      for(let n=1;solids.More();solids.Next(),n++) scope(take=>{
        const raw=take(solids.Current())
        requireStep(take(new oc.BRepCheck_Analyzer(raw,true,false,false)).IsValid() &&
          mass(raw)>1e-7,'Invalid STEP solid')
        const solid=take(take(new oc.BRepBuilderAPI_Transform(raw,transform,true,false)).Shape())
        solidCount++
        const name=(index+1)+' · solid-'+String(n).padStart(2,'0')
        const extent=bounds(solid)
        for(const probe of probes) {
          if(!overlaps(extent,probe.box)) continue
          const op=take(new oc.BRepAlgoAPI_Common(probe.shape,solid))
          requireStep(op.IsDone(),'Intersection failed')
          const hit=take(op.Shape())
          const volume=mass(hit)
          if(volume<=1e-7) continue
          const [minMm,maxMm]=bounds(hit).map(p=>p.map(v=>Number(v.toFixed(9))))
          if(probe.name==='sweep') graphics.hits?.push(mesh(oc,hit,name))
          probe.hits.push({solid:name,
            overlapVolumeMm3:Number(volume.toFixed(9)),minMm,maxMm})
        }
        graphics.shell?.push(mesh(oc,solid,name))
      })
    }))
    if(!probes.length) return {solidCount}
    const [pathCollisions,entryCollisions,seatedCollisions]=probes.map(p=>p.hits)
    return {solidCount,pathCollisions,entryCollisions,seatedCollisions,
      status:pathCollisions.length?'blocked':'clear',
      blockedOnlyInTransit:!!pathCollisions.length && !entryCollisions.length && !seatedCollisions.length}
  })
}

let engine, busy=false
async function checkStep(request) {
  if (busy) return failure('BUSY','Another check is running')
  busy=true
  let stage='INVALID_INPUT'
  try {
    const {rule,files,alignment,pcbId}=request
    requireStep(Array.isArray(files) && files.length && files.length<=64,'Expected 1 to 64 STEP files')
    let length=0
    for (const file of files) {
      requireStep(typeof file.name==='string' && /\.ste?p$/i.test(file.name) &&
        typeof file.base64==='string' && file.base64.length>0,'Invalid STEP input')
      length+=file.base64.length
    }
    requireStep(length<=Math.ceil(16*1024*1024/3)*4+4*files.length,'STEP input exceeds 16 MiB')
    const query={designator:rule.designator}
    if(pcbId!==undefined) query.pcbId=pcbId
    const first=await inspect(query)
    if(!first.ok) return first
    const transform=registration(alignment), boxes=travel(first.component,rule)
    stage='KERNEL_LOAD_FAILED'
    if(!engine) {
      const file=await eda.sys_FileSystem.getExtensionFile('assets/occt.wasm')
      const bytes=await file.arrayBuffer()
      engine=await Module({bytes})
    }
    stage='GEOMETRY_FAILED'
    const graphics=request.includeScene===true ? {shell:[],hits:[]} : {}
    const result=evaluate(engine,files,transform,boxes,graphics)
    const last=await inspect({...query,pcbId:first.pcbId})
    if(!last.ok || JSON.stringify(first.component)!==JSON.stringify(last.component))
      return failure('DOCUMENT_CHANGED','Connector changed during the check')
    const {designator,xMm,yMm}=first.component
    const check={designator,positionMm:{x:xMm,y:yMm},direction:rule.withdrawalDirection,
      withdrawalMm:rule.withdrawalMm,...result}
    const sources=files.map(f=>f.name)
    const response={ok:true,engine:'OCCT WASM',pcbId:first.pcbId,component:first.component,rule,
      registration:transform,sources,check}
    if(graphics.shell) {
      const {layer,primitiveId,rotationDeg,xMil,yMil}=first.component
      const selection={pcbId:first.pcbId,primitiveId,designator,layer,rotationDeg,xMil,yMil}
      const components=[{ref:designator,x:xMm,y:yMm,layer,angle:rotationDeg}]
      response.replay={format:'clearance-scene-v1',selection,rule,sources,
        scene:{components,outline:[],shell:graphics.shell,registration:transform,rules:[rule]},
        result:{check,boxes,hits:graphics.hits}}
    }
    return response
  } catch(e) {
    if(stage==='GEOMETRY_FAILED') engine=undefined
    return failure(stage,String(e?.message||e))
  } finally { busy=false }
}
function registerStep(api) {
  api.register('clearance','check',checkStep,{
    title:'STEP 插拔路径检查',description:'传入 files、alignment、rule 和可选 pcbId，按位号查询当前板。',
    params:[{name:'request',type:'object',required:true,description:'STEP 文件内容与毫米制装配规则'}],
    returns:{type:'Promise<object>',description:'三阶段干涉体积或结构化错误'}})
}
