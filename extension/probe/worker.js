// The worker receives only package bytes, geometry and a board snapshot.
let assembly, revision=0
async function run({path,body,bytes}) {
  if(!engine) engine=await Module({bytes})
  if(path==='/load'){
    assembly=null
    const {files,options,components}=body
    const rules=options.rules||[]
    for(const rule of rules){
      const matches=components.filter(c=>c.ref===rule.designator)
      requireStep(matches.length===1 && matches[0].layer===(rule.layer??1) &&
        (matches[0].angle-rule.rotationDeg)%360===0,'规则与 PCB 位号、层或角度不匹配 / '+rule.designator)
    }
    const transform=options.mode==='shared'
      ? {rotationCadToPcb:[[1,0,0],[0,1,0],[0,0,1]],translationMm:[0,0,0]}
      : registration(options)
    const shell=[]
    evaluate(engine,files,transform,{},{shell})
    assembly={files,transform,components,token:++revision}
    return {components,rules,outline:[],shell,registration:transform,token:revision}
  }
  requireStep(path==='/check' && assembly && body.token===assembly.token,'请重新导入工程')
  const {files,transform,components}=assembly
  const {rule}=body
  const matches=components.filter(c=>c.ref===rule.designator)
  requireStep(matches.length===1,'未找到唯一位号')
  const {x,y,angle,layer}=matches[0]
  const boxes=travel({xMm:x,yMm:y,rotationDeg:angle,layer},rule)
  const hits=[]
  const result=evaluate(engine,files,transform,boxes,{hits})
  const check={designator:rule.designator,direction:rule.withdrawalDirection,
    withdrawalMm:rule.withdrawalMm,positionMm:{x,y},...result}
  return {check,boxes,hits}
}
self.onmessage=async event=>{
  try { self.postMessage({value:await run(event.data)}) }
  catch(e){ self.postMessage({error:String(e?.message||e)}) }
}
