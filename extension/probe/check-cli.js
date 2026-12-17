// check-step.ps1 supplies request and validateOnly via the official CLI's stdin.
const method = validateOnly ? 'inspect' : 'check'
const started = Date.now()
while (!(await eda.sys_Help.help('external'))?.clearance?.methods?.includes(method)) {
  if (Date.now()-started > 15000)
    return {ok:false,error:{code:'EXTENSION_NOT_READY',method}}
  await new Promise(resolve=>setTimeout(resolve,300))
}
if (!validateOnly) return await external.clearance.check(request)
const query = {designator:request.rule.designator}
if (request.pcbId) query.pcbId=request.pcbId
const board = await external.clearance.inspect(query)
if (!board.ok) return board
const files = request.files.map(file=>{
  const text = atob(file.base64)
  return {name:file.name,bytes:text.length,
    step:text.includes('ISO-10303-21;') && text.includes('END-ISO-10303-21;')}
})
return {ok:files.length>0 && files.every(f=>f.step),inputOnly:true,
  board,files,rule:request.rule,datumCount:request.alignment.datumPairs.length}
