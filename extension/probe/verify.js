// Pass as --code-file to the desktop CLI, with --args '{"designator":"J2"}'.
// A newly opened session can accept invoke before extension activation finishes.
const started = Date.now()
let ready = false
while (Date.now() - started < 15000) {
  const methods = (await eda.sys_Help.help('external'))?.clearance?.methods || []
  if (methods.includes('capabilities') && methods.includes('inspect')) {
    ready = true
    break
  }
  await new Promise(resolve=>setTimeout(resolve,300))
}
if (!ready) return {ok:false,error:{code:'EXTENSION_NOT_READY',message:'请检查自检扩展是否启用。'}}
const waitMs = Date.now() - started
const capabilities = await external.clearance.capabilities()
const inspection = await external.clearance.inspect(__CLI__.args || {})
return {ok:capabilities.runtime.ok && inspection.ok,waitMs,capabilities,inspection}
