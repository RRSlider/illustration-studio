// Tab navigation only changes visibility. Jobs, dialogs and project state live in this document.
const spaceTabs=[...$('workspaceTabs').querySelectorAll('[role=tab]')]
const spaceScroll=new Map()
function displayMode(){
 const mode=val('density')
 document.body.dataset.detail=mode
 if(!$('extraRun')){const wrap=document.createElement('details')
  wrap.id='extraRun';wrap.innerHTML='<summary>Experiment and batch settings</summary>'
  $('planSection').before(wrap);wrap.append($('planSection'))
 }
 $('extraRun').open=mode!=='Simple'||$('mode').selectedIndex!==0
 for(const id of ['performancePanel','sampling','libraryTools','draftExtras'])$(id).open=mode==='Expert'
 if(mode==='Simple')for(const id of ['adaptiveTraining','mixer','qualityLab','tagReview','sources'])$(id).open=false
 if($('hideManga').checked&&currentSpace==='manga')switchWorkspace('generate')
 $('mangaSwitch').hidden=$('hideManga').checked
 $('workspaceTabs').style.setProperty('--tabs',$('hideManga').checked?6:7)
}
$('density').onchange=displayMode
$('hideManga').onchange=displayMode
$('reviewCompare').onclick=()=>$('openCompare').click()
function panelCard(host,title,text,action,fn){
 const card=document.createElement('article'),label=document.createElement('strong'),desc=document.createElement('p')
 label.textContent=title;desc.textContent=text;card.append(label,desc)
 if(action){const button=document.createElement('button');button.textContent=action;button.onclick=fn;card.append(button)}
 $(host).append(card);return card
}
function dashboard(){
 $('overviewName').textContent=(val('projectTitle')||'Untitled')+' · '+refs.length+' references · '+results.size+' results'
 if(!$('overview').open)return
 const profile=artistData?.owner===workspaceID?artistData:null
 $('projectStats').replaceChildren();$('systems').replaceChildren()
 const go=key=>()=>switchWorkspace(key,{focus:true})
 const jump=key=>()=>openSection(key)
 panelCard('projectStats','Library',refs.length+' references · '+sourceMap.size+' galleries · '+results.size+' results · '+[...results.values()].filter(x=>x.star).length+' favorites','References',go('references'))
 panelCard('projectStats','Active model',(val('model')||'Select a checkpoint')+' · '+mixLabel(base()),'Generate',go('generate'))
 panelCard('projectStats','Latest comparison',qualityStudy?.report?.recommendation||'Run a matched comparison with held-out artwork.','Quality Lab',jump('qualityLab'))
 if(styleHistory.length){
  const last=styleHistory[0]
  panelCard('projectStats','Visual comparisons',last.name+' · '+last.points+' / 100'+last.change+' · '+last.parts.join(' · '),'Visual profile',jump('visualStudy'))
 }
 const add=(name,scope,status,description,open,action)=>panelCard('systems',name+' · '+scope,status+' · '+description,open,action)
 if(desktopProjects)add('Artist study','Project',($('artistAuto').checked?'On':'Off')+' · '+(profile?.images||0)+' images','Adds recurring style cues to new prompts. Disable or forget findings in Generate.','Manage style',jump('artistPanel'))
 add('Tag corrections','Computer',($('useLearning').checked?'Applied':'Bypassed')+' · '+$('learnHealth').textContent,'Calibrates future image analyses. Review rollback and accuracy history.','Accuracy',jump('learningPanel'))
 add('Gallery learning','Computer',$('galleryBadge').textContent||'Open to check','Page votes and optional corrections. Change the mode in Page matches.','Page matches',jump('pageMatches'))
 add('Characters','Computer',$('profileSummary').textContent,'Recognize appearances and prepare datasets. Manage saved profiles here.','Profiles',jump('characterPanel'))
 add('Swipe feedback','Project',desktopProjects&&$('projectMemory').checked?'Share reasons':'Experiment only','Reinforce likes and avoid repeated problems. Undo votes in Swipe review.','Review',go('review'))
 add('Optimizer','Experiment',val('optMethod')==='adaptive'?'Adaptive prompts':'Prompt variations','Compares changes with matched seeds. Load a leader or start a fresh run.','Optimize',()=>$('optOpen').click())
 add('LoRA','Project',qOriginals('train').length+' training images · '+qOriginals('holdout').length+' held out','Training creates reusable weights on the GPU machine. Disable weights in the mixer.','Prepare',jump('training'))
 $('overviewTime').textContent='Updated '+new Date().toLocaleTimeString()+' · '+$('saveInfo').textContent
}
$('overview').ontoggle=async()=>{
 dashboard()
 if(!$('overview').open)return
 await Promise.allSettled([refreshLearning(),refreshArtist(),matchState(true)])
 dashboard()
}
function reviewResults(){
 const items=[...results.values()]
 $('reviewSummary').textContent=items.length?items.length+' results in this project. Select a recent image to inspect it.':'Generate or import images to start your review.'
 $('reviewThumbs').replaceChildren(...items.slice(-8).reverse().map(r=>{
  const button=document.createElement('button'),im=new Image()
  im.src=r.url;im.alt=r.file;button.append(im)
  button.onclick=()=>{$('big').src=r.url;$('viewer').showModal()}
  return button
 }))
}
let currentSpace='generate',mangaReady=false,learningVisited=false,inheritedStyle=null
let batchWorking=false,pageWorking=false
function switchWorkspace(key,{focus=false,restore=false}={}){
 const tab=spaceTabs.find(t=>t.dataset.space===key)
 if(!tab||(!restore&&document.querySelector('dialog[open]')))return
 $('tools').open=false
 if(key!==currentSpace||restore){
  if(!restore)spaceScroll.set(currentSpace,window.scrollY)
  else {spaceScroll.clear();mangaReady=false;inheritedStyle=null}
  if(key==='manga'&&tab.hidden){$('hideManga').checked=false;tab.hidden=false;$('workspaceTabs').style.setProperty('--tabs',7)}
  if(key==='review')reviewResults()
  currentSpace=key
  document.body.dataset.space=key
  document.body.classList.toggle('manga',key==='manga')
  if(key==='generate'&&$('density').value==='Simple'&&$('mode').selectedIndex&&$('extraRun'))$('extraRun').open=true
  $('workbench').hidden=!['references','tagger','lora'].includes(key)
  for(const button of spaceTabs){
   const selected=button===tab
   button.setAttribute('aria-selected',String(selected))
   button.tabIndex=selected?0:-1
   $(button.getAttribute('aria-controls')).hidden=!selected
  }
  if(key==='manga'){
   if(!mangaReady){
    // A first visit previews the current style. Commit it on the first edit.
    if(!restore&&!book.style&&!mgEdited)inheritedStyle=val('style')
    mgRefresh();mangaReady=true
    if(inheritedStyle!==null)$('mgStyle').value=inheritedStyle
   }else{
    $('mgLink').textContent=val('projectTitle')+'  /  '+mixLabel(base())
    mgResults();mgPaint()
   }
  }
  if(key==='learning'){
   if(!learningVisited){learningVisited=true;$('learningPanel').open=true}
   if($('learningPanel').open)refreshLearning()
  }
  const top=spaceScroll.get(key)||0
  if(window.scrollY!==top)window.scrollTo(0,top)
 }
 if(focus){tab.focus({preventScroll:true});if($('workspaceTabs').scrollWidth>$('workspaceTabs').clientWidth)$('workspaceTabs').scrollLeft=tab.offsetLeft-24}
}
function showControl(node){
 const panel=node.closest('[role=tabpanel]')
 if(panel)switchWorkspace($(panel.getAttribute('aria-labelledby')).dataset.space)
 else if(node.closest('#refPane')&&($('workbench').hidden||node.closest('.compareOnly')))switchWorkspace('references')
 else if(node===$('run'))switchWorkspace('generate')
}
function tabActivity(){
 const jobs={
  generate:active?'Render queue active':'',
  references:sourceBusy||importing&&!preparingCharacter?'Importing':indexBusy?'Indexing':'',
  tagger:pageWorking?'Matching pages':scanning&&$('pausePrep').disabled?'Analyzing images':'',
  learning:batchWorking?'Batch running':postBusy?'Checking a post':preparingCharacter?'Importing dataset':'',
  lora:qualityBusy||qualityStudy?.state==='rendering'?'Comparing checkpoints':healthBusy?'Checking dataset':scanning&&!$('pausePrep').disabled?'Preparing captions':'',
  review:active&&opt.running?'Optimizing':'',
  manga:active&&mgJobs.size?'Rendering panels':''
 }
 for(const tab of spaceTabs){
  const state=jobs[tab.dataset.space]
  if((tab.dataset.working||'')===state)continue
  if(state)tab.dataset.working=state
  else delete tab.dataset.working
  tab.title=state
  tab.setAttribute('aria-label',tab.textContent+(state?' · '+state:''))
 }
}
spaceTabs.forEach((tab,i)=>{
 tab.onclick=()=>switchWorkspace(tab.dataset.space,{focus:true})
 tab.onkeydown=e=>{
  const visible=spaceTabs.filter(t=>!t.hidden),n=visible.length,i=visible.indexOf(tab)
  const next={ArrowLeft:(i+n-1)%n,ArrowRight:(i+1)%n,Home:0,End:n-1}[e.key]
  if(next!==undefined){e.preventDefault();visible[next].click()}
 }
})
function stepWorkspace(delta){
 const available=spaceTabs.filter(t=>!t.hidden),i=available.findIndex(t=>t.dataset.space===currentSpace)
 available[(i+available.length+delta)%available.length].click()
}
document.body.dataset.space=currentSpace
if(window.matchMedia?.('(max-width:900px)').matches)$('refPane').open=false
setInterval(tabActivity,800)
$('jumpMixer').onclick=()=>openSection('mixer')
