let hardwareReport=null, recoveredProject=null, recoveryPlans=[], recoveryID=null
function testedSettings(){
 const totals=new Map(), shape=Math.sign(num('width')-num('height'))
 for(const r of hardwareReport?.samples||[]){
  if(r.model!==val('model')||r.sampler!==val('sampler')||Math.sign(r.width-r.height)!==shape)continue
  const key=[r.width,r.height,r.steps].join(',')
  if(!totals.has(key))totals.set(key,{...r,count:0})
  totals.get(key).count++
 }
 return [...totals.values()].sort((a,b)=>b.count-a.count)[0]
}
bind('useProven',()=>{
 const r=testedSettings()
 if(r)apply({width:r.width,height:r.height,steps:r.steps})
})
function performanceEstimate(batch){
 const rows=hardwareReport?.samples||[]
 let seconds=0
 for(const p of batch){
  const times=rows.filter(r=>r.model===p.model&&r.sampler===p.sampler&&r.width===p.width&&r.height===p.height)
    .map(r=>r.seconds*p.steps/r.steps).sort((a,b)=>a-b)
  if(!times.length)return ''
  seconds+=(times[Math.floor(times.length/2)]+times[Math.floor((times.length-1)/2)])/2
 }
 return seconds>0?' · About '+Math.ceil(seconds/60)+' min from local history':''
}
function showPerformance(r,reset=false){
 if(!r?.info)return
 hardwareReport=r
 guideView()
 const {info:i,config:c,limits:l}=r
 $('profileBadge').textContent=l.name+(r.wait?' · Waiting':'')
 $('machine').textContent=[i.cpu,i.device,i.vram?Math.round(i.vram/1024)+' GiB device memory':'',
  i.total?i.free+' / '+i.total+' MiB RAM available':'RAM unavailable',
  i.hot==null?'CPU temperature unavailable':i.hot+' °C',
  i.battery==null?'Power unknown':i.battery?'On battery':'Plugged in',r.wait].filter(Boolean).join(' · ')
 $('speedTest').textContent='Recommended profile — '+r.recommended+' · '+(r.ms==null?'Image test unavailable':r.ms+' ms median for basic image analysis')+
  ' · '+r.samples.length+' timed renders'+(r.tested?' · Tested '+new Date(r.tested*1000).toLocaleString():'')+
  (r.historyUnavailable?' · Could not read ComfyUI history':'')+
  (i.backend==='cpu'?' · CPU rendering. Start with one image. The bundled LoRA trainer needs CUDA.':'')
 if(reset){
  $('perfMode').value=c.mode;$('perfMemory').value=c.reserve;$('perfThreads').value=c.threads
  $('perfTemp').value=c.temperature;$('perfPlug').checked=c.plugged;$('perfLearn').checked=c.learn
  $('perfCustom').hidden=c.mode!=='Custom'
 }
 $('perfLimits').textContent='Active · '+l.reserve+' MiB minimum available · '+l.threads+' tagger threads · pause at '+l.temperature+' °C where supported'
 update()
}
async function checkRecovery(){
 if(!desktopProjects||active)return
 const id=workspaceID, rows=await api('unfinished',{project:id})
 if(id!==workspaceID||active||!Array.isArray(rows))return
 recoveryID=id;recoveryPlans=rows
 $('resumeBox').hidden=!rows.length
 if(rows.length){
  $('resumeLabel').textContent=rows.length+' unsubmitted plans remain. Check ComfyUI for the last attempted image before continuing.'
  $('performancePanel').open=true
 }
}
async function testPerformance(force){
 $('perfTest').disabled=true
 $('perfNote').textContent='Checking this device…'
 try{
  showPerformance(await api('benchmark',{force}),true)
  $('perfNote').textContent=force?'Benchmark complete. Saved settings kept.':''
 }catch(e){$('profileBadge').textContent='Unavailable';$('perfNote').textContent=e.message}
 finally{$('perfTest').disabled=false}
}
$('perfMode').onchange=()=>{$('perfCustom').hidden=val('perfMode')!=='Custom'}
bind('perfTest',()=>testPerformance(true))
bind('perfSave',async()=>{
 const config={mode:val('perfMode'),reserve:num('perfMemory'),threads:num('perfThreads'),temperature:num('perfTemp'),learn:$('perfLearn').checked,plugged:$('perfPlug').checked}
 showPerformance(await api('configureHardware',{config}),true)
 $('perfNote').textContent='Saved on this PC. Limits take effect before the next image.'
})
bind('resumePlans',()=>{
 if(recoveryID!==workspaceID||active||!recoveryPlans.length)return
 recoveredProject=workspaceID
 pendingPlans=recoveryPlans
 $('details').textContent='Recovered plans · '+pendingPlans[0].model
 $('prompt').textContent='Only unsubmitted images will run.'
 $('queue').replaceChildren(...pendingPlans.map(p=>{
  const li=document.createElement('li')
  li.textContent=[p.label,p.width+' × '+p.height,p.steps+' steps','seed '+p.seed,p.positive].join(' · ')
  return li
 }))
 $('confirm').textContent='Resume '+pendingPlans.length+' image(s)'
 $('review').showModal()
})
bind('dropPlans',async()=>{
 if(recoveryID===workspaceID&&confirm('Dismiss these unsubmitted plans? Saved images will stay in your project.')){
  await api('discardBatch',{project:workspaceID});await checkRecovery()
 }
})
$('review').addEventListener('cancel',()=>{recoveredProject=null})
$('performancePanel').addEventListener('toggle',()=>{
 if($('performancePanel').open&&hardwareReport)api('performance').then(r=>showPerformance(r)).catch(e=>note(e.message))
})
scheduleRead(10000,()=>{
 if(hardwareReport&&$('performancePanel').open&&!document.hidden)return api('performance').then(r=>showPerformance(r)).catch(()=>{})
})
function update(){
 $('overviewName').textContent=(val('projectTitle')||'Untitled')+' · '+refs.length+' references · '+results.size+' results'
 artistPreview()
 tagUpdate()
 promptPreview()
 const mix=base()
 $('mixSummary').textContent=mix.lora&&mix.lora===mix.characterLora?'Choose a different file for each slot.':mixLabel(mix)
 let i=$('mode').selectedIndex
 for(const [id,show] of [['variants',i===1],['series',i===2],['sweep',i>=3&&i<=6]])$(id).style.display=show?'block':'none'
 let area=num('width')*num('height'),n=plans().length
 $('pixels').textContent=(area/1e6).toFixed(2)+' MP per image'+(area>786432?' · Higher memory demand':'')
 $('estimate').textContent=n+' planned image'+(n===1?'':'s')+(n>16?' · Reduce to 16 or fewer':'')
 let same=session.filter(i=>i.settings.model===val('model')&&i.settings.width===num('width')&&i.settings.height===num('height'))
 const proven=testedSettings()
 $('proven').textContent=proven?'Most used successful setting for this model, sampler and orientation · '+proven.width+' × '+proven.height+' · '+proven.steps+' steps · '+proven.count+' renders':'No matching runs yet. Start with one image to collect a timing.'
 $('useProven').hidden=!proven||(proven.width===num('width')&&proven.height===num('height')&&proven.steps===num('steps'))
 const forecast=performanceEstimate(plans())
 if(forecast)$('estimate').textContent+=forecast
 else if(same.length){let seconds=same.reduce((a,i)=>a+i.seconds,0)/same.reduce((a,i)=>a+i.settings.steps,0)*plans().reduce((a,p)=>a+p.steps,0)
 if(Number.isFinite(seconds))$('estimate').textContent+=' · Roughly '+Math.ceil(seconds/60)+' min based on this session'}
 $('run').disabled=!online||active||!n||n>16
 $('undo').disabled=!undo
}
function check(){
 for(let [k] of fields)if(!$(k).reportValidity())throw Error('Check '+k)
 if(Object.keys(requestedModels).length)throw Error('A saved model or sampler is unavailable. Refresh models or select a replacement.')
 if(!val('model')||!val('scheduler')||!val('sampler'))throw Error('Choose model, sampler and scheduler.')
 checkMix(base())
 if(['LoRA sweep','Compare LoRA mix'].includes(val('mode'))&&!val('lora'))throw Error('Choose a style LoRA first.')
 if(['Character LoRA sweep','Compare LoRA mix'].includes(val('mode'))&&!val('characterLora'))throw Error('Choose a character LoRA first.')
 if(val('mode')==='Seed series'&&!$('count').reportValidity())throw Error('Choose 1–16 seeds.')
 const rows=plans();if(!rows.length||rows.length>16)throw Error('Choose 1–16 images.')
 if(rows.some(p=>Math.abs(p.strength)>2||Math.abs(p.characterStrength)>2||!Number.isFinite(p.characterStrength)||!p.positive||!Number.isFinite(p.cfg)||!Number.isFinite(p.steps)||!Number.isFinite(p.strength)))throw Error('Check prompt and experiment values.')
 return rows
}
document.addEventListener('input',e=>{if(e.target.closest('#gallery,#analyzer,#mangaDesk,#training,#sources,#spaceLearning,#pageMatches,#watchPanel'))return;update();if(e.target.closest('#metricWeights,#regionWeights')){gallery();metrics()}})
bind('theme',()=>document.body.classList.toggle('light'));bind('wide',()=>document.body.classList.toggle('wide'))
bind('swap',()=>dimensions(num('height'),num('width')))
bind('dice',()=>{$('seed').value=crypto.getRandomValues(new Uint32Array(1))[0]})
bind('again',()=>{const last=[...results.values()].reverse().find(r=>!r.local);if(last)$('seed').value=last.settings.seed;else note('No saved results yet.')})
bind('refresh',async()=>{await models();await testPerformance(false)});bind('undo',()=>{if(undo)apply(undo)})
bind('reset',()=>apply(defaults,false));bind('copy',async()=>{await navigator.clipboard.writeText(base().positive);$('copy').textContent='Copied';setTimeout(()=>$('copy').textContent='Copy positive prompt',1500)})
const promptKeys=['scene','framing','lighting','style','negative','styles']
function promptDocument(){return {format:'studio-prompts-1',text:Object.fromEntries(promptKeys.map(k=>[k,val(k)]))}}
function importPrompts(p){
 if(p?.format==='studio-image-prompts-1'){
  const keys=['scene','style','lighting','framing']
  if(!keys.every(k=>typeof p.text?.[k]==='string'&&p.text[k].length<=1000000))throw Error('Invalid image prompt file.')
  apply({...Object.fromEntries(keys.map(k=>[k,p.text[k]])),frame:'Custom',light:'Custom'})
  return
 }
 if(p?.format!=='studio-prompts-1'||!promptKeys.every(k=>typeof p.text?.[k]==='string'&&p.text[k].length<=1000000))throw Error('Choose a Studio prompts JSON file.')
 apply({...Object.fromEntries(promptKeys.map(k=>[k,p.text[k]])),frame:'Custom',light:'Custom'})
}
bind('writePrompts',()=>save('studio-prompts.json',promptDocument()))
bind('readPrompts',()=>$('promptFile').click())
loadFile('promptFile',p=>{importPrompts(p);switchWorkspace('generate')})
bind('exportBtn',()=>save('studio-preset.json',{format:'studio-1',settings:snapshot()}))
bind('importBtn',()=>$('presetFile').click())
function loadFile(id,fn){$(id).onchange=async e=>{try{let file=e.target.files[0];if(!file)return;if(file.size>64000000)throw Error('Split this file into sets smaller than 64 MB.');fn(JSON.parse(await file.text()))}catch(err){note('Unable to import. '+err.message)}finally{e.target.value=''}}}
loadFile('presetFile',p=>{if(p.format!=='studio-1')throw Error('Choose a Studio preset.');apply(p.settings);switchWorkspace('generate')})
bind('download',async()=>save('workflow.json',await api('workflow',{plans:check().slice(0,1)})))
bind('run',()=>{
 pendingPlans=check();let p=pendingPlans[0]
 $('details').textContent=[p.model,p.width+' × '+p.height,p.sampler,p.scheduler,mixLabel(base()),p.vae||'Checkpoint VAE'].join(' · ')
 $('prompt').textContent=p.positive;$('queue').replaceChildren()
 for(let q of pendingPlans){let li=document.createElement('li');li.textContent=q.label+' · seed '+q.seed+' · '+q.steps+' steps · CFG '+q.cfg
 let small=document.createElement('small');small.textContent=val('mode')==='Compare LoRA mix'?mixLabel(q)+' · '+q.positive:q.positive.slice(base().positive.length).replace(/^, /,'');li.append(small);$('queue').append(li)}
 $('confirm').textContent='Start '+pendingPlans.length+' image'+(pendingPlans.length===1?'':'s');$('review').showModal()
})
$('notify').onchange=async()=>{if(!$('notify').checked)return;if(!('Notification' in window)||await Notification.requestPermission()!=='granted'){$('notify').checked=false;note('Browser notifications are unavailable.')}}
bind('confirm',async()=>{$('review').close();$('run').disabled=true;try{if(recoveredProject&&recoveredProject!==workspaceID)throw Error('Reopen the original project.');await api('run',{plans:pendingPlans,recover:!!recoveredProject});recoveryID=null;$('resumeBox').hidden=true;await poll()}finally{update()}})
$('review').addEventListener('close',()=>{recoveredProject=null})
bind('cancel',()=>$('review').close());bind('close',()=>$('viewer').close())
for(let a of ['pause','stop'])bind(a,async()=>{await api(a);await poll()})
function features(image,box=[0,0,1,1]){
 const c=document.createElement('canvas'),n=192;c.width=c.height=n
 let ctx=c.getContext('2d'),w=image.naturalWidth||image.width,h=image.naturalHeight||image.height
 ctx.imageSmoothingQuality='high';ctx.drawImage(image,box[0]*w,box[1]*h,box[2]*w,box[3]*h,0,0,n,n)
 const data=ctx.getImageData(0,0,n,n).data,N=n*n,M=(n-2)**2
 const y=new Float64Array(N),color=new Float64Array(N),edges=new Float64Array(M)
 let lum=0,chroma=0,bright=0,dark=0,sharp=0,flat=0,vy=0,vc=0,k=0
 for(let i=0,j=0;j<N;i+=4,j++){
  const r=data[i]/255,g=data[i+1]/255,b=data[i+2]/255
  lum+=y[j]=.299*r+.587*g+.114*b
  chroma+=color[j]=Math.max(r,g,b)-Math.min(r,g,b)
  if(y[j]>.92)bright++
  if(y[j]<.18)dark++
 }
 lum/=N;chroma/=N
 for(let i=0;i<N;i++){vy+=(y[i]-lum)**2;vc+=(color[i]-chroma)**2}
 for(let row=1;row<n-1;row++)for(let i=row*n+1;i<(row+1)*n-1;i++){
  const edge=.5*Math.hypot(y[i+1]-y[i-1],y[i+n]-y[i-n])
  edges[k++]=edge
  if(edge>.12)sharp++
  if(edge<.012)flat++
 }
 return [Math.sqrt(vy/N),chroma,Math.sqrt(vc/N),sharp/M,flat/M,bright/N,dark/N,edges.sort()[Math.floor(M*.95)]]
}
function median(a){a.sort((a,b)=>a-b);let i=Math.floor(a.length/2);return (a[i]+a[a.length-1-i])/2}
let profiles=[]
function profileFor(i){
  let rows=groupRefs().map(r=>r.f[i]).filter(Boolean)
  if(!rows.length)return null
  let center=props.map((_,k)=>median(rows.map(a=>a[k])))
  return {count:rows.length,center,scale:center.map((v,k)=>.035+median(rows.map(a=>Math.abs(a[k]-v))))}
}
function rebuild(){profiles=regions.map((_,i)=>profileFor(i))}
function regionChanged(side,i){
 if(side==='left'){profiles[i]=profileFor(i);referenceSummary()}
 draw();gallery()
}
function score(item){
 let points=0,total=0,missing=[],details=[]
 if(!item)return {}
 profiles.forEach((profile,i)=>{
  if(!profile||!(num('r'+i)>0))return
  if(!item.f[i]){missing.push(regions[i]);return}
  let sum=0,weight=0
  profile.center.forEach((v,k)=>{let w=Math.max(0,num('m'+k));sum+=w*Math.abs(item.f[i][k]-v)/profile.scale[k];weight+=w})
  if(!weight)return
  let s=100/(1+sum/weight)
  points+=s*num('r'+i);total+=num('r'+i);details.push(regions[i]+' '+s.toFixed(1)+' ('+profile.count+')')
 })
 return {value:total&&!missing.length?points/total:null,details,missing}
}
function metrics(){
 const item=results.get(val('result')),r=score(item),i=$('region').selectedIndex
 $('match').textContent=!item?'Select a result to compare.':r.missing.length?'Mark on result · '+r.missing.join(', '):r.value==null?'Add measurements and select positive weights.':r.value.toFixed(1)+' points · '+r.details.join(' / ')+' · Reference counts in parentheses.'
 const m=$('metrics');m.replaceChildren()
 if(item?.f[i]&&profiles[i]){
  let h=document.createElement('small');h.textContent='Selected region · result / reference median';m.append(h)
  let grid=document.createElement('div');grid.className='grid';m.append(grid)
  props.forEach((k,j)=>{let x=document.createElement('p');x.textContent=k+' '+(100*item.f[i][j]).toFixed(1)+' / '+(100*profiles[i].center[j]).toFixed(1);grid.append(x)})
 }
}
async function getImage(url){let im=new Image();im.src=url;await im.decode();return im}
let importing=false,cancelImport=false
function referenceLimit(){
 if($('limitMode').selectedIndex===0)return Infinity
 const v=num('limitCount')
 return Number.isSafeInteger(v)&&v>0?v:0
}
$('limitMode').onchange=()=>{$('limitLabel').style.display=$('limitMode').selectedIndex?'block':'none';refreshRefs($('reference').selectedIndex)}
$('limitCount').onchange=()=>refreshRefs($('reference').selectedIndex)
bind('restoreLimits',()=>{$('limitMode').selectedIndex=0;$('limitCount').value=500;$('skipDuplicates').checked=true;$('lockSize').checked=false;$('limitMode').onchange()})
bind('cancelImport',()=>{cancelImport=true})
async function addFiles(files){
 if(importing){note('Wait for the current import to finish.');return}
 const limit=referenceLimit()
 if(!limit){note('Choose a positive whole number for the reference limit.');return}
 importing=true;cancelImport=false
 const controls=['pick','folder','remove','clear','loadRefs','limitMode','limitCount','skipDuplicates','restoreLimits','saveRefs']
 controls.forEach(k=>$(k).disabled=true);$('cancelImport').disabled=false
 let duplicates=0,overflow=0,processed=0
 try{
 const seen=new Set(refs.map(r=>r.signature));let skip=0,added=0
 for(const f of files){
  if(cancelImport)break
  processed++
  const sig=f.name+'|'+f.size+'|'+f.lastModified
  if(!/\.(jpe?g|png|webp)$/i.test(f.name)){skip++;continue}
  if($('skipDuplicates').checked&&seen.has(sig)){duplicates++;continue}
  if(refs.length>=limit){overflow++;continue}
  const url=URL.createObjectURL(f)
  try{
   const im=await getImage(url)
   if(im.naturalWidth*im.naturalHeight>40000000)throw Error()
   refs.push({file:f,signature:sig,name:f.name,f:{0:features(im)},boxes:{}})
   seen.add(sig);added++;$('refcount').textContent='Reading references · '+processed+' of '+files.length+' · '+added+' added'
  }catch{skip++}finally{URL.revokeObjectURL(url)}
 }
 refreshRefs();$('refcount').textContent+=' · '+added+' added · '+duplicates+' repeated · '+overflow+' over limit · '+skip+' unsupported or unreadable'+(cancelImport?' · '+(files.length-processed)+' remaining':'')
 }finally{importing=false;controls.forEach(k=>$(k).disabled=false);$('cancelImport').disabled=true}
}
function refreshRefs(index=0){
 rebuild();let e=$('reference');e.replaceChildren()
 refs.forEach((r,i)=>e.add(new Option((i+1)+' · '+r.name,String(i))))
 if(refs.length)e.selectedIndex=Math.max(0,Math.min(index,refs.length-1))
 referenceSummary();refreshMix();showSources();draw();gallery()
}
function referenceSummary(){
 styleState()
 $('reference').disabled=!refs.length
 $('refcount').textContent=(!refs.length&&sourceMap.size?'Choose a gallery page above and select Use as reference. ':'')+refs.length+(referenceLimit()===Infinity?'':' of '+referenceLimit())+' references · '+regions.map((r,i)=>r+' '+(profiles[i]?.count||0)).join(' / ')
}
bind('pick',()=>$('files').click());bind('folder',()=>$('folders').click())
for(let k of ['files','folders'])$(k).onchange=async e=>{let list=[...e.target.files];e.target.value='';await addFiles(list)}
document.addEventListener('dragover',e=>e.preventDefault());document.addEventListener('drop',e=>{e.preventDefault();addFiles([...e.dataTransfer.files])})
bind('remove',()=>{let i=$('reference').selectedIndex;if(i>=0){refs.splice(i,1);refreshRefs(i)}})
bind('clear',()=>{if(confirm('Clear references and measurements from this tab? Original files stay on disk.')){refs=[];refreshRefs()}})
bind('saveRefs',()=>save('reference-measurements.json',{format:'measurements-1',rows:refs.map(r=>r.f)}))
bind('loadRefs',()=>$('refFile').click())
loadFile('refFile',d=>{
 if(d.format!=='measurements-1'||!Array.isArray(d.rows)||refs.length+d.rows.length>referenceLimit())throw Error('Check the measurement format and raise the import limit if needed.')
 const rows=d.rows.map(f=>{
  if(!f[0]||!Object.entries(f).every(([k,v])=>/^[0-4]$/.test(k)&&Array.isArray(v)&&v.length===8&&v.every(a=>Number.isFinite(a)&&a>=0&&a<=2)))throw Error('Invalid measurements.')
  return {name:'Saved measurements',f,boxes:{}}
 });refs.push(...rows);refreshRefs()
})
for(const [k,d] of [['prev',-1],['next',1]])bind(k,()=>{if(refs.length){let el=$('reference');el.selectedIndex=(el.selectedIndex+d+refs.length)%refs.length;draw()}})
for(let k of ['reference','result','region'])$(k).onchange=()=>{zoom=false;draw()}
bind('zoom',()=>{zoom=!zoom;draw()})
for(const [id,weights] of [['facesFirst',[1,4,5,2,1]],['allFirst',[1,0,0,0,0]],['balance',[1,1,1,1,1]]])bind(id,()=>{
 undo=snapshot();weights.forEach((v,i)=>$('r'+i).value=v);update();gallery();metrics()
})
bind('addResults',()=>$('resultFiles').click())
$('resultFiles').onchange=async e=>{
 let added=0
 for(const file of [...e.target.files].slice(0,50)){
  if(!/\.(png|webp|jpe?g)$/i.test(file.name))continue
  let url=URL.createObjectURL(file)
  try{
   let im=await getImage(url),id='local-'+crypto.randomUUID()
   results.set(id,{id,url,local:true,boxes:{},f:{0:features(im)},file:file.name,settings:{label:'Imported',width:im.width,height:im.height}})
   $('result').add(new Option(file.name,id));added++
  }catch{URL.revokeObjectURL(url)}
 }
 e.target.value='';if(!added)note('Choose a readable PNG, JPEG or WebP image.')
 else $('result').selectedIndex=$('result').options.length-added
 gallery();draw()
}
let revision=0
function paint(c,box){
 const ctx=c.getContext('2d');ctx.clearRect(0,0,c.width,c.height)
 if(!c.im){ctx.fillStyle='#83959e';ctx.font='16px system-ui';ctx.textAlign='center';ctx.fillText(c.hint||'Choose an image',210,240);return}
 const im=c.im,w=im.naturalWidth,h=im.naturalHeight,[a,b,u,v]=zoom&&box?box:[0,0,1,1],k=Math.min(c.width/(w*u),c.height/(h*v))
 let dw=w*u*k,dh=h*v*k,x=(c.width-dw)/2,y=(c.height-dh)/2;c.rect=[x,y,dw,dh]
 ctx.drawImage(im,a*w,b*h,u*w,v*h,x,y,dw,dh)
 if(!zoom&&box){ctx.strokeStyle='#071917';ctx.lineWidth=4;ctx.strokeRect(x+box[0]*dw,y+box[1]*dh,box[2]*dw,box[3]*dh);ctx.strokeStyle='#92ffcd';ctx.lineWidth=2;ctx.strokeRect(x+box[0]*dw,y+box[1]*dh,box[2]*dw,box[3]*dh)}
}
async function draw(){
 pickerLabel()
 $('referenceView').disabled=!selectedRef()?.file
 $('referenceView').value=String(selectedRef()?.eyeView||0)
 showProject()
 renderScan()
 const rev=++revision
 $('zoom').textContent=zoom?'Show full frames':'Show crops'
 metrics()
 await Promise.all(['left','right'].map(async k=>{
  const c=$(k),item=k==='left'?refs[$('reference').selectedIndex]:results.get(val('result'))
  if(item&&c.item===item&&c.im){paint(c,item.boxes[$('region').selectedIndex]);return}
  c.item=item;c.im=null;c.hint=item&&!item.file&&!item.url?'Measurements only':'';paint(c)
  if(!item||!item.file&&!item.url)return
  const url=item.url||URL.createObjectURL(item.file)
  try{let im=await getImage(url);if(rev!==revision)return;c.im=im;paint(c,item.boxes[$('region').selectedIndex])}
  catch{note('Cannot open image. Check the ComfyUI output folder.')}
  finally{if(!item.url)URL.revokeObjectURL(url)}
 }))
}
for(let key of ['left','right']){
 const c=$(key);let start=null
 function point(e){let r=c.getBoundingClientRect(),[x,y,w,h]=c.rect,clamp=v=>Math.min(1,Math.max(0,v));return [clamp(((e.clientX-r.left)*c.width/r.width-x)/w),clamp(((e.clientY-r.top)*c.height/r.height-y)/h)]}
 function box(e){let [a,b]=point(e),[x,y]=start;return [Math.min(x,a),Math.min(y,b),Math.abs(x-a),Math.abs(y-b)]}
 c.onpointerdown=e=>{
  if(!c.im)return
  if(zoom||!$('region').selectedIndex){note('Select Face, Eyes, Hair or Custom and show full frames before drawing.');return}
  note();start=point(e);c.setPointerCapture(e.pointerId)
 }
 c.onpointermove=e=>{if(start)paint(c,box(e))}
 c.onpointercancel=()=>{start=null;draw()}
 c.onpointerup=e=>{
  if(!start||!c.item||!c.im){start=null;return}
  let b=box(e),i=$('region').selectedIndex;start=null
  if(b[2]*c.im.width<8||b[3]*c.im.height<8){draw();return}
  c.item.boxes[i]=b;c.item.f[i]=features(c.im,b);regionChanged(key,i)
 }
 bind(key==='left'?'clearLeft':'clearRight',()=>{
  let i=$('region').selectedIndex
  if(c.im&&i){delete c.item.boxes[i];delete c.item.f[i];regionChanged(key,i)}
 })
}
const galleryCards=new WeakMap()
function gallery(){
 if(!$("mangaDesk").hidden)mgResults()
 let order=$('sort').selectedIndex,rows=[...results.values()].reverse()
 $('resultView').disabled=!rows.length
 $('resultView').value=String(rows[0]?.eyeView||0)
 const scores=new Map(rows.map(item=>[item,score(item).value]))
 if(order===1)rows.sort((a,b)=>(scores.get(b)??-1)-(scores.get(a)??-1))
 if(order===2)rows.sort((a,b)=>Number(!!b.star)-Number(!!a.star))
 const target=$('gallery')
 $('empty').hidden=!!rows.length
 let slot=0
 for(let item of rows){
  const cached=galleryCards.get(item),points=scores.get(item)
  const label=item.settings.label+(points!=null?' · '+points.toFixed(1)+' pts':'')
  if(cached){
   if(cached.title.textContent!==label)cached.title.textContent=label
   cached.favorite.textContent=item.star?'★ Saved':'☆ Favorite'
   if(target.children[slot]!==cached.a)target.insertBefore(cached.a,target.children[slot]||null)
   slot++;continue
  }
  let a=document.createElement('article'),p=item.settings,im=document.createElement('img'),title=document.createElement('b'),sub=document.createElement('p'),buttons=document.createElement('div')
  buttons.className='row';im.src=item.url;im.alt=p.label;im.loading='lazy';im.onclick=()=>{$('big').src=item.url;$('viewer').showModal()}
  title.textContent=label
  sub.textContent=item.local?item.file+' · '+p.width+' × '+p.height:[p.width+' × '+p.height,'seed '+p.seed,p.steps+' steps','CFG '+p.cfg,item.seconds+'s',item.file].join(' · ')
  a.append(im,title,sub,buttons)
  function button(text,fn){let b=document.createElement('button');b.textContent=text;b.onclick=fn;buttons.append(b)}
  button(item.star?'★ Saved':'☆ Favorite',()=>{item.star=!item.star;gallery()})
  button('Compare',()=>{switchWorkspace('references');$('refPane').open=true;$('result').value=item.id;draw();$('left').scrollIntoView({block:'center'})})
  let notes=document.createElement('textarea');notes.rows=2;notes.placeholder='Review notes · included in CSV';notes.setAttribute('aria-label','Notes for '+item.file);notes.value=item.notes||'';notes.oninput=()=>item.notes=notes.value;a.append(notes)
  if(!item.local)button('Reuse',()=>{apply({...p,scene:p.positive,style:'',framing:'',lighting:'',frame:'Custom',light:'Custom',mode:'Single image'});window.scrollTo(0,0)})
  if(item.local)button('Remove',()=>{URL.revokeObjectURL(item.url);results.delete(item.id);[...$('result').options].find(o=>o.value===item.id)?.remove();gallery();draw()})
  let link=document.createElement('a');link.className='button';link.href=item.url;link.download=item.file;link.textContent='PNG';buttons.append(link)
  galleryCards.set(item,{a,title,favorite:buttons.firstElementChild})
  target.insertBefore(a,target.children[slot++]||null)
 }
 while(target.childElementCount>slot)target.lastChild.remove()
}
$('sort').onchange=gallery
bind('csv',()=>{
 const cell=v=>{let s=String(v??'');if(/^[=+@\-\t\r]/.test(s))s="'"+s;return '"'+s.replaceAll('"','""')+'"'}
 const keys=Object.keys(base())
 const rows=[['filename','seconds','favorite','notes','points',...regions,...keys],...[...results.values()].map(r=>[r.file,r.seconds,!!r.star,r.notes,score(r).value?.toFixed(2),...regions.map((_,i)=>r.boxes[i]?.join(' ')),...keys.map(k=>r.settings[k])])]
 save('studio-results.csv',rows.map(row=>row.map(cell).join(',')).join('\r\n'))
})
let polling=false
