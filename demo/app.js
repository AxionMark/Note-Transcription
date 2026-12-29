const $=s=>document.querySelector(s), all=s=>[...document.querySelectorAll(s)]
const icon=k=>'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'+icons[k]+'</svg>'
const clock=t=>[Math.floor(t/60),Math.floor(t%60)].map(x=>String(x).padStart(2,'0')).join(':')
const photos=["1464822759023-fed622ff2c3b","1470071459604-3b5ec3a7fe05","1470252649378-9c29740c9fa8","1470770841072-f978cf4d019e","1486406146926-c627a92ad1ab","1493246507139-91e8fad9978e","1497366754035-f200968a6e72","1518837695005-2083093ee35b"]
document.addEventListener('error',e=>{
 const img=e.target
 if(!(img instanceof HTMLImageElement))return
 const match=(img.getAttribute('src')||'').match(/^frames\/(\d+)\.webp$/)
 if(match){
  img.referrerPolicy='no-referrer'
  img.src='https://images.unsplash.com/photo-'+photos[match[1]]+'?w=1200&q=85'
 }else if(img.src.startsWith('https://images.unsplash.com/')){
  img.removeAttribute('src')
  img.alt='示例图片不可用'
 }
},true)
const pic=n=>'frames/'+n+'.webp'
const video=$('video'),article=$('article'),nav=$('nav'),file=$('[type=file]')
const subtitle=$('#subtitle'),subtitleMenu=$('#subtitleMenu'),originalSubtitleToggle=$('#originalSubtitleToggle'),translatedSubtitleToggle=$('#translatedSubtitleToggle'),subtitleLanguage=$('#subtitleLanguage')
all('[data-i]').forEach(el=>el.tagName==='I'?el.outerHTML=icon(el.dataset.i).replace('<svg','<svg class="'+el.className+'"'):el.innerHTML=icon(el.dataset.i))
let current,position,playing,rate=1,following=true,last,toastTimer,job
function notify(s){
 clearTimeout(toastTimer);toast.textContent=s;toast.hidden=false
 toastTimer=setTimeout(()=>toast.hidden=true,2300)
}
function sidebar(){document.body.classList.toggle(innerWidth<=1100?'drawer':'closed')}
function historyList(){
 nav.replaceChildren()
 const recent=samples.filter(x=>x.temp).length
 let group
 for(const s of samples){
  if(!(s.label||s.title).toLowerCase().includes(query.value.trim().toLowerCase()))continue
  const label=samples.indexOf(s)<2+recent?'今天':samples.indexOf(s)<4+recent?'昨天':'过去 7 天'
  if(group!==label){group=label;nav.append(Object.assign(document.createElement('label'),{textContent:group}))}
  const b=document.createElement('button')
  b.innerHTML='<img alt="" src="'+pic(s.frames[0])+'"><span></span>'
  b.lastChild.textContent=s.label||s.title
  b.lastChild.append(Object.assign(document.createElement('small'),{textContent:clock(s.duration)}))
  b.title=s.label||s.title;b.classList.toggle('selected',s===current)
  b.onclick=()=>select(s)
  nav.append(b)
 }
 if(!nav.children.length)nav.textContent='没有匹配的笔记'
}
query.oninput=historyList
const settingsPage=$('#settings'),defaultLanguage=$('#settingsSubtitleLanguage')
const languageKey='frame-subtitle-language-default'
defaultLanguage.innerHTML=subtitleLanguage.innerHTML
try{defaultLanguage.value=localStorage.getItem(languageKey)}catch{}
if(!defaultLanguage.value)defaultLanguage.value='en'
let savedLanguage=defaultLanguage.value
const aiProvider=$('#aiProvider'),aiModel=$('#aiModel'),aiBaseUrl=$('#aiBaseUrl'),aiApiKey=$('#aiApiKey')
const aiPresets={
 siliconflow:{model:'FunAudioLLM/SenseVoiceSmall',baseUrl:'https://api.siliconflow.cn/v1'},
 openai:{model:'gpt-4o-mini-transcribe',baseUrl:'https://api.openai.com/v1'},
 anthropic:{model:'claude-sonnet-5-6',baseUrl:'https://api.anthropic.com'}
}
let aiSaved={provider:'siliconflow',...aiPresets.siliconflow,apiKey:''}
try{aiSaved={...aiSaved,...JSON.parse(localStorage.getItem('frame-ai-settings')||'{}')}}catch{}
aiProvider.value=aiSaved.provider;aiModel.value=aiSaved.model;aiBaseUrl.value=aiSaved.baseUrl
aiApiKey.value=aiSaved.apiKey||''
function applyAiPreset(){
 const preset=aiPresets[aiProvider.value]
 if(!preset)return
 aiModel.value=preset.model;aiBaseUrl.value=preset.baseUrl
}
aiProvider.onchange=applyAiPreset
$('#saveAiSettings').onclick=()=>{
 const config={provider:aiProvider.value,model:aiModel.value.trim(),baseUrl:aiBaseUrl.value.trim(),apiKey:aiApiKey.value.trim()}
 if(!config.model||!config.baseUrl){notify('请填写模型和接口地址');return}
 try{localStorage.setItem('frame-ai-settings',JSON.stringify(config));aiSaved=config;notify('已保存 AI 服务设置')}
 catch{notify('无法保存，请检查浏览器存储权限')}
}
$('#testAiSettings').onclick=async()=>{
 const status=$('#aiTestStatus'),provider=aiProvider.value,model=aiModel.value.trim(),base=aiBaseUrl.value.trim().replace(/\/$/,'');
 const apiKey=aiApiKey.value.trim();status.hidden=false;status.className='settings-status';status.textContent='正在测试连接…';
 if(!model||!base||!apiKey){status.classList.add('error');status.textContent='请先填写模型、接口地址和 API Key';return}
 const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),15000)
 try{
  const anthropic=provider==='anthropic',url=anthropic?base+'/messages':base+'/chat/completions'
  const headers={'Content-Type':'application/json',...(anthropic?{'x-api-key':apiKey,'anthropic-version':'2023-06-01'}:{Authorization:'Bearer '+apiKey})}
  const body=anthropic?{model,max_tokens:16,messages:[{role:'user',content:'Reply with OK only.'}]}:{model,max_tokens:16,messages:[{role:'user',content:'Reply with OK only.'}]}
  const response=await fetch(url,{method:'POST',headers,body:JSON.stringify(body),signal:controller.signal})
  if(!response.ok)throw new Error('HTTP '+response.status)
  status.classList.add('success');status.textContent='连接成功，服务已返回响应。'
 }catch(error){status.classList.add('error');status.textContent=error.name==='AbortError'?'连接超时，请检查地址和网络。':'连接失败：'+error.message}
 finally{clearTimeout(timer)}
}
function showSettings(open){
 document.body.classList.remove('drawer')
 $('main').hidden=$('aside').hidden=open
 settingsPage.hidden=!open
 if(open){
  pause()
  $('#closeSubtitleMenu').click()
  $('#backToNote').focus()
 }else{
  $(innerWidth<=1100?'#open':'#settingsButton').focus()
 }
}
function select(s){
 pause();current=s;position=s===samples.find(x=>!x.temp)?262:0;last=-1
 originalSubtitleToggle.checked=false;translatedSubtitleToggle.checked=false
 subtitle.hidden=true;subtitleLanguage.value=savedLanguage
 document.body.classList.remove('drawer','focused');$('#focus').innerHTML=icon('expand')
 $('#name').textContent=s.title;historyList()
 video.hidden=!s.url;frame.hidden=!!s.url
 video.removeAttribute('src');video.load()
 if(s.url)video.src=s.url
 volume.disabled=!s.url;volume.title=s.url?'切换静音':'演示画面无音频'
 volume.innerHTML=icon(s.url&&!video.muted?'volume-2':'volume-x')
 progress.max=s.duration;filter.hidden=true;filter.value=''
 showTranscript(false)
 lines.replaceChildren()
 s.lines.forEach((line,i)=>{
  const b=document.createElement('button')
  b.innerHTML='<time>'+clock(s.times[i])+'</time><span></span>'
  b.lastChild.textContent=line;b.onclick=()=>seek(s.times[i])
  lines.append(b)
 })
 renderNote();syncTitle();tab(false);article.scrollTop=0;tick()
}
function tick(){
 time.textContent=clock(position)+' / '+clock(current.duration)
 progress.value=position;progress.style.setProperty('--at',100*position/current.duration+'%')
 const i=current.times.findLastIndex(t=>t<=position)
 if(last===i)return
 last=i
 if(!current.url){
  const frames=current.frames
  frame.src=pic(frames[Math.floor(i*frames.length/current.lines.length)])
 }
 renderSubtitle(i)
 all('#lines button').forEach((b,j)=>b.classList.toggle('current',j===i))
 if(following)centerLine()
}
const subtitleDemoEnglish=[
 'Today we are in this valley, talking about how to turn a landscape into a photograph with depth.',
 'Before taking the shot, think about what you want people to notice first.',
 'This scene has trees in front, mountains in the distance, and an open valley between them.',
 'Lower the camera to bring the rocks into the frame and invite viewers into the scene.',
 'Follow the road with your eyes until it reaches the foot of the mountain.',
 'Move left and shoot from the lower-left corner to create depth.',
 'The curve by the lake leads the eye back to the snow-covered mountain.',
 'If a line leads the eye out of the frame, look for another angle.',
 'Near sunset, notice the warm light on the mountain ridge.',
 'Check the histogram and keep detail in the brightest clouds.',
 'Wait here and watch how the cloud shadows move.',
 'For the final exercise, look for anything you can remove from the frame.',
 'The branch at the edge draws attention, so move the camera slightly right.',
 'Keeping this calm stretch of water makes the distant mountain stand out.'
]
function renderSubtitle(i){
 const showOriginal=originalSubtitleToggle.checked,showTranslation=translatedSubtitleToggle.checked
 subtitle.hidden=!(showOriginal||showTranslation)||i<0
 if(subtitle.hidden)return
 subtitle.replaceChildren()
 if(showOriginal){const line=document.createElement('span');line.textContent=current.lines[i]||'';subtitle.append(line)}
 if(showTranslation){
  const line=document.createElement('span')
  const lang=subtitleLanguage.value
  line.textContent=lang==='en'&&current.title===samples[0].title?(subtitleDemoEnglish[i]||''):'原型暂无该语言译文'
  line.lang=lang
  subtitle.append(line)
 }
}
function showTranscript(open){
 transcript.hidden=!open
 transcriptToggle.setAttribute('aria-expanded',open)
 if(open&&following)centerLine()
}
function centerLine(){
 if(transcript.hidden)return
 const b=lines.children[last]
 if(b&&!b.hidden)lines.scrollTop+=(innerWidth<=720?b:b.previousElementSibling||b).getBoundingClientRect().top-lines.getBoundingClientRect().top
}
function toggleFollow(){
 following=!following;follow.classList.toggle('active',following)
 follow.setAttribute('aria-pressed',following)
 if(following)centerLine()
}
follow.classList.add('active')
function findText(){
 filter.hidden=!filter.hidden;filter.value='';filter.oninput()
 if(!filter.hidden)filter.focus();else centerLine()
}
filter.oninput=()=>all('#lines button').forEach(b=>b.hidden=!b.textContent.includes(filter.value.trim()))
function pause(){
 playing=false;video.pause();play.innerHTML=icon('play');play.title='播放'
}
function toggle(){
 if(playing)return pause()
 if(position>=current.duration)seek(0,false)
 playing=true;play.innerHTML=icon('pause');play.title='暂停'
 if(current.url){video.playbackRate=rate;video.play().catch(e=>{if(e.name!=='AbortError'){pause();notify('浏览器无法播放该视频')}})}
}
function seek(t,start=true){
 position=t;if(current.url)video.currentTime=t
 tick()
 if(start){
  if(document.body.classList.contains('focused'))focusNote()
  if(innerWidth<=720)player.scrollIntoView()
  if(!playing)toggle()
 }
}
video.onended=pause
play.onclick=frame.onclick=video.onclick=toggle
progress.oninput=()=>seek(+progress.value,false)
volume.onclick=()=>{video.muted=!video.muted;volume.innerHTML=icon(video.muted?'volume-x':'volume-2')}
speed.onclick=()=>{
 rate=rate===2?.75:rate+.25;speed.textContent=rate+'×';video.playbackRate=rate
}
$('#subtitleMenuButton').onclick=()=>{
 const open=subtitleMenu.hidden
 subtitleMenu.hidden=!open;$('#subtitleMenuButton').setAttribute('aria-expanded',open)
}
$('#closeSubtitleMenu').onclick=()=>{subtitleMenu.hidden=true;$('#subtitleMenuButton').setAttribute('aria-expanded','false')}
originalSubtitleToggle.onchange=()=>{
 if(!originalSubtitleToggle.checked)translatedSubtitleToggle.checked=false
 renderSubtitle(last)
}
subtitleLanguage.onchange=()=>{renderSubtitle(last)}
function saveLanguage(language){
 try{localStorage.setItem(languageKey,language)}catch{
  defaultLanguage.value=savedLanguage
  notify('无法保存，请检查浏览器存储权限')
  return
 }
 savedLanguage=defaultLanguage.value=subtitleLanguage.value=language
 renderSubtitle(last)
 notify('已更新默认翻译语言')
}
defaultLanguage.onchange=()=>saveLanguage(defaultLanguage.value)
$('#saveSubtitleDefault').onclick=()=>saveLanguage(subtitleLanguage.value)
translatedSubtitleToggle.onchange=()=>{
 if(!translatedSubtitleToggle.checked){renderSubtitle(last);return}
 translatedSubtitleToggle.checked=false
 $('#translationLanguageLabel').textContent=subtitleLanguage.selectedOptions[0].textContent
 $('#translationNotice').showModal()
}
$('#cancelTranslation').onclick=()=>$('#translationNotice').close()
$('#confirmTranslation').onclick=()=>{
 $('#translationNotice').close();translatedSubtitleToggle.checked=true;originalSubtitleToggle.checked=true
 renderSubtitle(last);notify('已显示模拟双语字幕 · 未调用服务')
}
function full(){document.fullscreenElement?document.exitFullscreen():player.requestFullscreen()}
setInterval(()=>{
 if(!playing)return
 position=current.url?video.currentTime:Math.min(current.duration,position+.2*rate)
 tick();if(position>=current.duration)pause()
},200)
function focusNote(){
 const active=document.body.classList.toggle('focused')
 $('#focus').innerHTML=icon(active?'shrink':'expand')
 $('#focus').title=active?'返回视频':'专注模式'
 if(!active)centerLine()
}
function tab(show){
 outline.hidden=!show;article.hidden=show
 all('.tab').forEach((b,i)=>b.classList.toggle('active',!!i===show))
 if(!show)return
 outline.replaceChildren()
 all('article h2').forEach(h=>{
  const b=document.createElement('button')
  b.textContent=h.innerText;b.onclick=()=>{tab(false);h.scrollIntoView({block:'start'})}
  outline.append(b)
 })
}
const key=()=> 'frame-demo-v1:'+current.title
function saved(ok=true){$('#status').innerHTML=icon('check-check')+(ok?(current.temp?'仅本次保存':'已在本地保存'):'保存失败，请导出')}
function syncTitle(){
 const title=$("article h1").textContent.trim()||current.title
 if(current.label===title)return
 current.label=title;$("#name").textContent=title;historyList()
}
function renderNote(){
 article.innerHTML='<h1></h1><div class="summary"><summary>'+icon('sparkles')+'内容摘要</summary><div></div></div>'
 article.firstChild.textContent=current.title;$('.summary div').textContent=current.intro
 current.parts.forEach(([title,body,k1,v1,k2,v2],i)=>{

  const at=current.times[current.times.length===12?i*3:[0,4,8,11][i]]
  article.insertAdjacentHTML('beforeend','<h2><span>'+title+'</span><button class="stamp" data-time="'+at+'">'+icon('play')+clock(at)+'</button></h2><p>'+body+'</p><ul><li><b>'+k1+'：</b>'+v1+'</li><li><b>'+k2+'：</b>'+v2+'</li></ul>')
 })
 all('.stamp').forEach(b=>b.onclick=()=>seek(+b.dataset.time))
 let edits
 try{edits=current.temp?current.edits:JSON.parse(localStorage.getItem(key()));saved()}catch{saved(false)}
 article.querySelectorAll('h1,.summary div,h2 span,p,li').forEach((el,i)=>{
  el.contentEditable=true
  if(edits?.[i]!=null){
   const doc=new DOMParser().parseFromString(edits[i],'text/html')
   for(const e of doc.body.querySelectorAll('*')){
    if(!['B','I','BR','DIV','STRONG','EM'].includes(e.tagName))e.replaceWith(e.textContent)
    else for(const a of [...e.attributes])e.removeAttribute(a.name)
   }
   el.replaceChildren(...doc.body.childNodes)
  }
 })
}
article.onpaste=e=>{e.preventDefault();document.execCommand('insertText',false,e.clipboardData.getData('text/plain'))}
article.ondrop=e=>e.preventDefault()
article.oninput=()=>{
 syncTitle()
 const edits=all('[contenteditable]').map(e=>e.innerHTML)
 try{
  if(current.temp)current.edits=edits
  else localStorage.setItem(key(),JSON.stringify(edits))
  saved()
 }catch{saved(false)}
}
const bar=$('#format')
bar.onmousedown=e=>e.preventDefault()
function formatText(cmd){document.execCommand(cmd);bar.hidden=true}
document.onselectionchange=()=>{
 const s=getSelection()
 bar.hidden=true
 if(!s.rangeCount||s.isCollapsed||!s.anchorNode.parentElement?.closest('[contenteditable]')||!article.contains(s.focusNode))return
 const r=s.getRangeAt(0).getBoundingClientRect()
 bar.style.left=Math.min(innerWidth-80,Math.max(80,r.left+r.width/2))+'px'
 bar.style.top=Math.max(0,r.top-46)+'px';bar.hidden=false
}
article.onscroll=()=>bar.hidden=true
function markdown(){
 function md(el){
  const body=[...el.childNodes].map(n=>n.nodeType===3?n.textContent:md(n)).join('')
  const mark={B:'**',I:'*',STRONG:'**',EM:'*'}[el.tagName]
  return mark?mark+body+mark:el.tagName==='BR'?'\n':el.tagName==='DIV'?'\n'+body:body
 }
 return [...article.children].map(e=>{
  if(e.tagName==='H1')return '# '+md(e)
  if(e.className==='summary')return '> '+md(e.lastChild).trim()
  if(e.tagName==='H2')return '## '+md(e.firstChild)+' ['+e.lastChild.textContent+'](#t='+e.lastChild.dataset.time+')'
  if(e.tagName==='UL')return [...e.children].map(li=>'- '+md(li)).join('\n')
  return md(e)
 }).join('\n\n')
}
async function copyNote(){try{await navigator.clipboard.writeText(markdown());notify('已复制 Markdown')}catch{notify('剪贴板不可用，请导出 MD')}}
function downloadNote(){
 const a=document.createElement('a');a.download=current.label+'.md'
 a.href=URL.createObjectURL(new Blob([markdown()],{type:'text/markdown;charset=utf-8'}));a.click()
 setTimeout(()=>URL.revokeObjectURL(a.href),3000)
}
function openImport(){
 pause();pick.hidden=false;loading.hidden=true;file.value='';importer.showModal()
}
importer.onclose=()=>clearInterval(job)
file.onchange=()=>{
 const f=file.files[0];if(!f)return
 const url=URL.createObjectURL(f),v=document.createElement('video')
 v.preload='metadata'
 v.onloadedmetadata=()=>{
  if(!importer.open||!Number.isFinite(v.duration)||v.duration<=0){URL.revokeObjectURL(url);return}
  generate(url,f.name.replace(/\.[^.]+$/,''),v.duration)
 }
 v.onerror=()=>{URL.revokeObjectURL(url);$('#pick p').textContent='浏览器无法预览该文件，请换用 H.264 MP4 或体验示例视频。'}
 v.src=url
}
function generate(url,title='山谷晨光摄影练习',duration=1488){
 if(!importer.open||pick.hidden)return
 pick.hidden=true;loading.hidden=false
 const meter=$('progress');meter.value=0
 const msg=$('#loading p');msg.textContent='准备视频…'
 job=setInterval(()=>{
  meter.value+=5
  msg.textContent=(meter.value<35?'提取音轨':meter.value<75?'转写原文':'生成笔记')+' · '+meter.value+'%'
  if(meter.value<100)return
  clearInterval(job);importer.close()
  const base=samples.find(x=>!x.temp)
  const entry={...base,temp:true,url,title,duration,times:base.times.map(t=>t/base.duration*duration)}
  samples.unshift(entry);query.value='';select(entry);notify('已生成示例笔记 · 仅本次有效')
 },150)
}
document.onkeydown=e=>{
 if(!settingsPage.hidden){
  if(e.key==='Escape')showSettings(false)
  return
 }
 if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='k'&&!$('dialog[open]')){
  e.preventDefault()
  if(!$('aside').offsetWidth)sidebar()
  query.focus()
 }
 if(e.key==='Escape'){document.body.classList.remove('drawer');if(document.body.classList.contains('focused'))focusNote()}
}
select(samples[0])


window.onresize=()=>{if(following)centerLine()}
