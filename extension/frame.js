// Executed inside the official extension IFrame, alongside the bundled viewer.
window.clearanceBridge = {
  async request(path,body) {
    try {
      return await eda.sys_ClientUrl.request('http://127.0.0.1:8777/extension'+path,
        'POST',JSON.stringify(body),{headers:{'Content-Type':'application/json','X-Clearance-Key':'__PAIRING_KEY__'}})
    } catch (err) {
      throw Error('请检查本机 extension_server.py 服务、配对包和扩展的外部交互授权。'+err.message)
    }
  },
  async connect() {
    const label = $('pcb').parentElement
    label.hidden=true
    const snapshot = await readSelection()
    const c=snapshot.component
    this.ref=c.designator
    this.boardFile=new File([JSON.stringify({ok:true,value:{pcbId:snapshot.pcbId,components:snapshot.components}})],
      ['PCB-'+snapshot.pcbId+'.json'],{type:'application/json'})
    const info=document.createElement('p')
    info.textContent='已读取 '+snapshot.components.length+' 个器件 · '+c.designator+'　X '+
      (c.xMil*.0254).toFixed(3)+'　Y '+(c.yMil*.0254).toFixed(3)+' mm'
    label.before(info)
    $('own').textContent='当前 PCB'
    $('name').textContent='当前 PCB · '+c.designator
    $('meta').textContent=info.textContent
    const components=snapshot.components.map(p=>({x:p.xMil*.0254,y:p.yMil*.0254}))
    view.load({components,shell:[],outline:[]})
    view.mark({x:c.xMil*.0254,y:c.yMil*.0254})
    status('已读取 '+c.designator,'白色十字为选中位号。选择外壳与对齐方式，重新采集请关闭窗口再打开。')
    const exportBtn=document.createElement('button')
    exportBtn.textContent='保存 PCB 快照'
    exportBtn.onclick=async()=>eda.sys_FileSystem.saveFile(this.boardFile,this.boardFile.name)
    info.after(exportBtn)
    const replay=document.createElement('label')
    replay.textContent='离线三维报告 · 无需外部交互权限'
    const file=document.createElement('input')
    file.type='file'
    file.accept='.json'
    file.onchange=()=>task(async()=>{
      const reportFile=file.files[0]
      file.value=''
      if(!reportFile) return
      const data=JSON.parse(await reportFile.text())
      const {selection,scene,result,rule}=data
      const same=['pcbId','primitiveId','designator','xMil','yMil','rotationDeg','layer']
      const {component:current}=await readSelection()
      if(!same.every(k=>current[k]===c[k]))
        throw Error('选中接口或布局已改变，请关闭检查窗口，重新选中接口并打开检查。')
      if(data.format!=='clearance-scene-v1'||!same.every(k=>selection?.[k]===c[k])||
         rule.designator!==c.designator||result.check.designator!==c.designator)
        throw Error('报告与当前选中接口不符，请按当前 PCB 重新生成。')
      project=scene
      $('settings').hidden=true
      $('name').textContent='离线报告 · '+c.designator
      $('meta').textContent=data.sources.join(' + ')+' · 已核对位号、位置、角度与层 · 静态快照'
      view.load(scene)
      view.mark({x:c.xMil*.0254,y:c.yMil*.0254})
      for(const el of layers){el.checked=true;view.toggle(el.dataset.layer,true)}
      displayResult({...c, ref:c.designator},rule,result)
    })
    replay.append(file)
    exportBtn.after(replay)
  }
}
