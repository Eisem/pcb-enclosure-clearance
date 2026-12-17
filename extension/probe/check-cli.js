// check-step.ps1 supplies request and validateOnly via the official CLI's stdin.
const method = validateOnly ? 'inspect' : 'check'
const started = Date.now()
while (!(await eda.sys_Help.help('external'))?.[namespace]?.methods?.includes(method)) {
  if (Date.now()-started > 15000)
    return {ok:false,error:{code:'EXTENSION_NOT_READY',method}}
  await new Promise(resolve=>setTimeout(resolve,300))
}
// Large files exceed the CLI script limit. Read only the explicitly supplied
// paths in the CLI context. The extension still receives content, never paths.
for (const file of request.files) {
  if (!file.path) continue
  const source=await eda.sys_FileSystem.readFileFromFileSystem(file.path)
  if (!source || source.size!==file.size) return {ok:false,error:{code:'FILE_UNAVAILABLE'}}
  const bytes=new Uint8Array(await source.arrayBuffer())
  let text=''
  for(let i=0;i<bytes.length;i+=16384) text+=String.fromCharCode(...bytes.subarray(i,i+16384))
  file.base64=btoa(text)
  delete file.path
  delete file.size
}
if (!validateOnly) return await external[namespace].check(request)
const query = {designator:request.rule.designator}
if (request.pcbId) query.pcbId=request.pcbId
const board = await external[namespace].inspect(query)
if (!board.ok) return board
const files = request.files.map(file=>{
  const text = atob(file.base64)
  return {name:file.name,bytes:text.length,
    step:text.includes('ISO-10303-21;') && text.includes('END-ISO-10303-21;')}
})
return {ok:files.length>0 && files.every(f=>f.step),inputOnly:true,
  board,files,rule:request.rule,datumCount:request.alignment.datumPairs.length}
