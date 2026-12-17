// Headless integration test. Only the EDA host and packaged resource lookup
// are simulated. Chromium executes the real WebGL viewer and WASM worker.
const {chromium}=require('playwright-core')
const fs=require('node:fs')
const path=require('node:path')
const assert=require('node:assert/strict')
const root=path.resolve(__dirname,'../..')
const dist=process.cwd()
const asset=name=>path.join(dist,'assets',name)
const replayFile=process.argv[2]
const parts=JSON.parse(fs.readFileSync(path.join(root,'side-demo/before.json'))).value.components.slice(0,3)
if(replayFile) Object.assign(parts[1],JSON.parse(fs.readFileSync(replayFile)).selection)

async function run(){
  const browser=await chromium.launch({headless:true,executablePath:process.env.BROWSER_EXE,
    args:['--enable-unsafe-swiftshader']})
  try {
    const page=await browser.newPage({viewport:{width:1140,height:740}})
    page.setDefaultTimeout(12000)
    const errors=[]
    page.on('pageerror',e=>errors.push(String(e)))
    await page.route('**/*',route=>{
      const url=new URL(route.request().url())
      if(url.origin!=='https://test.invalid' || !/^\/(iframe\/index\.html|assets\/[\w.-]+)$/.test(url.pathname)){
        errors.push(url.href)
        return route.abort()
      }
      return route.fulfill({path:path.join(dist,url.pathname)})
    })
    await page.addInitScript(parts=>{
      const c=parts[1]
      window.part=c
      window.eda={
        dmt_SelectControl:{getCurrentDocumentInfo:()=>({documentType:3,uuid:c.pcbId,tabId:'test'})},
        pcb_SelectControl:{getAllSelectedPrimitives_PrimitiveId:()=>[c.primitiveId]},
        pcb_PrimitiveComponent:{getAll:()=>parts.map(c=>({
          getState_Designator:()=>c.designator,getState_PrimitiveId:()=>c.primitiveId,
          getState_X:()=>c.xMil,getState_Y:()=>c.yMil,getState_Rotation:()=>c.rotationDeg,
          getState_Layer:()=>c.layer,getState_SupplierId:()=>c.supplierId
        }))},
        sys_FileSystem:{
          async getExtensionFile(name){
            const blob=await (await fetch('/'+name)).blob()
            return new File([blob],name.split('/').pop())
          },
          async saveFile(file){window.saved=JSON.parse(await file.text())}
        }
      }
    },parts)
    await page.goto('https://test.invalid/iframe/index.html')
    const status=page.locator('#status')
    async function expectState(text) {
      await page.waitForFunction(()=>!document.querySelector('#panel').disabled)
      assert.ok((await status.innerText()).includes(text),await page.locator('footer').innerText())
    }
    await expectState('已读取 J2')
    if(replayFile){
      await page.locator('#upload input[type=file]:not([id])').setInputFiles(replayFile)
      await expectState('受阻')
    }
    await page.locator('#sample').click()
    await expectState('受阻')
    await page.selectOption('#scene','original')
    await expectState('通过')
    await page.click('#own')
    await page.setInputFiles('#cad',[asset('housing-v1.step'),asset('j2-rib.step')])
    await page.setInputFiles('#rules',asset('rules.json'))
    await page.setInputFiles('#alignment',asset('alignment.json'))
    await page.waitForFunction(()=>document.querySelector('#source').value.length>0)
    await page.click('#load')
    await expectState('待检查')
    await page.click('#check')
    await expectState('受阻')
    await page.screenshot({path:'path.png'})
    await page.click('#save')
    await page.waitForFunction(()=>window.saved)
    const report=await page.evaluate(()=>window.saved)
    assert.equal(report.check.pathCollisions[0].overlapVolumeMm3,13.6)
    assert.equal(report.check.blockedOnlyInTransit,true)
    await page.click('#detail')
    await page.screenshot({path:'intersection.png'})
    await page.evaluate(()=>window.part.xMil++)
    await page.click('#check')
    await expectState('无法判定')
    assert.ok(await page.locator('#save').isHidden())
    assert.deepEqual(errors,[])
    console.log('WebGL + OCCT worker: clear, blocked, export, stale placement verified')
  } finally {await browser.close()}
}
run().catch(e=>{console.error(e);process.exitCode=1})
