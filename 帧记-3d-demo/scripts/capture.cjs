const {chromium}=require('playwright-core')
const path=require('node:path')
const assert=require('node:assert/strict')
const out=path.join(__dirname,'../assets/ui')
require('node:fs').mkdirSync(out,{recursive:true})
async function run(){
 const browser=await chromium.launch({channel:'chrome',headless:true})
 try{
 const page=await browser.newPage({viewport:{width:1152,height:648},deviceScaleFactor:2,locale:'zh-CN'})
 await page.goto(process.argv[2])
 await page.waitForFunction(()=>document.querySelector('video')?.readyState>=2 && document.querySelectorAll('#view .stamp').length===3,null,{timeout:5000})
 await page.waitForTimeout(300)
 const stamp=page.locator('#view .stamp').nth(1)
 const {x,y,width,height}=await stamp.boundingBox()
 console.log(x,y,width,height)
 await page.screenshot({path:path.join(out,'still.png')})
 if(process.argv[3]!=='animate')return
 await page.evaluate(()=>{
   const c=document.createElement('div')
   c.id='pointerDemo'
   c.style.cssText='position:fixed;top:0;left:0;pointer-events:none;z-index:9999;filter:drop-shadow(0 2px 3px #16233966)'
   c.innerHTML='<svg width="25" height="32" viewBox="0 0 25 32"><path d="M2 2L22 18L13 19L9 28Z" fill="#162745" stroke="white" stroke-width="2.2" stroke-linejoin="round"/></svg>'
   document.body.append(c)
 })
 const video=page.locator('video')
 for(let i=1;i<=180;i++){
   const k=Math.min(1,Math.max(0,(i-69)/43)),a=k*k*(3-2*k)
   const drift=Math.min(1,Math.max(0,(i-127)/27))**2
   const px=x+width*.62-290*(1-a)-48*drift,py=y+height*.56+254*(1-a)+250*drift
   await page.mouse.move(px,py)
   await page.evaluate(([x,y])=>document.getElementById('pointerDemo').style.transform='translate('+x+'px,'+y+'px)',[px,py])
   if(i===115)await page.mouse.down()
   if(i===118){
     await page.mouse.up()
     assert(await video.evaluate(v=>!v.paused && Math.abs(v.currentTime-3.5)<.2))

   }
   if(i>=118)await video.evaluate((v,t)=>new Promise(resolve=>{
     v.onseeked=()=>{v.onseeked=null;requestAnimationFrame(()=>resolve())}
     v.currentTime=t
   }),3.5+(i-118)/30)
   const file=path.join(out,'ui'+String(i).padStart(4,'0')+'.png')
   if(i<=69)require('node:fs').copyFileSync(path.join(out,'still.png'),file)
   else await page.screenshot({path:file})
 }
 } finally {await browser.close()}
}
run().catch(e=>{console.error(e);process.exitCode=1})
