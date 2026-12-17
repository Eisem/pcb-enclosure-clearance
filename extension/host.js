// Shared with the CLI verification script and the extension IFrame.
async function readSelection() {
  const doc = await eda.dmt_SelectControl.getCurrentDocumentInfo()
  if (doc?.documentType !== 3 || !doc.uuid || !doc.tabId) throw Error('请先切换到 PCB 编辑页。')
  const selected = await eda.pcb_SelectControl.getAllSelectedPrimitives_PrimitiveId()
  const items = await eda.pcb_PrimitiveComponent.getAll()
  const components = items.map(c => ({
    pcbId: doc.uuid, primitiveId: c.getState_PrimitiveId(),
    designator: c.getState_Designator(), supplierId: c.getState_SupplierId(),
    xMil: c.getState_X(), yMil: c.getState_Y(),
    rotationDeg: c.getState_Rotation(), layer: c.getState_Layer()
  }))
  const matches = components.filter(c => selected.includes(c.primitiveId))
  if (matches.length !== 1 || selected.length !== 1) throw Error('请只选中一个连接器本体，然后重试。')
  const component = matches[0]
  if (!component.designator || components.filter(c => c.designator === component.designator).length !== 1)
    throw Error('选中的位号为空或重复。')
  if (![component.xMil, component.yMil, component.rotationDeg].every(Number.isFinite))
    throw Error('选中器件缺少坐标或角度。')
  if ((await eda.dmt_SelectControl.getCurrentDocumentInfo())?.tabId !== doc.tabId)
    throw Error('当前文档已改变，请重试。')
  return {pcbId:doc.uuid, tabId:doc.tabId, component, components}
}

async function locateNative() {
  const {component:c, tabId, pcbId} = await readSelection()
  const editor = eda.dmt_EditorControl
  const preview = await editor.openPcb3DPreview(tabId)
  if (!preview || !await editor.waitForDocumentReady(preview)) throw Error('3D 预览加载失败。')
  const api = eda.pcb_3DPreview
  const camera = async () => {
    const data = await api.getCamera()
    return data?.message ?? data
  }
  const delay = ms => new Promise(resolve => setTimeout(resolve,ms))
  let engine
  for (let i=0;i<40;i++) {
    if ((await eda.dmt_SelectControl.getCurrentDocumentInfo())?.tabId !== preview)
      throw Error('预览标签页已切换。')
    engine = await api.getEngineInfo()
    if (engine?.ptNum > 0) break
    await delay(200)
  }
  if (!(engine?.ptNum > 0)) throw Error('尚无可定位的 3D 图元，请等待模型加载后重试。')
  const before = await camera()
  const target = {x:c.xMil,y:c.yMil,z:0}
  const side = c.layer===2 ? -1 : 1
  const position = {x:c.xMil,y:c.yMil-850,z:side*850}
  const up = {x:0,y:Math.SQRT1_2,z:side*Math.SQRT1_2}
  await api.setCamera({target,position,up,isOrth:false})
  await delay(600)
  const after = await camera()
  if ((await eda.dmt_SelectControl.getCurrentDocumentInfo())?.tabId !== preview ||
      !['x','y','z'].every(k => Math.abs(after?.target?.[k]-target[k]) < .01 &&
                                Math.abs(after?.position?.[k]-position[k]) < .01))
    throw Error('相机回读与预期不符，请待模型加载后重试。')
  return {pcbId,component:c,engine,before,after}
}
