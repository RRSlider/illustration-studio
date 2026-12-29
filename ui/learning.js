let artistSeq=0,artistDelay,artistOptions=[],artistIndex=-1,artistWaiting=null
const artistInput=$('findArtist'),artistList=$('artistList')
function closeArtists(){
 clearTimeout(artistDelay);artistSeq++;artistIndex=-1;artistOptions=[]
 artistList.hidden=true;artistList.replaceChildren()
 artistInput.setAttribute('aria-expanded','false');artistInput.removeAttribute('aria-activedescendant')
}
function chooseArtist(row){
 if(!row)return
 closeArtists()
 if($('batchLinks').disabled||batchBusy){
  artistWaiting=row
  $('artistMsg').textContent=row.name+' selected. '+($('archiveScan').hidden?'Finish or clear the current queue before adding this artist.':'Archive the completed scan below to add this artist to a fresh batch.')
  return
 }
 const links=val('batchLinks').split(/\r?\n/).map(x=>x.trim()).filter(Boolean)
 if(links.includes(row.link)){
  $('artistMsg').textContent=row.name+' is already in Source links.'
 }else if(links.length>=50){
  $('artistMsg').textContent='Remove a link first. Each batch holds up to 50 sources.'
  return
 }else{
  $('batchLinks').value=[...links,row.link].join('\n')
  $('artistMsg').textContent='Added '+row.name+'. Choose an action and pages, then Start scan.'
 }
 artistInput.value='';artistInput.focus();artistWaiting=null
}
function focusArtist(i){
 if(!artistOptions.length)return
 artistIndex=(i+artistOptions.length)%artistOptions.length
 Array.from(artistList.children).forEach((item,j)=>item.setAttribute('aria-selected',String(j===artistIndex)))
 const active=artistList.children[artistIndex]
 artistInput.setAttribute('aria-activedescendant',active.id)
 active.scrollIntoView({block:'nearest'})
}
async function searchArtists(immediate=false){
 closeArtists();artistWaiting=null
 const query=artistInput.value.trim(),seq=artistSeq
 $('artistMsg').textContent=query.length===1?'Type one more character.':''
 if(query.length<2)return
 const request=async()=>{
  $('artistMsg').textContent='Searching artists…'
  try{
   const {artists}=await api('artistFind',{query})
   if(seq!==artistSeq)return
   if(!artists?.length){
    $('artistMsg').textContent='No matching artist tag. Try another spelling or paste a post or search link below.'
    return
   }
   artistOptions=artists
   $('artistMsg').textContent='Select an artist to add. ↑ ↓ to browse · Enter to choose · Esc to close.'
   const tiles=artists.map((row,i)=>{
    const opt=document.createElement('div'),thumb=document.createElement('span'),name=document.createElement('strong'),count=document.createElement('small')
    opt.id='artistOption'+i;opt.setAttribute('role','option');opt.setAttribute('aria-selected','false')
    opt.setAttribute('aria-label',row.name+' · '+row.count+' posts')
    thumb.className='artistThumb';thumb.textContent='…'
    name.textContent=row.name;count.textContent=row.count.toLocaleString()+' posts'
    opt.append(thumb,name,count)
    opt.onclick=()=>chooseArtist(row)
    artistList.append(opt)
    return thumb
   })
   artistList.hidden=false;artistInput.setAttribute('aria-expanded','true')
   for(const [i,row] of artists.entries()){
    if(seq!==artistSeq)return
    try{
     const {jpeg}=await api('artistPreview',{name:row.name})
     if(seq!==artistSeq)return
     if(!jpeg){tiles[i].textContent='No preview';continue}
     const im=document.createElement('img');im.alt='';im.src='data:image/jpeg;base64,'+jpeg
     tiles[i].replaceChildren(im)
    }catch(e){
     tiles[i].textContent='Unavailable'
     if(e.message.includes('429')){for(const tile of tiles.slice(i+1))tile.textContent='Unavailable';break}
    }
   }
  }catch(e){if(seq===artistSeq)$('artistMsg').textContent=e.message}
 }
 if(immediate)return request()
 artistDelay=setTimeout(request,380)
}
artistInput.oninput=e=>{if(!e.isComposing)searchArtists()}
artistInput.onkeydown=e=>{
 if(e.isComposing)return
 if(e.key==='Escape'){e.preventDefault();closeArtists();$('artistMsg').textContent='';return}
 if(e.key==='Enter'){
  e.preventDefault()
  if(artistOptions.length)chooseArtist(artistOptions[Math.max(0,artistIndex)])
  else searchArtists(true)
 }
 if(artistOptions.length&&['ArrowDown','ArrowUp'].includes(e.key)){
  e.preventDefault();focusArtist(artistIndex<0?(e.key==='ArrowDown'?0:-1):artistIndex+(e.key==='ArrowDown'?1:-1))
 }
}
bind('artistSearchBtn',()=>searchArtists(true))
async function showArchives(){
 const data=await api('batchArchives')
 if(!data?.archives)return
 $('savedLessons').textContent=data.lessons+' saved lessons on this PC · Kept when Dev closes'
 $('savedScans').hidden=!data.archives.length
 $('scanDownloads').replaceChildren(...data.archives.map(a=>{
  const b=document.createElement('button')
  b.textContent='Download · '+new Date(a.stamp*1000).toLocaleString()+' · '+a.mode+' · '+a.count+' results'
  b.onclick=async()=>{try{save('studio-scan-'+a.id+'.json',await api('batchExport',{archive:a.id}))}catch(e){note(e.message)}}
  if(!desktopProjects||a.mode!=='study'||!a.count)return b
  const row=document.createElement('div'),add=document.createElement('button')
  add.textContent='Use in this project'
  add.onclick=async()=>{
   add.disabled=true
   try{
    const owner=await saveArtistOwner()
    await api('artistImport',{archive:a.id,project:owner})
    if(owner!==workspaceID)return
    await refreshArtist()
    openSection('artistPanel')
    $('artistStats').textContent='Study linked. '+$('artistStats').textContent
   }catch(e){note(e.message)}finally{add.disabled=false}
  }
  row.append(b,add);return row
 }))
}
bind('archiveScan',async()=>{
 if(batchBusy)return
 const r=await api('batchArchive')
 if(r.preferred)preferenceLoaded=false
 renderBatch(r)
 $('batchLinks').value='';$('studyCharacter').value=$('studyLook').value='';$('batchWatch').checked=false;batchHint()
 $('artistMsg').textContent='Predictions saved under Archived predictions. Your scan action is still selected.'
 if(artistWaiting)chooseArtist(artistWaiting)
 await showArchives()
})
let batchTimer, batchBusy=false, batchKnown=false, preferenceLoaded=false
function batchHint(){
 const mode=val('batchMode')
 $('artistOption').hidden=!desktopProjects||mode!=='study'
 $('characterOptions').hidden=mode!=='character'
 $('batchHint').textContent=({
  character:'Save local visual profiles, face details when detected and draft captions. About 1 in 5 images is kept for testing. Images are fetched again only when you import a dataset.',
  test:'Compare predictions at 35% confidence with supported post tags. No lessons saved.',
  learn:'Danbooru only. Reserve roughly 1 in 5 unseen images for testing. Save corrections from the rest.',
  study:'Artist study finds recurring tags. Desktop scans started here save visual tag counts in this project. Archiving keeps the findings. Watchlist scans without a project stay separate.',
  dataset:'Prepare a JSON manifest of source identifiers, suggested captions and confidence scores. Images are not saved.'
 })[mode]
}
$('findCharacter').onclick=async()=>{
 const q=val('studyCharacter'),box=$('characterHits'),hint=$('characterHint')
 box.replaceChildren();hint.textContent='Searching Danbooru…';$('findCharacter').disabled=true
 try{
  const list=await api('characterFind',{query:q})
  if(q!==val('studyCharacter')||batchKnown){hint.textContent='';return}
  hint.textContent=list.length?'Select a character tag.':'No matching names found.'
  for(const row of list){
   const b=document.createElement('button');b.textContent=row.name+' · '+row.count
   b.onclick=()=>{$('studyCharacter').value=row.name;box.replaceChildren();hint.textContent=''}
   box.append(b)
  }
 }catch(e){hint.textContent=e.message}
 finally{$('findCharacter').disabled=batchKnown}
}
$('batchMode').onchange=()=>{preferenceLoaded=true;batchHint();suggestCharacter()}
$('studyProfiles').onclick=()=>{openSection('characterPanel');refreshLearning()}
function suggestCharacter(){
 if(val('batchMode')!=='character'||val('studyCharacter').trim())return
 try{
  const url=new URL(val('batchLinks').trim().split(/\r?\n/)[0])
  const terms=(url.searchParams.get('tags')||'').split(/\s+/).filter(t=>t&&t!=='solo'&&!t.includes(':')&&!t.startsWith('-'))
  if(terms.length===1)$('studyCharacter').value=terms[0]
 }catch{}
}
batchHint()
$('batchLinks').oninput=()=>{
 suggestCharacter()
 if(/rule34\.xxx/i.test(val('batchLinks')))$('ruleAuth').open=true
}
let characterProfiles=[],preparingCharacter=false,stopCharacter=false
function profileDetails(){
 const p=characterProfiles.find(p=>p.name===val('profileName'))
 if(!p)return
 $('profileStats').textContent=p.train+' training · '+p.held+' held out · '+p.faces+' faces detected · '+(p.ready.length?p.ready.length+' appearance groups ready':'Need 3 training images of the same look')
 $('profileTraits').textContent='Recurring visual predictions · '+(p.traits.join(', ')||'Waiting for training examples')
 $('profileResults').textContent=p.tested?
  'Recognized '+p.hits+' of '+p.tested+' held-out images · '+p.lookHits+' also matched the appearance · '+p.wrong+' other test images misidentified as this character.':
  'Waiting for a ready profile and held-out images.'
 const prior=val('profileLook')
 $('profileLook').replaceChildren(new Option('All appearances',''))
 for(const [name,[n,h]] of Object.entries(p.counts))$('profileLook').add(new Option(name+' · '+n+' training, '+h+' held out',name))
 if(Object.hasOwn(p.counts,prior))$('profileLook').value=prior
}
function renderProfiles(rows){
 const prior=val('profileName')
 characterProfiles=rows
 $('profileSummary').textContent='Character profiles · '+rows.length+' saved'
 $('profilePicker').hidden=!rows.length
 $('profileName').replaceChildren(...rows.map(p=>new Option(p.name,p.name)))
 if(rows.some(p=>p.name===prior))$('profileName').value=prior
 profileDetails()
}
$('profileName').onchange=()=>{$('profileLook').value='';profileDetails();$('profileProgress').textContent=''}
$('profileReview').onclick=()=>openSection('training')
$('profileStop').onclick=()=>{stopCharacter=true}
function characterStudy(extend){
 openSection('batchPanel')
 if($('batchMode').disabled){$('batchStatus').textContent='Archive the completed scan or finish the current queue before starting a new study.';return}
 preferenceLoaded=true;$('batchMode').value='character';$('studyCharacter').value=extend?val('profileName'):''
 $('studyLook').value=extend?val('profileLook'):''
 batchHint();$('studyCharacter').focus()
}
$('newCharacter').onclick=()=>characterStudy(false)
$('extendCharacter').onclick=()=>characterStudy(true)
$('forgetCharacter').onclick=async()=>{
 const name=val('profileName')
 if(!name||!confirm('Forget '+name+' and its learned examples on this PC? Imported references and archives stay saved.'))return
 try{
  await api('characterForget',{name})
  $('profileNotice').textContent='Profile removed. Reanalyze references to refresh previous suggestions.'
  await refreshLearning()
 }catch(e){$('profileNotice').textContent=e.message}
}
function balancedExamples(rows){
 const train=rows.filter(r=>r.role==='train'),hold=rows.filter(r=>r.role==='holdout'),out=[]
 let i=0,j=0
 while(i<train.length||j<hold.length){
  if(j<hold.length&&(i===train.length||out.length%5===1))out.push(hold[j++])
  else out.push(train[i++])
 }
 return out
}
async function prepareCharacter(){
 if(importing||preparingCharacter||scanning||sourceBusy||active)throw Error('Finish the current job before importing.')
 const name=val('profileName'),look=val('profileLook'),limit=num('profileLimit'),message=$('profileProgress')
 if(!name||!Number.isSafeInteger(limit)||limit<1)throw Error('Choose a character and a positive whole number of images.')
 const room=Math.min(limit,referenceLimit()-refs.length)
 if(!(room>0))throw Error('Increase the reference limit or open a new project.')
 if(refs.some(r=>['train','holdout'].includes(characterItems.get(r)?.role)&&r.identity!==name))
  throw Error('This project has another or unconfirmed training identity. Use a fresh project to keep them separate.')
 const controls=['profilePrepare','profileName','profileLook','profileLimit','forgetCharacter','trainTarget','remove','clear','loadStyle','projectExport','pick','folder','startPrep']
 const restore=controls.map(k=>$(k).disabled)
 controls.forEach(k=>$(k).disabled=true)
 preparingCharacter=importing=true;stopCharacter=false;$('profileStop').hidden=false
 let added=0,skipped=0,reason='',first=refs.length
 try{
  message.textContent='Checking source list…'
  const rows=await api('characterManifest',{name,look})
  const seen=new Set(refs.map(r=>r.pageIdentity))
  const queue=balancedExamples(rows.filter(r=>!seen.has('dan:'+r.post)))
  if(!queue.length){message.textContent='No new images in this group.';return}
  for(const r of queue){
   if(stopCharacter||added>=room)break
   message.textContent='Fetching '+(added+skipped+1)+' of '+queue.length+' · '+added+' added'
   try{
    const {content,ext}=await api('characterFile',{name,post:r.post})
    const file=new File([Uint8Array.from(atob(content),c=>c.charCodeAt(0))],'dan-'+r.post+'.'+ext,{type:'image/'+(ext==='jpg'?'jpeg':ext),lastModified:0})
    const url=URL.createObjectURL(file)
    try{
     const im=await getImage(url)
     if(im.naturalWidth*im.naturalHeight>40000000)throw Error('Image too large.')
     const item={name:file.name,file,signature:file.name+'|'+file.size+'|0',identity:name,
      collection:name+' · '+r.look,pageIdentity:'dan:'+r.post,f:{0:features(im)},boxes:{}}
     refs.push(item);characterItems.set(item,{role:r.role,caption:r.caption});added++
    }finally{URL.revokeObjectURL(url)}
   }catch(e){
    skipped++;reason=e.message
    if(/429|connection|reach Danbooru|rate limit/i.test(reason)||skipped>=5)break
   }
   if(!stopCharacter&&added<room)await new Promise(resolve=>setTimeout(resolve,1200))
  }
  message.textContent=(stopCharacter?'Stopped · ':'')+added+' added · '+skipped+' skipped. '+(reason||'Review the images, captions and holdouts before export.')
 }finally{
  controls.forEach((k,i)=>$(k).disabled=restore[i])
  preparingCharacter=importing=false;$('profileStop').hidden=true
  if(added){
   refreshRefs(first);selectTraining('character')
   if(!val('trigger').trim())$('trigger').value=('char_'+name.replace(/[^a-z0-9]+/gi,'_').replace(/_+$/,'')).slice(0,80)
   $('profileReview').hidden=false;showProject()
  }
 }
}
$('profilePrepare').onclick=()=>prepareCharacter().catch(e=>$('profileProgress').textContent=e.message)

function gallerySummary(g){
 if(!g||g.mode==='off')return 'Gallery learning is off. Configure it in Tagger → Page matches.'
 const list=o=>Object.keys(o).join(', ')||'none'
 return (g.mode==='auto'?'Reviewed + automatic':'Reviewed only')+' · '+g.reviewed+' reviews · '+g.automatic+' automatic candidates · '+g.checks+' independent checks. Active tags — '+list(g.shifts)+'. Waiting — '+(g.pending.join(', ')||'none')+'. Rolled back — '+list(g.blocked)+'.'
}
function renderLearning(d){
 $('galleryHealth').textContent=gallerySummary(d.galleryLearning)
 renderProfiles(d.profiles||[])
 if(!$('autoGaps').disabled)$('autoGaps').checked=d.autoGaps!==false
 const fit=d.visualFit, results=$('visualResults')
 results.replaceChildren()
 $('visualHealth').textContent='Local visual training · '+(fit?.count?fit.count.toLocaleString()+' lessons':'Waiting for 100 lessons and an idle queue')
 for(const [group,r] of Object.entries(fit?.groups||{})){
  const score=r.candidates?' · F1 '+(100*r.before.f1).toFixed(2)+' → '+(100*r.after.f1).toFixed(2)+' · '+r.candidates+' candidates':''
  const line=document.createElement('p')
  line.textContent=group+' · '+(r.enabled?'Trained scoring':'Existing scoring')+score
  results.append(line)
  if(r.enabled&&r.trained?.length){
   const tags=document.createElement('small')
   tags.textContent=r.trained.length+' trained tags · '+r.trained.join(', ').replaceAll('_',' ')
   results.append(tags)
  }
 }
 const latest=d.runs[0], pct=v=>v==null?'—':v.toFixed(1)+'%'
 const metrics=([hit,pred,truth])=>[pred?100*hit/pred:null,truth?100*hit/truth:null,pred+truth?200*hit/(pred+truth):null]
 const add=(parent,tag,text='')=>{
  const node=document.createElement(tag);node.textContent=text;parent.append(node);return node
 }
 const reset=id=>{const box=$(id);box.replaceChildren();return box}
 const date=t=>t?new Date(t*1000).toLocaleString():'Previous scan'
 const stats=reset('learnStats'),compare=reset('learnCompare'),ranks=reset('learnRanks'),graph=reset('learnGraph')
 for(const [name,value] of [['Lifetime lessons',d.lifetime],['Saved lessons',d.saved],['Paused tags',d.paused.length]]){
  const card=add(stats,'div');add(card,'b',value.toLocaleString());add(card,'small',name)
 }
 $('learnHealth').textContent='General tags · Waiting for a comparison'
 $('learnSummary').textContent='Run a Danbooru batch with Check and learn or Test only. Studio compares predictions with labels on images excluded from learning.'
 $('learnHistory').hidden=!latest
 if(latest){
  const a=metrics(latest.original),b=metrics(latest.adjusted)
  const delta=a[2]==null||b[2]==null?null:b[2]-a[2]
  const small=latest.n==null||latest.n<20
  $('learnHealth').textContent=delta==null?'Too few labels':(small?'Early result · ':'Latest scan · ')+(Math.abs(delta)<.005?'F1 unchanged':('F1 '+(delta>0?'up ':'down ')+Math.abs(delta).toFixed(2)+' points'))
  $('learnSummary').textContent=(latest.n==null?'Previous test':latest.n+' '+(latest.mode==='learn'?'held-out':'test')+' images')+' · '+date(latest.stamp)+(small?' · More examples needed for a reliable comparison.':'')
  const table=add(compare,'table')
  table.setAttribute('aria-label','Latest Danbooru comparison at 35% cutoff')
  for(const [i,row] of [['Scores','Precision','Recall','F1'],['Original',...a.map(pct)],['Adjusted',...b.map(pct)]].entries()){
   const tr=add(table,'tr')
   row.forEach((v,j)=>add(tr,i&&j?'td':'th',v))
  }
  add(compare,'small','Precision measures how often suggestions match. Recall measures how many labels were found. F1 balances both. Scores reflect decisions during the scan, before rollback.')
  if(latest.legacy)add(compare,'p','Tag breakdowns start with your next Danbooru batch.')
  else{
   for(const [title,list] of [['Most improved',d.better],['More mistakes',d.worse]]){
    const box=add(ranks,'section');add(box,'strong',title)
    if(!list.length)add(box,'div','No net change in this direction.')
    for(const [tag,w,l] of list)add(box,'div',tag.replaceAll('_',' ')+' · '+(w>l?'+':'')+(w-l))
   }
   add(compare,'div','Tag changes count correct decisions gained or lost at 35%.')
  }
  $('learnHistory').firstElementChild.textContent='F1 history · '+d.runs.length+' scan'+(d.runs.length===1?'':'s')+', newest first'
  for(const r of d.runs){
   const item=add(graph,'article')
   add(item,'small',date(r.stamp)+' · '+(r.mode==='learn'?'Check and learn':'Test only')+(r.n==null?'':' · '+r.n+' images'))
   for(const key of ['original','adjusted']){
    const value=metrics(r[key])[2],line=add(item,'div')
    line.className=key;add(line,'span',key==='original'?'Original':'Adjusted')
    add(line,'i').style.width=(value??0)+'%';add(line,'b',pct(value))
   }
  }
 }
 $('learnGuard').textContent='Automatic rollback · On · '+d.paused.length+' paused'
 const paused=reset('learnPaused'),log=reset('learnLog')
 add(paused,'h4',d.paused.length?'Using original scores':'No corrections paused')
 for(const [tag,t,w,l] of d.paused)add(paused,'div',tag+' · '+l+' of '+(w+l)+' changes wrong · '+date(t))
 if(d.events.length)add(log,'h4','Recent decisions')
 for(const [t,tag,action,w,l] of d.events)add(log,'div',action+' · '+tag+' · '+w+' right, '+l+' wrong · '+date(t))
}
$('autoGaps').onchange=async function(){
 this.disabled=true
 try{await api('gapPolicy',{enabled:this.checked})}
 catch(e){this.checked=!this.checked;$('learnNotice').textContent=e.message}
 finally{this.disabled=false;learningVersion=''}
}
let gapVersion=0
function gapSettings(){return {group:val('gapGroup'),size:num('gapSize'),rounds:num('gapRounds')}}
async function previewGaps(){
 const version=++gapVersion
 $('gapRun').disabled=true
 $('gapNotice').textContent='Checking local lessons…'
 try{
  const plan=await api('gapPlan',gapSettings())
  if(version!==gapVersion)return
  $('gapTargets').replaceChildren()
  for(const t of plan.targets){
   const row=document.createElement('p'),name=document.createElement('strong')
   name.textContent=t.tag.replaceAll('_',' ')
   row.append(name,' · '+t.group+' · '+t.positives+' positives · Misses '+(t.tests?t.misses+'/'+t.tests:'—')+' · Page '+t.page+(t.paused?' · Correction paused':''))
   $('gapTargets').append(row)
  }
  $('gapBudget').textContent='Up to '+plan.targets.length*20*plan.rounds+' posts across '+plan.rounds+(plan.rounds===1?' round.':' rounds.')+' First searches below.'
  $('gapNotice').textContent=batchKnown?'Finish and archive the current scan first.':'Ready. No links needed.'
  $('gapRun').disabled=batchKnown
 }catch(e){if(version===gapVersion)$('gapNotice').textContent=e.message}
}
$('gapPanel').ontoggle=()=>{if($('gapPanel').open)previewGaps()}
for(const id of ['gapGroup','gapRounds','gapSize'])$(id).onchange=previewGaps
$('gapRefresh').onclick=previewGaps
$('gapRun').onclick=()=>batchAction('gapStart')
let learningBusy=false,learningVersion=''
async function refreshLearning(){
 if(learningBusy||!$('learningPanel').open&&!$('overview').open)return
 learningBusy=true;$('learnRefresh').disabled=true
 try{
  const data=await api('learningDashboard'),version=JSON.stringify(data)
  if(version!==learningVersion){renderLearning(data);learningVersion=version}
  $('learnNotice').textContent='This PC · Updated '+new Date().toLocaleTimeString()
 }catch(e){if(!learningVersion)$('learnHealth').textContent='Dashboard unavailable';$('learnNotice').textContent='Refresh failed · '+e.message}
 finally{learningBusy=false;$('learnRefresh').disabled=false}
}
$('learningPanel').ontoggle=refreshLearning
$('learnRefresh').onclick=refreshLearning
$('learnScan').onclick=()=>openSection('batchPanel')
scheduleRead(10000,()=>{if(!document.hidden&&currentSpace==='learning')return refreshLearning()})

function renderBatch(r){
 const q=r.queue,active=!!r.active
 batchWorking=active
 for(const k of ['gapGroup','gapRounds','gapSize'])$(k).disabled=!!q?.gaps&&!q.finished
 if(q&&$('gapPanel').open){
  $('gapRun').disabled=true
  $('gapNotice').textContent=q.gaps?(q.finished?'Complete. Archive this scan to run another.':r.message+' · '+q.checked+' checked · '+q.learned+' learned · '+q.held+' held out'):'Finish and archive the current scan first.'
 }
 if(!q&&batchKnown&&$('gapPanel').open)setTimeout(previewGaps,0)
 $('archiveScan').hidden=!q?.finished||active
 for(const id of ['batchLinks','batchPages','batchAllDanbooru','batchAllGallery','batchMode','batchWatch','studyCharacter','studyLook','findCharacter'])$(id).disabled=!!q
 $('browseMatches').hidden=!q?.sources?.some(x=>x.site==='eh')
 $('batchGo').hidden=!!q;$('batchPause').hidden=!active
 $('batchResume').hidden=!q||active||q.finished
 $('batchClear').hidden=!q||active
 $('batchExport').hidden=!q?.checked
 const box=$('batchReport');box.replaceChildren()
 $('batchProgress').hidden=!q
 $('batchCounts').textContent=''
 $('batchStatus').textContent=r.message||'Ready'
 if(!q){
  if(!preferenceLoaded&&r.preferred){$('batchMode').value=r.preferred;preferenceLoaded=true;batchHint();suggestCharacter()}
  batchKnown=false;return
 }
 if(!batchKnown||q.gaps&&$('batchLinks').dataset.round!==String(q.cycles)){
  $('batchLinks').dataset.round=String(q.cycles)
  $('batchLinks').value=(q.originalSources||q.sources).map(x=>{
   if(x.site==='eh')return x.url+(x.start>1?'?p='+(x.start-1):'')
   if(x.site==='r34')return 'https://rule34.xxx/index.php?page=post&'+(x.post?'s=view&id='+x.post:'s=list&tags='+encodeURIComponent(x.tags)+'&pid='+x.offset)
   return 'https://danbooru.donmai.us/'+(x.post?'posts/'+x.post:x.artist?'artists/'+x.artist:'posts?tags='+encodeURIComponent(x.tags)+'&page='+x.start)
  }).join('\n')
  $('characterHits').replaceChildren();$('characterHint').textContent=''
  preferenceLoaded=true;$('studyCharacter').value=q.character||'';$('studyLook').value=q.look||''
  $('batchAllDanbooru').checked=(q.originalSources||q.sources).some(x=>x.allDanbooru)
  if(q.sources.some(x=>x.site==='eh'))$('batchAllGallery').checked=q.sources.some(x=>x.allGallery)
  $('batchPages').value=q.originalPages||q.pages;$('batchMode').value=q.mode;$('batchWatch').checked=q.watch
  $('ruleAuth').open=!active&&q.sources.some(x=>x.site==='r34')
  batchHint();batchKnown=true
 }
 if(!active&&!q.finished&&q.sources.some(x=>x.site==='r34'))$('ruleAuth').open=true
 const src=q.sources[q.index]
 $('batchStatus').textContent=q.finished?'Scan complete':r.message+' · Source '+(q.index+1)+' of '+q.sources.length+' · Page '+(src.start+q.page)+(q.pending?' · '+q.pending+' remaining on page':'')
 const sizeOf=x=>x.post?1:x.allGallery?Math.ceil((x.count||1)/20):q.pages
 if(src.allGallery&&src.count&&!q.finished)$('batchStatus').textContent+=' · '+src.count+' gallery images'
 if(q.sources.some(x=>x.allDanbooru)){
  if(src.allDanbooru&&!q.finished)$('batchStatus').textContent+=' · All Danbooru pages'
  $('batchProgress').max=q.sources.length
  if(q.finished)$('batchProgress').value=q.sources.length
  else $('batchProgress').removeAttribute('value')
 }else{
  $('batchProgress').max=q.sources.reduce((t,x)=>t+sizeOf(x),0)
  $('batchProgress').value=q.finished?$('batchProgress').max:q.sources.slice(0,q.index).reduce((t,x)=>t+sizeOf(x),0)+q.page
 }
 $('batchCounts').textContent=[q.scanned+' pages read',q.checked+' analyzed',q.duplicates+' duplicates',q.skipped+' skipped',q.learned+' learned',q.held+' held out'].join(' · ')
 const line=t=>{const p=document.createElement('p');p.textContent=t;box.append(p)}
 if(q.gaps){
  if(q.autoDone)line('Automatic follow-up · '+q.originalSources.length+' original searches retained. Counts include both passes.')
  $('batchProgress').max=q.sources.length*q.gaps.rounds
  $('batchProgress').value=q.cycles*q.sources.length+q.index
  line('Gap learning · '+q.gaps.group+' · Round '+Math.min(q.cycles+1,q.gaps.rounds)+' of '+q.gaps.rounds+(q.finished?'':' · '+src.target))
  for(const [tag,stats] of Object.entries(q.gapResults||{})){
   line(tag+' · '+stats.checked+' checked · '+stats.positives+' usable positives · '+(stats.held?stats.misses+'/'+stats.held+' held-out misses':'No held-out checks yet'))
  }
 }
 if(q.finished&&previousTasks&&$('notify').checked&&window.Notification?.permission==='granted')new Notification('Studio scan complete',{body:q.checked+' images analyzed'})
 previousTasks=active&&!q.finished
 if(q.mode==='study'&&desktopProjects)line(q.artistProject===workspaceID?'Linked to this project. Findings update after each pass.':q.artistProject?'This scan belongs to another project.':'This scan has no project link.')
 if(q.mode==='character')line(q.character+' · '+q.look+' · Open character profiles to check recognition and prepare a LoRA dataset.')
 if(q.top.length)line('Recurring predictions · '+q.top.map(([k,v])=>k+' ('+v+')').join(', '))
 for(const [name,[hits,predicted,truth]] of Object.entries(q.metrics)){
  const pct=(a,b)=>b?(100*a/b).toFixed(1)+'%':'—'
  line((q.mode==='learn'?'Held out · ':'')+name+' · Precision '+pct(hits,predicted)+' · Recall '+pct(hits,truth)+' · F1 '+pct(2*hits,predicted+truth))
 }
 for(const row of q.recent)line(row.source+' · '+row.tags.slice(0,7).map(t=>t+' '+Math.round(100*row.confidence[t])+'%').join(', '))
 for(const [reason,count] of Object.entries(q.skipReasons||{}))line(count+' skipped · '+reason)
 for(const issue of q.issues)line(issue.replace('A public original PNG, JPEG or WebP is required.','Previous scan · no supported public original returned.'))
}
async function batchAction(op){
 if(batchBusy)return
 batchBusy=true;clearTimeout(batchTimer)
 let active=false
 try{
  let args=op==='gapStart'?gapSettings():{}
  if(op==='gapStart'){
   $('gapRun').disabled=true
   $('gapNotice').textContent='Preparing automated searches…'
  }
  if(op==='batchStart'||op==='batchResume'){
   args={character:canon(val('studyCharacter')),look:val('studyLook'),links:val('batchLinks'),pages:num('batchPages'),allDanbooru:$('batchAllDanbooru').checked,allGallery:$('batchAllGallery').checked,mode:val('batchMode'),watch:$('batchWatch').checked,
    uid:val('ruleUser'),secret:val('ruleSecret')}
   $('ruleSecret').value=''
   if(op==='batchStart'&&args.mode==='study'&&desktopProjects){
    args.project=await saveArtistOwner()
    args.visualStudy=$('studyVisual').checked
   }
  }
  const r=await api(op,args)
  active=r.active
  renderBatch(r)
  if(desktopProjects&&r.queue?.artistProject===workspaceID&&r.queue.cycles&&(!active||r.queue.cycles!==artistData?.cycle||r.queue.artistScan!==artistData?.scan)){
   await refreshArtist()
   if(artistData?.owner===r.queue.artistProject)Object.assign(artistData,{cycle:r.queue.cycles,scan:r.queue.artistScan})
  }
  if(op==='gapStart')$('batchPanel').open=true
  if(!active&&currentSpace==='learning'&&r.queue?.finished)refreshLearning()
  if(!active||op==='batchStart'||r.queue?.mode==='learn')showArchives().catch(e=>note(e.message))
  if(!r.queue&&artistWaiting&&op==='batchClear'){
   const row=artistWaiting;setTimeout(()=>chooseArtist(row),0)
  }
 }catch(e){
  $('batchStatus').textContent=e.message
  if(op==='gapStart'){$('gapRun').disabled=false;$('gapNotice').textContent=e.message}
 }
 finally{
  batchBusy=false
  if(active||batchWorking)batchTimer=setTimeout(()=>batchAction('batchState'),2500)
 }
}
$('batchPanel').addEventListener('toggle',()=>{if($('batchPanel').open)batchAction('batchState');else closeArtists()})
for(const op of ['batchStart','batchPause','batchResume'])bind(op==='batchStart'?'batchGo':op,()=>batchAction(op))
bind('batchClear',()=>{if(confirm('Clear the queue and predictions? Saved lessons will stay.'))return batchAction('batchClear')})
bind('batchExport',async()=>save('studio-captions.json',await api('batchExport')))
function openBatch(links){
 openSection('batchPanel')
 if(links&&!batchKnown){$('batchLinks').value=links;$('batchLinks').oninput()}
}
let matchOffset=0,matchStamp='',matchRequest=0,matchDebounce
const matchParams=()=>({gid:num('matchGallery'),query:val('matchQuery'),filter:val('matchFilter'),cut:Math.min(100,Math.max(0,num('matchCut'))),offset:matchOffset})

// Quick Review keeps only the previous, visible and upcoming previews in memory.
;(()=>{
 const dialog=$('qrDialog'), previews=new Map()
 let state={},busy=false,ready=false,version=0
 const active=()=>state.index<state.total
 const request=(op,extra={})=>api('quickReview',{op,index:state.index,session:state.session,...extra})
 const words=t=>t.replaceAll('_',' ')
 const options=()=>{
  $('qrSetup').hidden=active()
  $('qrResume').hidden=!state.total
  $('qrResume').textContent=active()?'Resume review · '+state.index+' / '+state.total:'View results or undo'
  $('qrStatus').textContent=active()?state.group+' · Saved automatically':'Yes and No adjust future full-image scans. Unsure records no correction.'
 }
 function enable(value){
  ready=value
  for(const id of ['qrNo','qrYes','qrUnsure'])$(id).disabled=!value
  $('qrUndo').disabled=busy||!state.index
 }
 function picture(next=false){
  const i=state.index+Number(next)
  if(!previews.has(i))previews.set(i,request('image',{next}).then(async p=>{
   const img=new Image();img.src=p.image;await img.decode()
   return p
  }).catch(error=>({error})))
  return previews.get(i)
 }
 function results({images,counts,unchanged}){
  if(unchanged)return 'No Yes or No answers. Scores are unchanged.'
  if(!images)return 'No matching held-out examples for the tags you changed. Your answers are saved.'
  const pct=(n,d)=>d?(100*n/d).toFixed(1)+'%':'—'
  const fmt=([h,p,t])=>'Precision '+pct(h,p)+' · Recall '+pct(h,t)+' · F1 '+pct(2*h,p+t)
  return 'Before   '+fmt(counts[0])+'\nAfter       '+fmt(counts[1])+'\n\nSame '+images+' held-out images, reviewed tag candidates only. Danbooru labels may be incomplete.'
 }
 async function display(){
  const v=++version
  options()
  enable(false)
  if(!dialog.open)return
  const {index,total,tag,last}=state
  $('qrCount').textContent=state.group+' · '+index+' of '+total+' done'
  $('qrProgress').max=total;$('qrProgress').value=index
  $('qrPause').textContent=active()?'Pause · Esc':'Done'
  $('qrLast').textContent=last?'Previous · '+words(last.tag)+' · '+(last.vote===null?'Skipped':({'1':'Yes','0':'Unsure','-1':'No'})[last.vote])+' · Studio '+Math.round(100*last.score)+'% · '+(last.listed?'Listed by Danbooru':'Unlisted on Danbooru'):''
  $('qrRetry').hidden=$('qrSkip').hidden=true
  $('qrImages').hidden=$('qrAnswers').hidden=!active()
  $('qrFull').hidden=$('qrFace').hidden=true
  $('qrQuestion').textContent=active()?'Does this image show “'+words(tag)+'”?':'Review complete'
  if(!active()){$('qrNotice').textContent=results(state.report);return}
  for(const i of previews.keys())if(Math.abs(i-index)>1)previews.delete(i)
  $('qrNotice').textContent='Loading image…'
  const p=await picture()
  if(v!==version||!dialog.open)return
  if(p.error){
   $('qrNotice').textContent=p.error.message
   $('qrRetry').hidden=$('qrSkip').hidden=false
   return
  }
  $('qrFull').src=p.image;$('qrFull').hidden=false
  if(p.face){$('qrFace').src=p.face;$('qrFace').hidden=false}
  $('qrNotice').textContent=''
  enable(true)
  if(index+1<total)picture(true)
 }
 async function change(op,extra={},show=true){
  if(busy)return
  const previous=state.session
  busy=true;version++;enable(false)
  $('qrStart').disabled=$('qrResume').disabled=true
  try{
   state=await request(op,extra)
   if(previous!==state.session)previews.clear()
   if(show&&state.total&&!dialog.open&&['start','state'].includes(op))dialog.showModal()
  }catch(e){
   $(dialog.open?'qrNotice':'qrStatus').textContent=e.message+' Close and reopen Quick Review to reload.'
   return
  }finally{
   busy=false
   $('qrStart').disabled=$('qrResume').disabled=false
  }
  await display()
 }
 $('quickPanel').ontoggle=()=>{if($('quickPanel').open)change('state',{},false)}
 $('qrStart').onclick=()=>change('start',{size:num('qrSize'),group:val('qrGroup')})
 $('qrResume').onclick=()=>change('state')
 $('qrPause').onclick=()=>dialog.close()
 dialog.onclose=()=>{version++;ready=false;previews.clear();for(const id of ['qrFull','qrFace'])$(id).removeAttribute('src')}
 $('qrUndo').onclick=()=>change('undo')
 $('qrRetry').onclick=()=>{previews.delete(state.index);display()}
 $('qrSkip').onclick=()=>change('answer',{vote:null})
 const keys={ArrowLeft:-1,ArrowDown:0,ArrowRight:1}
 for(const [id,vote] of [['qrNo',-1],['qrUnsure',0],['qrYes',1]])$(id).onclick=()=>{if(ready)change('answer',{vote})}
 dialog.addEventListener('keydown',e=>{
  const undo=(e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='z'
  if(!undo&&!(e.key in keys)&&e.key!=='Escape')return
  e.preventDefault();e.stopPropagation()
  if(e.repeat)return
  if(e.key==='Escape')dialog.close()
  else if(undo){if(state.index)change('undo')}
  else if(ready)change('answer',{vote:keys[e.key]})
 })
})()
