async function guarded(fn) {
  try { return await fn() }
  catch (err) {
    eda.sys_Dialog.showInformationMessage(String(err.message || err),'装得上','知道了')
    return {error:String(err.message || err)}
  }
}
async function focusConnector() {
  return guarded(locateNative)
}
async function inspectConnector() {
  return guarded(async () => {
    const {component} = await readSelection()
    const opened = await eda.sys_IFrame.openIFrame('/iframe/index.html', 1140, 740,
      'clearance-' + Date.now(), {title:'装得上 · '+component.designator,maximizeButton:true,minimizeButton:true})
    if (!opened) throw Error('扩展窗口打开失败。')
    return {opened,component}
  })
}
async function showSelection() {
  return guarded(async () => {
    const {component:c,components,pcbId} = await readSelection()
    eda.sys_Dialog.showInformationMessage(
      'PCB '+pcbId+' · '+components.length+' 个器件\n'+c.designator+' · '+(c.layer===1?'顶层':'底层')+
      ' · '+c.rotationDeg+'°\nX '+(c.xMil*.0254).toFixed(3)+' mm   Y '+(c.yMil*.0254).toFixed(3)+' mm',
      '装得上 · 选中接口','关闭')
    return c
  })
}
