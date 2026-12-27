// Store already-compressed images directly, reading only one chunk at a time for CRC.
async function crcBlob(blob){
  let crc=-1
  for(let i=0;i<blob.size;i+=1048576){
   const bytes=new Uint8Array(await blob.slice(i,i+1048576).arrayBuffer())
   for(let j=0;j<bytes.length;j++)crc=(crc>>>8)^crcLookup[(crc^bytes[j])&255]
  }
  return (~crc)>>>0
}
async function projectZip(files){
 const encode=new TextEncoder(),parts=[],index=[]
 let offset=0,indexSize=0
 if(files.length>65535)throw Error('Split into smaller projects.')
 for(const [path,blob] of files){
  if(offset+blob.size>0xff000000)throw Error('Split into ZIPs under 4 GiB.')
  const name=encode.encode(path)
  const crc=await crcBlob(blob)
  const local=new DataView(new ArrayBuffer(30)),center=new DataView(new ArrayBuffer(46))
  local.setUint32(0,0x04034b50,true);local.setUint16(4,20,true);local.setUint16(12,33,true)
  local.setUint32(14,crc,true);local.setUint32(18,blob.size,true);local.setUint32(22,blob.size,true);local.setUint16(26,name.length,true)
  center.setUint32(0,0x02014b50,true);center.setUint16(4,20,true)
  new Uint8Array(center.buffer).set(new Uint8Array(local.buffer,4),6)
  center.setUint32(42,offset,true);parts.push(local.buffer,name,blob);index.push(center.buffer,name)
  offset+=30+name.length+blob.size;indexSize+=46+name.length
 }
 const end=new DataView(new ArrayBuffer(22));end.setUint32(0,0x06054b50,true)
 end.setUint16(8,files.length,true);end.setUint16(10,files.length,true);end.setUint32(12,indexSize,true);end.setUint32(16,offset,true)
 return new Blob([...parts,...index,end.buffer],{type:'application/zip'})
}
/* TRAINER */
const trainerGuide="PRIVATE TRAINING PROJECT\n\nThis ZIP includes original images with embedded metadata. Keep it separate from the public Studio release.\nExtract the archive. Review the files, captions and training.json. Holdout is for manual comparison only.\nCheck the folder layout, captions and duplicates on any computer with Python 3.10+ by running\n\npython train_project.py\n\nFor actual training install https://github.com/kohya-ss/sd-scripts and its dependencies on a compatible GPU computer. Activate its Python environment. Use a compatible local checkpoint from the selected family. From this project directory run\n\npython train_project.py --sd-scripts \"PATH_TO_SD_SCRIPTS\" --checkpoint \"PATH_TO_BASE.safetensors\"\n\nReview the device and arguments. Repeat the command with --start to launch one GPU training process. Output goes into a new runs directory. Training can download tokenizer files. Exact memory requirements depend on the model and settings. Do not run scripts from untrusted archives.\n"
async function buildProject(){
 const settings={target:trainingTarget,trigger:val('trigger').trim(),family:val('trainFamily'),precision:val('trainPrecision')}
 for(const [id] of projectFields){
  const k='train_'+id
  if(!$(k).reportValidity())throw Error('Check '+id)
  settings[id]=num(k)
 }
 const trigger=settings.trigger
 const other=recipes[trainingTarget==='style'?'character':'style']
 if(trigger&&canon(trigger)===canon(other.trigger))throw Error('Use different triggers for style and character.')
 if(trigger.includes(','))throw Error('Choose a single trigger without commas.')
 if(other.trainFamily!==settings.family&&refs.some(r=>((trainingTarget==='style'?characterItems:styleItems).get(r)?.role==='train'))&&!confirm('The two training targets use different checkpoint families. They may be incompatible in one mix. Export anyway?'))throw Error('Export canceled. Review the checkpoint families.')
 let files=[],n=0,trainingCount=0
 for(const r of refs){
  const row=projectItems.get(r)
  if(!row||row.role==='skip')continue
  const ext=r.file.name.split('.').pop().toLowerCase()
  if(!['png','jpg','jpeg','webp'].includes(ext))throw Error('Unsupported image format')
  const stem=row.role+'/'+String(++n).padStart(5,'0')
  files.push([stem+'.'+ext,r.file])
  let caption=row.caption.trim()
  if(row.role==='train'){
   if(!caption)throw Error('Missing caption for '+r.name)
   trainingCount++
   if(trigger)caption=[trigger,...caption.split(',').map(t=>t.trim()).filter(t=>t&&t!==trigger)].join(', ')
  }
  if(caption)files.push([stem+'.txt',new Blob([caption+'\n'])])
 }
 if(!trainingCount)throw Error('Assign at least one captioned training image.')
 let guide=trainerGuide
 if($('atEnabled').checked){
  settings.adaptive=adaptiveSettings(settings,n-trainingCount)
  files.push(['vision.py',new Blob([visionScript])])
  guide=guide.replace('Holdout is for manual comparison only.','The last holdouts are reserved for a final independent check.').replace('From this project directory run','Install onnxruntime Pillow numpy in the trainer environment. Start ComfyUI locally with an empty queue and the checkpoint inside models/checkpoints. The check downloads verified face and eye detectors. From this project directory run').replace('"PATH_TO_BASE.safetensors"','"PATH_TO_BASE.safetensors" --comfy-root "PATH_TO_COMFYUI"').replace('one GPU training process','adaptive training').concat('\nOpen runs/adaptive-…/report.json in Studio to review the best checkpoint. Rerun the same command to resume from completed rounds if enabled. Temporary previews use ComfyUI storage.\n')
 }
 files.push(['training.json',new Blob([JSON.stringify(settings,null,2)])],['train_project.py',new Blob([trainingScript])],['README.txt',new Blob(['Target · '+settings.target+'\nTrigger · '+(trigger||'none')+'\n\n',guide])])
 return projectZip(files)
}
bind('projectExport',async()=>{
 $('trainTarget').disabled=$('projectExport').disabled=true;$('projectMessage').textContent='Packing locally…'
 try{
  const blob=await buildProject(),a=document.createElement('a')
  a.href=URL.createObjectURL(blob);a.download='private-'+trainingTarget+'-lora.zip';a.click()
  setTimeout(()=>URL.revokeObjectURL(a.href),60000)
  $('projectMessage').textContent='Download requested. Keep this project private.'
 }catch(e){$('projectMessage').textContent=e.message}
 finally{$('trainTarget').disabled=$('projectExport').disabled=false}
})
function handheld(on){
 document.body.classList.toggle('handheld',on)
 $('touchMode').setAttribute('aria-pressed',String(on))
 $('touchMode').textContent=on?'Handheld ✓':'Handheld'
}
$('touchMode').onclick=()=>handheld(!document.body.classList.contains('handheld'))
handheld(!!window.matchMedia?.('(pointer: coarse) and (max-height: 900px)').matches)

const sourceMap=new Map()
let sourceBusy=false,haltSource=false
function styleState(){
 $('styleState').textContent=(val('projectTitle').trim()||'My style')+' · '+refs.length+' references · '+sourceMap.size+' galleries. Style ZIPs include original files and private annotations.'
}
$('projectTitle').oninput=styleState
$('freshProject').onclick=()=>window.open(location.pathname+'#sources','_blank','noopener,noreferrer')
$('galleryKey').oninput=()=>$('keyState').textContent=val('galleryKey')?'Key entered · used for nhentai metadata only':'No key entered'
$('forgetKey').onclick=()=>{$('galleryKey').value='';$('galleryKey').oninput()}
window.addEventListener('pagehide',()=>$('forgetKey').click())
let mixA=null,mixB=null,mixVersion=0
function refreshMix(){
 if(!refs.includes(mixA))mixA=null
 if(!refs.includes(mixB))mixB=null
 $('sceneFile').textContent=mixA?.name||'No scene yet'
 $('personFile').textContent=mixB?.name||'No character yet'
 $('makeDraft').disabled=!(mixA&&mixB&&mixA!==mixB)
 if(!$('editMix').hidden&&!$('makeDraft').disabled)return
 $('mixStatus').textContent=!mixA?'Select the scene in Reference and assign it first.':!mixB||mixA===mixB?'Choose a different reference and assign it as the character.':'Ready. Build draft uses the cutoff in Image tagger.'
 if($('makeDraft').disabled)$('editMix').hidden=true
}
function setMix(key){
 const r=selectedRef()
 if(key&&!r?.file){$('mixStatus').textContent='Select an image file first. A gallery link alone has no pixels to analyze.';return}
 if(key===1)mixA=r;else if(key===2)mixB=r;else mixA=mixB=null
 mixVersion++;$('editMix').hidden=true;refreshMix()
}
$('assignScene').onclick=()=>setMix(1);$('assignPerson').onclick=()=>setMix(2);$('resetMix').onclick=()=>setMix(0)
async function originalText(file){
 if(!/\.png$/i.test(file.name))return ''
 const data=new Uint8Array(await file.slice(0,8388608).arrayBuffer())
 if(data.length<12||data[0]!==137)return ''
 const view=new DataView(data.buffer),decoder=new TextDecoder()
 for(let i=8;i+12<=data.length;){
  let n=view.getUint32(i),end=i+8+n
  if(end+4>data.length)break
  if(decoder.decode(data.subarray(i+4,i+8))==='tEXt'&&n<1000000){
   const text=decoder.decode(data.subarray(i+8,end)),idx=text.indexOf('\0'),name=text.slice(0,idx),value=text.slice(idx+1)
   if(name==='parameters')return value.split(/\n(?:Negative prompt:|Steps:)/)[0].slice(0,8000)
   if(name==='prompt')try{
    const graph=JSON.parse(value),sampler=Object.values(graph).find(x=>x?.class_type==='KSampler')
    const tag=graph[sampler.inputs.positive[0]].inputs.text
    if(typeof tag==='string')return tag.slice(0,8000)
   }catch{}
  }
  i=end+4
 }
 return ''
}
function draftParts(a,b,cut){
 const sorted=o=>Object.keys(o).filter(t=>o[t]>=cut).sort((x,y)=>o[y]-o[x])
 const frame=frameTag
 const looks=/^(?:[a-z_]+_(?:hair|eyes)|hairclip|hair_ornament|bangs|twintails|braid|ponytail|glasses|freckles|earrings|sidelocks|hairband|hair_ribbon|heterochromia)$/
 const traits=sorted(b).filter(t=>looks.test(t)&&!/(closed|wide|looking|glowing|empty|heart|star|rolling|between|covering|crossed|tears|shaded|blank)/.test(t))
 const context=sorted(a)
 return [traits,context.filter(t=>!frame.test(t)&&(groupTag(t)==='Setting'||/^(smile|blush|looking_at_viewer|half-closed_eyes|closed_eyes|open_mouth|closed_mouth|parted_lips|sitting|standing|frown|wink|palm_tree|rock|sand|cloud|grass|tree|flowers|snow|ocean|sun)$/.test(t))),context.filter(t=>frame.test(t)),context.filter(t=>groupTag(t)==='Lighting & effects'&&!/eye|hair/.test(t))]
}
function mixReview(){
 $('mixReview').value=[val('mixPerson'),val('mixScene')].map(x=>x.trim()).filter(Boolean).join(', ')
}
$('mixPerson').oninput=$('mixScene').oninput=mixReview
$('makeDraft').onclick=async()=>{
 const a=mixA,b=mixB,ver=++mixVersion
 if(!a||!b||a===b)return
 $('editMix').hidden=true;$('makeDraft').disabled=true
 try{
  if(active||scanning)throw Error('Wait for the current render or analysis to finish, then build your draft.')
  $('mixStatus').textContent='Reading scene and character locally…'
  const original=await originalText(a.file).catch(()=>'')
  await analyzeItem(a,false);await analyzeItem(b,false)
  if(ver!==mixVersion||!refs.includes(a)||!refs.includes(b))return
  const scores=r=>($('useLearning').checked&&corrections.get(r))||scans.get(r).full
  const parts=draftParts(scores(a),scores(b),num('cut')/100)
  ;['mixPerson','mixScene','mixFrame','mixLight'].forEach((k,i)=>$(k).value=parts[i].map(spelling).join(', '))
  $('embeddedText').textContent=original||'No supported embedded PNG prompt found. JPEG and WebP use inferred tags.'
  $('mixStatus').textContent=(original?'Embedded prompt available below for comparison. ':'No supported prompt found. ')+'Draft inferred from pixels at '+num('cut')+'% cutoff. Review missing or incorrect details.'
  mixReview();$('editMix').hidden=false
 }catch(e){$('mixStatus').textContent=e.message}
 finally{if(ver===mixVersion)$('makeDraft').disabled=false}
}
$('applyMix').onclick=()=>{
 mixReview()
 if(!val('mixPerson').trim()){ $('mixStatus').textContent='Add character details before applying.';return }
 undo=snapshot();$('scene').value=val('mixReview')
 for(const [field,mode,src] of [['framing','frame','mixFrame'],['lighting','light','mixLight']]){
  if(val(src).trim()){$(mode).value='Custom';$(field).value=val(src)}
 }
 update();switchWorkspace('generate');$('scene').focus();$('mixStatus').textContent='Draft applied. Check Subject and setting, then Review batch. No image has started.'
}

const onlineGalleries=new Map()
let pageTicket=0,onlinePreview=null
function pickList(){
 const el=$('onlineGallery'),prev=el.value
 el.replaceChildren()
 for(const [id,row] of onlineGalleries)el.add(new Option(row.title,id))
 if(onlineGalleries.has(prev))el.value=prev
 $('onlineDesk').hidden=!el.options.length
 listPages()
}
function clearPreview(){
 pageTicket++
 if(onlinePreview)URL.revokeObjectURL(onlinePreview.url)
 onlinePreview=null;$('onlineImage').removeAttribute('src');$('onlineImage').hidden=true
 $('onlineUse').disabled=true;$('onlineNotice').textContent=''
}
function listPages(){
 const row=onlineGalleries.get(val('onlineGallery')),p=$('onlinePage'),prev=p.value
 p.replaceChildren()
 if(!row)return
 for(const n of [...row.pages.keys()].sort((a,b)=>a-b))p.add(new Option('Page '+n,String(n)))
 if(row.pages.has(+prev))p.value=prev
 $('onlineSummary').textContent=row.pages.size+' of '+row.count+' pages indexed · '+row.status
 p.disabled=$('onlineShow').disabled=!p.options.length
}
$('onlineGallery').onchange=()=>{clearPreview();$('onlinePage').replaceChildren();listPages()}
$('onlinePage').onchange=clearPreview
async function indexGallery(g,id,url,pages){
 const row={url,title:g.site+' #'+g.id+' · '+g.title,count:g.count,pages:new Map(pages.map(p=>[p.number,p.handle])),status:'Scanning…'}
 clearPreview();onlineGalleries.set(id,row);pickList()
 try{
  if(g.site==='E-Hentai'){
   for(let index=0;index<Math.ceil(g.count/20)&&row.pages.size<g.count;index++){
    if(haltSource)break
    let numbers
    try{({numbers}=await api('galleryIndex',{url,index}))}
    catch(e){
     if(haltSource||!e.message.includes('unavailable'))throw e
     row.status='Connection interrupted · retrying once';if(val('onlineGallery')===id)listPages()
     await new Promise(resolve=>setTimeout(resolve,2500))
     if(haltSource)break
     ;({numbers}=await api('galleryIndex',{url,index}));row.status='Scanning…'
    }
    const before=row.pages.size
    for(const n of numbers)if(Number.isInteger(n)&&n>0&&n<=g.count)row.pages.set(n,null)
    if(row.pages.size===before)break
    if(val('onlineGallery')===id)listPages()
    $('sourceMsg').textContent=id+' · '+row.pages.size+' of '+g.count+' pages indexed'
   }
  }
  row.status=haltSource?'Scan stopped':row.pages.size===g.count?'Ready':'Partial list · add the link again to retry'
 }catch(err){row.status=err.message;throw err}
 finally{if(val('onlineGallery')===id)listPages()}
 return row.pages.size
}
async function previewPage(){
 const id=val('onlineGallery'),row=onlineGalleries.get(id),number=num('onlinePage')
 if(!row?.pages.has(number))return
 clearPreview();const ticket=pageTicket
 $('onlineNotice').textContent='Loading page '+number+'…'
 try{
  const handle=row.pages.get(number)
  const {content,extension}=await (handle?api('galleryPage',{handle}):api('galleryPreview',{url:row.url,number}))
  if(ticket!==pageTicket)return
  const file=new File([Uint8Array.from(atob(content),c=>c.charCodeAt(0))],id+'-'+number+'.'+extension,{type:'image/'+(extension==='jpg'?'jpeg':extension),lastModified:0})
  const url=URL.createObjectURL(file)
  onlinePreview={file,url,id,number}
  const im=await getImage(url)
  if(ticket!==pageTicket)return
  if(im.naturalWidth*im.naturalHeight>40000000)throw Error('Image too large.')
  $('onlineImage').src=url;$('onlineImage').hidden=false
  $('onlineNotice').textContent='Online · page '+number+' · '+im.naturalWidth+' × '+im.naturalHeight
  $('onlineUse').disabled=false
 }catch(e){if(ticket===pageTicket){clearPreview();$('onlineNotice').textContent='Preview unavailable. '+e.message}}
}
$('onlineShow').onclick=previewPage
for(const [id,delta] of [['onlinePrev',-1],['onlineNext',1]])$(id).onclick=()=>{
 const p=$('onlinePage'),i=p.selectedIndex+delta
 if(i>=0&&i<p.options.length){p.selectedIndex=i;previewPage()}
}
bind('onlineUse',async()=>{
 if(!onlinePreview||importing)return
 const {file,id,number}=onlinePreview,stem=id+'-'+number
 let row=refs.find(r=>r.pageIdentity===stem)
 if(!row){
  await addFiles([file])
  row=refs.find(r=>r.file===file)
  if(!row){$('onlineNotice').textContent='Could not add this page. Check the reference limit and file type.';return}
  row.source=id;row.pageIdentity=stem
 }
 refreshRefs(refs.indexOf(row))
 $('onlineNotice').textContent='Selected page '+number+' in Reference. '+refs.length+' references in this project.'
})

function showSources(){
 refreshArtists()
 const holder=$('sourceList');holder.replaceChildren()
 for(const [id,g] of sourceMap){
  const entry=document.createElement('details'),summary=document.createElement('summary')
  summary.textContent=g.site+' #'+g.id+' · '+g.title+' · '+g.count+' files · '+refs.filter(r=>r.source===id).length+' linked images'
  const tags=document.createElement('p');tags.textContent=g.tags.join(' · ')
  const b=document.createElement('button');b.textContent='Attach local images'
  b.onclick=()=>{
   const input=document.createElement('input');input.type='file';input.multiple=true;input.accept='image/png,image/webp,image/jpeg'
   input.onchange=async()=>{const files=[...input.files];await addFiles(files);for(const r of refs)if(files.includes(r.file))r.source=id;showSources();rebuild();referenceSummary();draw();gallery()}
   input.click()
  }
  entry.append(summary,tags,b);holder.append(entry)
 }
 styleState()
}
function spread(pages,n){
 n=Math.min(n,pages.length)
 return Array.from({length:n},(_,i)=>pages[n===1?0:Math.round(i*(pages.length-1)/(n-1))])
}
$('stopSource').onclick=()=>{haltSource=true}
bind('joinSource',async()=>{
 if(sourceBusy||importing)throw Error('An import is in progress.')
 const links=[...new Set(val('sourceLinks').split(/\r?\n/).map(s=>s.trim()).filter(Boolean))]
 if(!links.length)throw Error('Paste a gallery link first.')
 sourceBusy=true;haltSource=false;$('stopSource').disabled=false
 const controls=['joinSource','loadStyle','saveStyle','clear','projectTitle','pageCount']
 controls.forEach(k=>$(k).disabled=true)
 const messages=[]
 try{
  for(const [index,url] of links.entries()){
   if(haltSource)break
   try{
    $('sourceMsg').textContent='Checking gallery '+(index+1)+' of '+links.length
    const args={url}
    if(/^https:\/\/nhentai\.net\/g\//i.test(url))args.apiKey=val('galleryKey').trim()
    let data
    try{data=await api('gallerySource',args)}
    catch(e){
     if(haltSource||!e.message.includes('unavailable'))throw e
     $('sourceMsg').textContent='Temporary connection issue. Retrying gallery '+(index+1)+' once…'
     await new Promise(resolve=>setTimeout(resolve,2500))
     if(haltSource)break
     data=await api('gallerySource',args)
    }
    const {pages,...g}=data,id=g.site+'-'+g.id
    sourceMap.set(id,g);showSources()
    const indexed=await indexGallery(g,id,url,pages)
    if(g.site==='E-Hentai'&&indexed&&!haltSource&&$('matchOnImport').checked){await api('pageEnqueue',{link:url});pageWorking=true}
    let added=0
    for(const page of spread(pages,num('pageCount'))){
     if(haltSource||refs.length>=referenceLimit())break
     const stem=id+'-'+page.number
     if(refs.some(r=>r.pageIdentity===stem))continue
     $('sourceMsg').textContent='Reading '+id+' · page '+page.number
     const {content,extension}=await api('galleryPage',{handle:page.handle})
     const bytes=Uint8Array.from(atob(content),c=>c.charCodeAt(0))
     const file=new File([bytes],stem+'.'+extension,{type:'image/'+(extension==='jpg'?'jpeg':extension),lastModified:0})
     await addFiles([file])
     $('clear').disabled=true
     const row=refs.find(r=>r.file===file)
     if(row){row.source=id;row.pageIdentity=stem;added++}
    }
    messages.push(id+' · '+indexed+' pages indexed · '+added+' references added'+(!indexed?' · attach local images':''))
   }catch(e){messages.push('Link '+(index+1)+' · '+e.message+' Any previously indexed pages are still available.')}
  }
 }finally{
  controls.forEach(k=>$(k).disabled=false);$('stopSource').disabled=true;sourceBusy=false;showSources();rebuild();referenceSummary();draw();gallery()
  $('sourceMsg').textContent=(haltSource?'Stopped. ':'')+messages.join(' / ')
 }
})
// Style archives are uncompressed Studio ZIPs. Slice entries without extracting paths to disk.
async function styleZip(){
 const files=[],rows=refs.map((r,i)=>{
  const file=r.file,entry=file?'images/'+i+'.'+file.name.split('.').pop().toLowerCase():null
  if(file)files.push([entry,file])
  return {entry,name:r.name,modified:file?.lastModified,f:r.f,boxes:r.boxes,source:r.source,pageIdentity:r.pageIdentity,caption:styleItems.get(r),characterCaption:characterItems.get(r),detected:r.detected,identity:r.identity,characterScores:r.characterScores,rejected:r.rejected,collection:r.collection,libraryId:r.libraryId,eyeView:r.eyeView,pairChoices:r.pairChoices,answer:r.answer,scans:scans.get(r),adjusted:corrections.get(r)}
 })
 const manifest={version:1,training:trainingState(),title:val('projectTitle'),sources:[...sourceMap.values()],rows,weights:regions.map((_,i)=>num('r'+i)),metrics:props.map((_,i)=>num('m'+i))}
 files.unshift(['style.json',new Blob([JSON.stringify(manifest)])])
 return projectZip(files)
}
bind('saveStyle',async()=>{
 if(importing||sourceBusy||scanning)throw Error('Finish the current analysis or import first.')
 $('saveStyle').disabled=true
 try{
  const blob=await styleZip(),a=document.createElement('a')
  a.href=URL.createObjectURL(blob);a.download=(val('projectTitle').replace(/[^a-z0-9_-]+/gi,'-')||'style')+'.studio.zip'
  a.click();setTimeout(()=>URL.revokeObjectURL(a.href),60000)
 }finally{$('saveStyle').disabled=false}
})
async function readArchive(file,manifestName){

 const entries=new Map(),decode=new TextDecoder()
 let at=0
 while(at+30<=file.size){
  const h=new DataView(await file.slice(at,at+30).arrayBuffer())
  if(h.getUint32(0,true)!==0x04034b50)break
  if(h.getUint16(6,true)||h.getUint16(8,true))throw Error('Choose an unmodified Studio ZIP.')
  const size=h.getUint32(18,true),n=h.getUint16(26,true),extra=h.getUint16(28,true)
  if(n>100||entries.size>=65535)throw Error('Invalid entry.')
  const path=decode.decode(await file.slice(at+30,at+30+n).arrayBuffer())
  at+=30+n+extra
  if(at+size>file.size||entries.has(path)||!(/^(style\.json|chapter\.json|images\/\d+\.(png|jpe?g|webp))$/i.test(path)))throw Error('Unexpected style entry.')
  const blob=file.slice(at,at+size)
  if((await crcBlob(blob))!==h.getUint32(14,true))throw Error('Damaged project file.')
  entries.set(path,blob);at+=size
 }
 const header=entries.get(manifestName)
 if(!header||header.size>64000000)throw Error('Choose the correct Studio ZIP type.')
 return entries
}
async function openStyle(file){
 if(refs.length||sourceMap.size||importing||sourceBusy)throw Error('Open a new workspace first so the styles stay separate.')
 const entries=await readArchive(file,'style.json')
 const manifest=entries.get('style.json')
 if(!manifest||manifest.size>64000000)throw Error('Select a Studio style project ZIP.')
 const m=JSON.parse(await manifest.text())
 if(m.version!==1||!Array.isArray(m.rows)||!Array.isArray(m.sources)||m.rows.length>referenceLimit())throw Error('Check the project version and reference limit.')
 const next=m.rows.map(r=>{
  if(!r.f?.[0]||!Object.values(r.f).every(a=>Array.isArray(a)&&a.length===8&&a.every(Number.isFinite)))throw Error('Bad region data.')
  const row={name:String(r.name),f:r.f,boxes:r.boxes||{},source:r.source,pageIdentity:r.pageIdentity,detected:r.detected,identity:r.identity,characterScores:r.characterScores,rejected:r.rejected,collection:r.collection,libraryId:r.libraryId,eyeView:r.eyeView,pairChoices:r.pairChoices,answer:r.answer}
  if(r.entry){
   const blob=entries.get(r.entry)
   if(!blob)throw Error('Missing image in archive.')
   const ext=r.entry.split('.').pop()
   row.file=new File([blob],row.name,{type:'image/'+(ext==='jpg'?'jpeg':ext),lastModified:r.modified})
   row.signature=row.name+'|'+blob.size+'|'+row.file.lastModified
  }
  if(r.caption)styleItems.set(row,r.caption)
  if(r.characterCaption)characterItems.set(row,r.characterCaption)
  if(r.scans)scans.set(row,r.scans)
  if(r.adjusted)corrections.set(row,r.adjusted)
  return row
 })
 if(m.sources.some(g=>!Array.isArray(g.tags))||!Array.isArray(m.weights)||!Array.isArray(m.metrics))throw Error('Invalid profile data.')
 if(refs.length||sourceMap.size||importing||sourceBusy)throw Error('Open this in a new empty project.')
 for(const g of m.sources)sourceMap.set(g.site+'-'+g.id,g)
 $('projectTitle').value=String(m.title||'My style')
 for(const [k,list] of [['r',m.weights],['m',m.metrics]])list.forEach((v,i)=>{if($(k+i)&&Number.isFinite(v))$(k+i).value=v})
 refs=next;selectTraining(m.training?.target,m.training?.recipes||{});refreshRefs();showSources()
}
bind('loadStyle',()=>$('styleFile').click())
$('styleFile').onchange=async e=>{
 try{if(e.target.files[0])await openStyle(e.target.files[0])}catch(err){note(err.message)}finally{e.target.value=''}
}

function artists(g){return (g?.tags||[]).filter(t=>typeof t==='string'&&t.startsWith('artist:')).map(t=>t.slice(7))}
function groupRefs(){
 const artist=val('artistFilter')
 return artist?refs.filter(r=>artists(sourceMap.get(r.source)).includes(artist)):refs
}
function refreshArtists(){
 const el=$('artistFilter'),prev=el.value
 const options=[...new Set([...sourceMap.values()].flatMap(artists))].sort()
 el.replaceChildren(new Option('Whole project',''))
 for(const name of options)el.add(new Option(name,name))
 if(options.includes(prev))el.value=prev
 $('artistGroup').hidden=!options.length
}
$('artistFilter').onchange=()=>{rebuild();referenceSummary();draw();gallery();renderScan(true)}
