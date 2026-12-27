// Loaded only by the desktop host. Persist a positive list of fields, never the whole DOM.
const projectFieldsUI=('matchViews studyVisual visualPrompts density hideManga artistAuto artistEyes artistLight artistMin artistLimit partSeed partCount nameCut trigger trainFamily trainPrecision limitMode limitCount skipDuplicates lockSize region cut useLearning autoGenerateTags qualityMethod qualitySeeds qualityPrompts qualityTrigger qualityFace qualityFrame qualityEyes qualityBase sort mixPerson mixScene mixFrame mixLight choices studyName rounds hours owEye owFace owFrame cfgDelta gain influence targetLab projectMemory tagFramingFloor tagLightingFloor tagStyleFloor optMethod apPriority apLocked apAvoid apStrength apPatience apMix').split(' ').concat(Object.keys(sourcesUI).map(k=>'include_'+k)).concat(Object.keys(visualWeights).map(k=>'vis'+k)).concat(projectFields.map(([k])=>'train_'+k))
const draftKeys=['tagSubject','tagFraming','tagLighting','tagStyle','characterTags','seriesTags']
const modelKeys=['model','sampler','scheduler','vae','lora','characterLora']
let projectRev=0,committed='',readyProject=false,closingProject=false,openingProject=false
let assetKeys=new WeakMap(),storedAssets=new Set(),savingProject=null,saveTimer,saveAgain=false
const projectName=()=>val('projectTitle').trim()||'Untitled'
function projectStatus(message,error=false){
 $('projectBadge').textContent=projectName()
 for(const k of ['saveInfo','libraryHint']){
  $(k).textContent=message;$(k).dataset.error=String(error)
 }
}
async function localRequest(route,body='',binary=false){
 const r=await fetch(location.pathname+'projects/'+route,{method:'POST',headers:{'Content-Type':'application/octet-stream'},body})
 if(!r.ok)throw Error(await r.json())
 return binary?r.blob():r.json()
}
// Remember the tab with a real edit or explicit save. Merely browsing tabs
// must not evict a previous recovery revision or create an empty project.
let savedSpace=currentSpace
function captureProject(view=savedSpace){
 const assets=new Map()
 function add(obj,blob,url){
  if(!obj)return null
  if(!assetKeys.has(obj))assetKeys.set(obj,newKey())
  const key=assetKeys.get(obj)
  assets.set(key,{blob,url})
  return key
 }
 const rows=refs.map(r=>({name:r.name,f:r.f,boxes:r.boxes,source:r.source,pageIdentity:r.pageIdentity,detected:r.detected,identity:r.identity,characterScores:r.characterScores,rejected:r.rejected,collection:r.collection,libraryId:r.libraryId,eyeView:r.eyeView,pairChoices:r.pairChoices,fingerprint:r.fingerprint,answer:r.answer,
   caption:styleItems.get(r),characterCaption:characterItems.get(r),scans:scans.get(r),adjusted:corrections.get(r),asset:add(r.file,r.file),type:r.file?.type,modified:r.file?.lastModified}))
 const images=[...results.values()].map(({url,...r})=>({...r,asset:add(results.get(r.id),null,url)}))
 const art={}
 for(const p of book.pages)for(const f of p.panels)if(f.art){
  const b=mgAssets.get(f.art)
  if(!b)throw Error('Missing panel artwork.')
  art[f.art]=[add(b,b),b.type]
 }
 const fields=Object.fromEntries(projectFieldsUI.map(k=>[k,$(k).type==='checkbox'?$(k).checked:val(k)]))
 const imageDraft={values:draftKeys.map(val),include:$('includeNames').checked,selected:[...chosen],view:val('scanView'),filter:val('tagFilter')}
 const data={version:1,styleHistory,loadedEdits,qualityStudy,savedQueries,modules:moduleState(),training:trainingState(),imageDraft,title:projectName(),settings:{...snapshot(),...requestedModels},fields,rows,sources:[...sourceMap],images,art,book,
  selected:[$('reference').selectedIndex,val('result'),refs.indexOf(mixA),refs.indexOf(mixB),mp,mi,ml],
  workspaceTab:view,manga:view==='manga',artist:val('artistFilter'),draft:!$('editMix').hidden,linkedStudy,assets:[...assets.keys()]}
 return {text:JSON.stringify(data),assets}
}
async function persistProject(force=false,close=false){
 if(!readyProject||openingProject)return
 if(savingProject){
  saveAgain=true
  await savingProject
  if(force||close)return persistProject(force,close)
  return
 }
 savingProject=(async()=>{
  do{
   saveAgain=false
   let {text,assets}=captureProject()
   if(text===committed&&!force&&!(close&&projectRev))continue
   const view=(text!==committed||force)?currentSpace:savedSpace
   if(view!==savedSpace)text=captureProject(view).text
   const missing=[...assets].filter(([k])=>!storedAssets.has(k))
   let done=0
   projectStatus('Saving…')
   for(const [id,a] of missing){
    if(done%10===0)projectStatus('Saving images · '+done+' / '+missing.length)
    let blob=a.blob
    if(!blob){
     const r=await fetch(a.url)
     if(!r.ok)throw Error('Cannot read a result image. Check ComfyUI.')
     blob=await r.blob()
    }
    if(blob.size>67108864)throw Error('An image exceeds the 64 MiB project limit.')
    await localRequest('put/'+workspaceID+'/'+id,blob)
    storedAssets.add(id);done++
   }
   projectRev=await localRequest((close?'close/':'save/')+workspaceID+'/'+projectRev,text)
   savedSpace=view;committed=text
   projectStatus('Saved locally · '+new Date().toLocaleTimeString())
  }while(saveAgain&&!close)
 })()
 try{await savingProject}
 catch(e){projectStatus('Save failed · '+e.message,true);throw e}
 finally{savingProject=null}
}
function scheduleProject(){
 if(!readyProject||closingProject||openingProject)return
 clearTimeout(saveTimer)
 saveTimer=setTimeout(()=>persistProject().catch(()=>{}),1300)
}
async function readProject(id,rev,copy=false){
 $('teachCaption').checked=false
 openingProject=true;readyProject=false
 if(!$('library').open)$('library').showModal()
 $('library').inert=true
 try{
  projectStatus('Opening project…')
  await initialModels
  const data=await localRequest('read/'+id+'/'+rev)
  if(data.version!==1)throw Error('Unsupported project version.')
  const blobs=new Map()
  for(const key of data.assets){
   if(blobs.size%10===0)projectStatus('Restoring images · '+blobs.size+' / '+data.assets.length)
   blobs.set(key,await localRequest('get/'+id+'/'+key,'',true))
  }
  const remember=(obj,k)=>{assetKeys.set(obj,k);return obj}
  const next=data.rows.map(({asset,caption,characterCaption,scans:raw,adjusted,type,modified,...r})=>{
   if(asset){
    r.file=remember(new File([blobs.get(asset)],r.name,{type,lastModified:modified}),asset)
    r.signature=r.name+'|'+r.file.size+'|'+modified
   }
   if(caption)styleItems.set(r,caption)
   if(characterCaption)characterItems.set(r,characterCaption)
   if(raw)scans.set(r,raw)
   if(adjusted)corrections.set(r,adjusted)
   return r
  })
  if(!copy){
   workspaceID=id;projectRev=rev;storedAssets=new Set(data.assets)
  }
  $('projectTitle').value=(data.title+(copy?' · recovered':'')).slice(0,80)
  if(data.fields.targetLab==='local'&&!Array.from($('targetLab').options).some(o=>o.value==='local'))$('targetLab').add(new Option('Local measurement profile','local'))
  resetArtist()
  loadedEdits=data.loadedEdits||null
  $('autoGenerateTags').checked=false
  $('projectMemory').checked=true
  for(const key of Object.values(draftGroup))$(key+'Floor').value=15
  for(const k of projectFieldsUI){
   if(!(k in data.fields))continue
   if($(k).type==='checkbox')$(k).checked=data.fields[k]
   else $(k).value=data.fields[k]
  }
  if(!copy){styleHistory=data.styleHistory||[];await refreshArtist()}
  else resetArtist()
  displayMode()
  savedQueries=data.savedQueries||[]
  restoreParts(data.modules)
  if(data.training)selectTraining(data.training.target,data.training.recipes)
  for(const k of modelKeys)if(data.settings[k]&&![...$(k).options].some(o=>o.value===data.settings[k]))requestedModels[k]=data.settings[k]
  apply(data.settings);undo=null
  for(const [key,g] of data.sources)sourceMap.set(key,g)
  for(const {asset,...r} of data.images){
   const b=blobs.get(asset)
   const ext=r.file.split('.').pop().toLowerCase()
   r.url=URL.createObjectURL(b.slice(0,b.size,'image/'+(ext==='jpg'?'jpeg':ext)))
   results.set(r.id,remember(r,asset));$('result').add(new Option(r.file,r.id))
  }
  for(const [key,[asset,type]] of Object.entries(data.art)){
   const b=blobs.get(asset);mgAssets.set(key,remember(b.slice(0,b.size,type),asset))
  }
  const [index,result,a,b,page,panel,layer]=data.selected
  qualityStudy=data.qualityStudy||null
  if(qualityStudy&&qualityStudy.state!=='complete'){
   qualityStudy.state='incomplete'
   qProgress('Restored study. Recover unfinished rendering in Hardware if needed, then choose Rescore.')
  }
  qReport(qualityStudy);qControls()
  refs=next;mixA=refs[a]||null;mixB=refs[b]||null
  book=data.book;mp=page;mi=panel;ml=layer;linkedStudy=data.linkedStudy
  $('result').value=result
  refreshRefs(index);$('artistFilter').value=data.artist;rebuild();referenceSummary()
  if(data.imageDraft){
   const d=data.imageDraft
   $('scanView').value=d.view;$('tagFilter').value=d.filter
   renderScan();chosen=new Set(d.selected);renderScan()
   draftKeys.forEach((k,i)=>$(k).value=d.values[i])
   $('includeNames').checked=d.include
   if(d.values.some(Boolean))$('saveTags').disabled=$('useDraftTags').disabled=false
  }
  $('editMix').hidden=!data.draft;mixReview();refreshMix()
  $('limitLabel').style.display=$('limitMode').selectedIndex?'':'none'
  const tab=spaceTabs.some(t=>t.dataset.space===data.workspaceTab)?data.workspaceTab:(data.manga?'manga':'generate')
  savedSpace=tab;switchWorkspace(tab,{restore:true});update();draw();gallery()
  $('library').close()
  readyProject=true;openingProject=false
  await persistProject(true)
 }catch(e){
  if(!readyProject){
   $('library').close()
   projectStatus('Open failed · '+e.message,true)
   if(!projectRev&&!refs.length&&!results.size){
    committed=captureProject().text;readyProject=true
   }
  }
  throw e
 }finally{openingProject=false;$('library').inert=false}
}
async function showLibrary(startup=false){
 const rows=await localRequest('list')
 const latest=new Map()
 for(const r of rows)if(!latest.has(r.id))latest.set(r.id,r)
 const interrupted=[...latest.values()].some(r=>!r.clean)
 if(startup&&(!interrupted||location.hash||document.querySelector('dialog[open]')))return
 $('libraryName').value=val('projectTitle')
 $('libraryHint').textContent=interrupted?'Open or interrupted projects are marked below. Recover only if the original window is closed.':$('saveInfo').textContent
 const list=$('localList');list.replaceChildren()
 if(!rows.length)list.textContent='No saved projects yet. Start editing or choose Save now.'
 for(const r of latest.values()){
  const row=document.createElement('article'),title=document.createElement('strong'),buttons=document.createElement('div')
  buttons.className='row';title.textContent=r.title+(r.id===workspaceID?' · current':!r.clean?' · open or interrupted':'')
  row.append(title,document.createElement('br'),new Date(r.stamp*1000).toLocaleString(),buttons)
  function button(text,fn){
   const el=document.createElement('button');el.textContent=text
   el.onclick=async()=>{try{await fn()}catch(e){projectStatus(e.message,true)}}
   buttons.append(el)
  }
  const open=(rev,copy)=>{
   if(readyProject&&!projectRev&&!savingProject&&captureProject().text===committed&&!importing&&!sourceBusy&&!scanning)return readProject(r.id,rev,copy)
   window.open(location.pathname+'#workspace-'+r.id+'-'+rev+(copy?'-copy':''),'_blank')
  }
  if(r.id!==workspaceID)button(r.clean?'Open':'Recover',()=>open(r.rev,false))
  const previous=rows.filter(p=>p.id===r.id&&p.rev<r.rev).sort((a,b)=>b.rev-a.rev)[0]
  if(previous)button('Previous as copy',()=>open(previous.rev,true))
  const history=document.createElement('details'),summary=document.createElement('summary'),body=document.createElement('div')
  summary.textContent='Versions and storage';history.append(summary,body);row.append(history)
  history.ontoggle=async()=>{
   if(!history.open)return
   try{
    body.replaceChildren()
    const data=await localRequest('storage/'+r.id+'/'+r.rev)
    const note=document.createElement('p'),keep=document.createElement('input')
    note.textContent=(data.size/1048576).toFixed(1)+' MiB in images · '+(data.unused/1048576).toFixed(1)+' MiB unused for over a day. Cleanup makes space reusable within the library.'
    const label=document.createElement('label');label.textContent='Recent saves to keep'
    Object.assign(keep,{type:'number',min:2,max:50,value:data.keep,required:true})
    label.append(keep);body.append(note,label)
    function edit(title,change,warning){
     const b=document.createElement('button');b.textContent=title
     b.onclick=async()=>{try{
      if(!keep.reportValidity())return
      const extra=change()
      if(!extra)return
      if((warning||+keep.value<data.keep)&&!confirm('Apply changes and prune older unpinned versions outside the limit?'))return
      await localRequest('history/'+r.id+'/'+r.rev,JSON.stringify({keep:+keep.value,...extra}))
      await showLibrary()
     }catch(e){projectStatus(e.message,true)}}
     body.append(b)
    }
    edit('Apply retention',()=>({}))
    edit('Clean unused images',()=>({cleanup:true}),true)
    for(const version of rows.filter(v=>v.id===r.id).sort((a,b)=>b.rev-a.rev)){
     const pin=data.pins[version.rev],description=document.createElement('p')
     description.textContent='v'+version.rev+' · '+new Date(version.stamp*1000).toLocaleString()+(pin?' · '+pin:'')
     body.append(description)
     edit(pin?'Unpin':'Name restore point',()=>{
      const name=pin?'':prompt('Name this restore point')
      return pin||name?.trim()?{name,pin:version.rev}:null
     },!!pin)
     const restore=document.createElement('button');restore.textContent='Restore as copy'
     restore.onclick=()=>Promise.resolve(open(version.rev,true)).catch(e=>projectStatus(e.message,true));body.append(restore)
    }
   }catch(e){body.textContent=e.message}
  }
  if(r.id!==workspaceID)button('Delete',async()=>{
   if(confirm('Delete all local versions, restore points and images for “'+r.title+'”? Close other windows using this project first. Original files are unaffected.')){
    await localRequest('delete/'+r.id+'/'+r.rev);await showLibrary()
   }
  })
  list.append(row)
 }
 if(!$('library').open)$('library').showModal()
}
async function saveWorkspace(copy=false){
 if(openingProject||!readyProject)return
 if(savingProject)await savingProject.catch(()=>{})
 if(copy){
  if(active||scanning||importing||sourceBusy)throw Error('Wait for the active task before making a copy.')
  if(projectRev){
   try{await localRequest('close/'+workspaceID+'/'+projectRev,committed)}catch{/* A stale window can still fork its edits. */}
  }
  workspaceID=newKey();resetArtist();projectRev=0;storedAssets.clear();committed=''
  if(val('libraryName')===val('projectTitle'))$('libraryName').value=(projectName().slice(0,72)+' · copy')
 }
 if($('library').open)$('projectTitle').value=val('libraryName').trim()||'Untitled'
 styleState();await persistProject(true)
 if($('library').open)await showLibrary()
}
window.finishProject=async()=>{
 if(!readyProject||openingProject||importing||scanning||sourceBusy||checking||healthBusy||visualBusy||indexBusy||compareBusy){window.closeResult='Wait for the current import, scan or project operation to finish.';return}
 closingProject=true;clearTimeout(saveTimer)
 try{
  if($('library').open&&val('libraryName').trim())$('projectTitle').value=val('libraryName').trim()
  while(polling)await new Promise(resolve=>setTimeout(resolve,100))
  await poll()
  await persistProject(false,true);window.closeResult='ok'
 }catch(e){closingProject=false;window.closeResult=e.message}
}
for(const k of modelKeys)$(k).addEventListener('change',()=>delete requestedModels[k])
$('openLibrary').hidden=$('projectStrip').hidden=false
$('openLibrary').onclick=$('projectBadge').onclick=()=>showLibrary().catch(e=>projectStatus(e.message,true))
$('dismissLibrary').onclick=()=>$('library').close()
$('library').addEventListener('cancel',e=>{if(openingProject)e.preventDefault()})
$('blankWorkspace').onclick=()=>window.open(location.pathname+'#blank','_blank')
$('quickSave').onclick=$('saveWorkspace').onclick=()=>saveWorkspace().catch(e=>projectStatus(e.message,true))
$('copyWorkspace').onclick=()=>saveWorkspace(true).catch(e=>projectStatus(e.message,true))
window.addEventListener('keydown',e=>{if(e.ctrlKey&&e.key.toLowerCase()==='s'){e.preventDefault();$('quickSave').click()}})
for(const type of ['input','change','click','pointerup'])document.addEventListener(type,scheduleProject)
setInterval(()=>{if(readyProject&&!closingProject&&!savingProject)persistProject().catch(()=>{})},12000)
async function startProjects(){
 const target=/^#workspace-([a-f0-9]{32})-(\d+)(-copy)?$/.exec(location.hash)
 if(target)return readProject(target[1],Number(target[2]),!!target[3])
 const initial=captureProject()
 await initialModels
 const blank=JSON.parse(initial.text)
 for(const k of modelKeys)blank.settings[k]=val(k)
 committed=JSON.stringify(blank)
 readyProject=true;projectStatus('Autosave on · local only')
 await showLibrary(true)
}
startProjects().catch(e=>projectStatus('Project library · '+e.message,true))
