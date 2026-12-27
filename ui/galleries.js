function matchControl(title,fn){
 const b=document.createElement('button');b.textContent=title
 b.onclick=async()=>{b.disabled=true;try{await fn()}catch(e){$('matchNote').textContent=e.message}finally{b.disabled=false}}
 return b
}
function matchLine(parent,tag,text){
 const e=document.createElement(tag);e.textContent=text;parent.append(e);return e
}
function openMatches(){openSection('pageMatches')}
const deferredLabels=new Set()
const queueView=()=>['priority','spot'].includes(val('matchFilter'))
const queueParams=()=>({...matchParams(),...(queueView()?{skip:[...deferredLabels]}:{})})
let lastPreview=null
async function advanceReview(){
 matchOffset=0
 await loadMatches()
 if(queueView())$('matchGrid').scrollIntoView?.({block:'start'})
}
function pageCard(r){
 const active=r.matches.some(m=>m.reviewKey)
 const card=document.createElement('div');card.style.cssText='padding:12px;border:1px solid #64748b77;border-radius:10px;overflow-wrap:anywhere;min-width:0'
 matchLine(card,'b','Page '+r.page+' · Gallery '+r.gid)
 matchLine(card,'p',r.title)
 const img=document.createElement('img')
 img.style.cssText='width:100%;height:184px;object-fit:contain;border-radius:6px'
 img.alt='Gallery '+r.gid+' page '+r.page;card.append(img)
 if(active)img.style.height='min(45vh,460px)'
 if(active&&lastPreview?.digest===r.digest)img.src=lastPreview.src
 else if(r.preview)img.src='data:image/jpeg;base64,'+r.preview
 else{
  img.hidden=true
  const load=matchControl('Load preview',async()=>{
   const data=await api('pagePreview',{gid:r.gid,page:r.page})
   if(!card.isConnected)return
   img.src='data:image/'+data.extension+';base64,'+data.content
   if(active)lastPreview={digest:r.digest,src:img.src}
   img.hidden=false;load.remove()
  })
  card.append(load)
  if(active&&$('previewQueue').checked&&$('pageMatches').open)queueMicrotask(()=>{
   if(card.isConnected&&card.getClientRects().length)load.click()
  })
 }
 if(r.matches.some(m=>m.unscored))card.append(matchControl('Score new labels',async()=>{
  await api('pageScoreNew',{gid:r.gid,page:r.page,digest:r.digest})
  await loadMatches()
 }))
 matchLine(card,'p',r.matches.length+' page labels · '+r.lessons+' saved Danbooru lessons at scan time')
 const weak=document.createElement('details')
 matchLine(weak,'summary','Weak or missing scores')
 for(const m of r.matches){
  const line=document.createElement('div')
  line.style.cssText='padding:9px 0;border-top:1px solid #64748b55;touch-action:pan-y'
  const pct=s=>s==null?'—':Math.round(100*s)+'%'
  if(m.reviewKey)matchLine(line,'small',m.priority+' · '+m.priorReviews+' previous reviews').style.display='block'
  matchLine(line,'b',m.label+' · '+(m.unscored?'Not scanned':m.kind==='manual'?'Manual only':pct(m.score)))
  const status=m.decision==='yes'?'Confirmed':m.decision==='no'?'Rejected':m.unscored?'Score new labels to check':({match:'Suggested match',review:'Review',weak:'Weak or missing',manual:'Needs manual review'})[m.state]
  matchLine(line,'small',(m.tag?m.tag+' · ':'')+status+(m.raw!==m.score?' · Original '+pct(m.raw):'')).style.display='block'
  const buttons=document.createElement('div');buttons.className='row'
  const vote=async value=>{
   if(line.dataset.saving)return
   line.dataset.saving='1'
   try{
    await api('pageVote',{gid:r.gid,page:r.page,digest:r.digest,label:m.label,vote:value})
    if(m.reviewKey)await advanceReview()
    else await loadMatches()
   }finally{delete line.dataset.saving}
  }
  const yes=matchControl('Confirm',()=>vote('yes')),no=matchControl('Reject',()=>vote('no'))
  buttons.append(yes,no)
  if(m.reviewKey)buttons.append(matchControl('Skip',async()=>{
   if(line.dataset.saving)return
   deferredLabels.add(m.reviewKey)
   await advanceReview()
  }))
  if(m.decision!=='auto')buttons.append(matchControl('Reset',()=>vote('auto')))
  let start=null
  line.onpointerdown=e=>{if(!e.target.closest('button')){start=[e.clientX,e.clientY];line.setPointerCapture?.(e.pointerId)}}
  line.onpointercancel=()=>{start=null}
  line.onpointerup=e=>{
   if(!start)return
   const dx=e.clientX-start[0],dy=e.clientY-start[1];start=null
   if(Math.abs(dx)>55&&Math.abs(dx)>Math.abs(dy)*2)(dx>0?yes:no).click()
  }
  line.append(buttons)
  ;(!m.reviewKey&&m.state==='weak'&&!m.unscored&&m.decision==='auto'&&val('matchFilter')!=='weak'?weak:card).append(line)
 }
 if(weak.children.length>1)card.append(weak)
 if(r.unsupported.length){
  const more=document.createElement('details')
  matchLine(more,'summary','Gallery metadata ('+r.unsupported.length+')')
  more.open=val('matchFilter')==='metadata'
  matchLine(more,'p',r.unsupported.join(' · '));card.append(more)
 }
 return card
}
async function loadMatches(){
 const request=++matchRequest
 $('matchCut').disabled=['metadata','manual'].includes(val('matchFilter'))
 const data=await api('pageList',queueParams())
 if(request!==matchRequest||!data?.rows)return
 $('matchNote').textContent=''
 if(!data.rows.length&&matchOffset){matchOffset=0;return loadMatches()}
 $('matchGrid').replaceChildren(...data.rows.map(pageCard))
 $('matchCount').textContent=data.total?(matchOffset+1)+'–'+(matchOffset+data.rows.length)+' of '+data.total:'No pages found'
 $('previewQueueOption').hidden=!queueView()
 $('priorityHelp').hidden=val('matchFilter')!=='priority'
 $('restoreSkipped').hidden=!queueView()||!deferredLabels.size
 if(queueView()){
  $('matchCount').textContent=data.total?'Page '+(matchOffset+1)+' of '+data.total+' · '+data.remaining+' labels remaining':'No pending labels for these filters'
 }
 $('matchPrev').disabled=!matchOffset
 $('matchNext').disabled=matchOffset+(queueView()?1:8)>=data.total
 $('matchExport').disabled=!data.total
}
let gallerySaving=false
function showGalleryLearning(g){
 if(!g)return
 $('galleryMode').value=g.mode
 $('galleryBadge').textContent=g.mode==='off'?'· Off':g.mode==='auto'?'· Reviewed + automatic':'· Reviewed only'
 $('galleryReport').textContent=$('galleryHealth').textContent=gallerySummary(g)
 $('galleryMode').disabled=false
}
$('galleryMode').onchange=async()=>{
 const mode=val('galleryMode')
 gallerySaving=true;$('galleryMode').disabled=true
 try{showGalleryLearning(await api('pageLearning',{mode}))}
 catch(e){
  $('matchNote').textContent=e.message
  await matchState(true).catch(()=>{})
 }finally{gallerySaving=false;$('galleryMode').disabled=false;matchStamp=''}
}
function labelProgress(q){
 return [q.paused?'Paused':q.running?'Scoring new labels':'Finished',q.done+' / '+q.total+' pages updated',q.failed?q.failed+' unchanged':'',q.detail].filter(Boolean).join(' · ')
}
async function labelCommand(command){
 const q=await api('pageLabelQueue',{command})
 await matchState(true)
 if(command==='start'&&!q.total)$('matchNote').textContent='All saved pages are up to date.'
}
let updatingLabels=false
async function matchState(force=false){
 const d=await api('pageState')
 if(!d?.jobs)return
 pageWorking=!!d.labels?.running||d.jobs.some(j=>j.state==='queued')
 const stamp=JSON.stringify(d)
 if(!force&&stamp===matchStamp)return
 matchStamp=stamp
 if(!gallerySaving||force)showGalleryLearning(d.learning)
 const n=d.galleries.reduce((a,g)=>a+g.count,0)
 $('pageBadge').textContent=n?'· '+n+' pages':''
 $('pageStatus').textContent=d.status||(n?'Matches saved locally.':'Paste a gallery link or choose a title from the watchlist.')
 const old=val('matchGallery')
 $('matchGallery').replaceChildren(new Option('All galleries','0'),...d.galleries.map(g=>new Option(g.title+' ('+g.count+')',g.gid)))
 if(d.galleries.some(g=>String(g.gid)===old))$('matchGallery').value=old
 const panel=$('labelQueue'),q=d.labels
 const finishedLabels=updatingLabels&&q&&!q.running&&!q.paused
 updatingLabels=!!q?.running
 panel.replaceChildren()
 if(q?.total)matchLine(panel,'span',labelProgress(q))
 const command=q?.paused?'resume':q?.running?'pause':'start'
 panel.append(matchControl(command==='pause'?'Pause label update':command==='resume'?'Resume label update':q?.failed?'Retry missing labels':'Score new labels across all saved galleries',()=>labelCommand(command)))
 const area=$('matchJobs');area.replaceChildren()
 const jobs=[...d.jobs,...d.galleries.filter(g=>!d.jobs.some(j=>j.gid===g.gid)).map(g=>({gid:g.gid,state:'batch',done:g.count}))]
 for(const j of jobs){
  const row=document.createElement('div');row.className='row'
  matchLine(row,'span','#'+j.gid+' · '+j.state+' · '+j.done+(j.total?' / '+j.total:'')+(j.skipped?' · '+j.skipped+' skipped':'')+(j.detail?' · '+j.detail:''))
  const job=async command=>{await api('pageJob',{gid:j.gid,command});await matchState(true)}
  if(j.state==='queued')row.append(matchControl('Pause',()=>job('paused')))
  if(j.state==='paused')row.append(matchControl('Resume',()=>job('queued')))
  if(j.state==='complete'&&j.skipped)row.append(matchControl('Retry missing',()=>job('rescan')))
  if(j.state!=='queued')row.append(matchControl('Remove',async()=>{
   if(confirm('Remove saved page matches and reviews for gallery '+j.gid+'?'))await job('remove')
  }))
  area.append(row)
 }
 if(force||finishedLabels||!$('matchGrid').children.length||!queueView()&&!document.activeElement?.closest('#matchGrid')&&matchOffset===0&&$('matchGrid').children.length<8)await loadMatches()
 else $('matchNote').textContent='Scan updated. Refresh to see the latest pages.'
}
$('ehQuery').onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();$('ehSearch').click()}}
$('ehSearch').onclick=async()=>{
 const note=$('ehNote'), hits=$('ehHits')
 hits.replaceChildren();note.textContent='Searching public gallery titles…';$('ehSearch').disabled=true
 try{
  const results=await api('gallerySearch',{words:val('ehQuery'),phrase:$('ehPhrase').checked,exclude:val('ehExclude'),depth:num('ehDepth')})
  note.textContent=results.length?results.length+' found. Scan all pages opens Page matches. Add to batch lets you choose an action.':'No matching titles. Try fewer words.'
  for(const item of results){
   const row=document.createElement('div'),title=document.createElement('p')
   title.textContent=item.title;row.append(title)
   function action(label,fn){
    const b=document.createElement('button');b.textContent=label
    b.onclick=async()=>{b.disabled=true;try{await fn()}catch(e){note.textContent=e.message}finally{b.disabled=false}}
    row.append(b)
   }
   action('Scan all pages',()=>matchGalleryLink(item.link))
   action('Use in References',()=>{
    const links=val('sourceLinks').split(/\r?\n/).map(t=>t.trim()).filter(Boolean)
    $('sourceLinks').value=[...new Set([...links,item.link])].join('\n')
    openSection('sources')
    $('sourceMsg').textContent='Link added. Choose Add to active project to browse the gallery.'
   })
   action('Add to batch',()=>{
    if(batchBusy||batchKnown||$('batchLinks').disabled)throw Error('Finish and archive the current batch first.')
    const links=val('batchLinks').split(/\r?\n/).map(t=>t.trim()).filter(Boolean)
    if(links.includes(item.link))throw Error('Already in Source links.')
    $('batchLinks').value=[...links,item.link].join('\n')
    if(['learn','character'].includes(val('batchMode'))){preferenceLoaded=true;$('batchMode').value='study';batchHint()}
    note.textContent='Added to Source links. Review the action below and select Start scan.'
   })
   hits.append(row)
  }
 }catch(e){note.textContent=e.message}finally{$('ehSearch').disabled=false}
}
async function matchGalleryLink(link){
 const origin=currentSpace
 await api('pageEnqueue',{link})
 if(currentSpace===origin)openMatches()
 $('matchNote').textContent='Queued for local analysis.'
 await matchState(true)
}
bind('browseMatches',openMatches)
bind('fromWatch',openWatches)
bind('matchStart',()=>matchGalleryLink(val('matchLink').trim()))
$('previewQueue').onchange=()=>{if($('previewQueue').checked)loadMatches().catch(e=>$('matchNote').textContent=e.message)}
bind('restoreSkipped',()=>{deferredLabels.clear();matchOffset=0;return loadMatches()})
bind('matchNext',()=>{matchOffset+=queueView()?1:8;return loadMatches()})
bind('matchPrev',()=>{matchOffset=Math.max(0,matchOffset-(queueView()?1:8));return loadMatches()})
bind('matchRefresh',()=>{$('matchNote').textContent='';return matchState(true)})
bind('matchExport',async()=>save('gallery-page-matches.json',(await api('pageExport',queueParams())).rows))
for(const id of ['matchGallery','matchQuery','matchFilter','matchCut'])$(id).oninput=()=>{
 clearTimeout(matchDebounce);matchOffset=0
 matchDebounce=setTimeout(()=>loadMatches().catch(e=>{$('matchNote').textContent=e.message}),220)
}
$('pageMatches').ontoggle=()=>{if($('pageMatches').open)matchState(true).catch(e=>{$('matchNote').textContent=e.message})}
scheduleRead(6000,()=>{if(!document.hidden&&($('pageMatches').open||pageWorking))return matchState().catch(()=>{})})

let watchView=null, watchOffset=0, watchLast='', watchUnread=null
const watchButton=(name,fn)=>{
 const b=document.createElement('button');b.textContent=name
 b.onclick=async()=>{try{await fn()}catch(e){$('watchMsg').textContent=e.message}}
 return b
}
function openWatches(){openSection('watchPanel')}
async function listTitles(rule,offset=0){
 const items=await api('watchList',{id:rule.id,offset})
 watchView=rule.id;watchOffset=offset
 const box=$('watchResults');box.hidden=false;box.replaceChildren()
 const row=document.createElement('div');row.className='row'
 const name=document.createElement('b');name.textContent=rule.words+' · '+(items.length?offset+1:0)+'–'+(offset+items.length)+' of '+rule.total
 row.append(name)
 if(offset)row.append(watchButton('Previous',()=>listTitles(rule,offset-25)))
 if(offset+items.length<rule.total)row.append(watchButton('Next',()=>listTitles(rule,offset+25)))
 row.append(watchButton('Close list',()=>{box.hidden=true;watchView=null}))
 box.append(row)
 for(const item of items){
  const entry=document.createElement('div');entry.style.cssText='padding:10px 0;border-bottom:1px solid #64748b66;overflow-wrap:anywhere'
  const title=document.createElement('p')
  title.textContent=(item.unread?'New · ':'')+(item.pending?'Queued · ':'')+item.title
  entry.append(title,watchButton('Match pages',()=>matchGalleryLink(item.link)),watchButton('Use in batch',()=>{
   if(batchKnown)throw Error('Export and clear the previous batch before adding a gallery.')
   const current=val('batchLinks').trim().split('\n').filter(Boolean)
   openBatch([...new Set([...current,item.link])].join('\n'))
   preferenceLoaded=true;$('batchMode').value='study';batchHint()
  }),watchButton('Copy link',async()=>{await navigator.clipboard.writeText(item.link);$('watchMsg').textContent='Gallery link copied.'}))
  box.append(entry)
 }
}
async function watches(op='watchState',args={}){
 const data=await api(op,args)
 if(!data?.rules)return
 if(op!=='watchState')$('watchMsg').textContent=''
 if($('batchPanel').open&&!batchKnown&&!batchBusy&&data.rules.some(r=>r.enabled&&r.mode!=='notify'))batchAction('batchState')
 const token=JSON.stringify(data.rules)
 if(token===watchLast)return
 watchLast=token
 const unread=data.rules.reduce((n,r)=>n+r.unread,0)
 $('watchBadge').textContent=unread?'· '+unread+' new':''
 $('watchAlert').hidden=!unread
 $('watchAlert').textContent=unread+' new gallery matches'
 if(watchUnread!==null&&unread>watchUnread&&window.Notification?.permission==='granted'&&$('notify').checked)new Notification('Studio · New gallery matches',{body:'Open the gallery watchlist to review.'})
 watchUnread=unread
 const box=$('watchRules');box.replaceChildren()
 if(!data.rules.length)$('watchForm').open=true
 if(watchView&&!data.rules.some(r=>r.id===watchView)){watchView=null;$('watchResults').hidden=true}
 for(const r of data.rules){
  const card=document.createElement('div'),title=document.createElement('b'),status=document.createElement('p'),row=document.createElement('div')
  row.className='row';card.style.cssText='padding:12px 0;border-top:1px solid #64748b66;overflow-wrap:anywhere'
  title.textContent=r.words+' · '+r.total+' found · '+r.unread+' new'
  const action={match:'Match all gallery pages',notify:'Notify only',study:'Artist study',dataset:'Caption drafts'}[r.mode]
  const timing=!r.enabled?'Paused':r.searching?'Checking…':!r.due?'Check scheduled': 'Next check '+new Date(r.due*1000).toLocaleString()
  status.textContent=[timing,r.checked?'Last checked '+new Date(r.checked*1000).toLocaleString():'',r.depth+' pages every '+r.hours+'h',action,r.phrase?'Phrase':'',r.exclude?'Exclude '+r.exclude:'',r.pending?r.pending+(r.mode==='match'?' waiting for page matching':' waiting for empty batch queue'):'',r.error].filter(Boolean).join(' · ')
  const command=op=>watches(op,{id:r.id})
  row.append(watchButton('View matches',()=>listTitles(r)))
  if(['match','notify'].includes(r.mode))row.append(watchButton(r.mode==='match'?'Change to notify only':'Auto-match new pages',()=>watches('watchMode',{id:r.id,mode:r.mode==='match'?'notify':'match'})))
  if(r.enabled&&!r.searching)row.append(watchButton('Check now',()=>command('watchNow')))
  row.append(watchButton(r.enabled?'Pause':'Resume',()=>command('watchToggle')))
  if(r.unread)row.append(watchButton('Mark read',()=>command('watchRead')))
  row.append(watchButton('Remove',()=>{if(confirm('Remove this watch and its match list? Saved projects and batches stay intact.'))return command('watchRemove')}))
  card.append(title,status,row);box.append(card)
  if(watchView===r.id)await listTitles(r,Math.min(watchOffset,Math.max(0,r.total-1)))
 }
}
$('watchAlert').onclick=openWatches
$('watchAll').onchange=$('watchMode').onchange=()=>{
 $('watchFull').hidden=['notify','match'].includes(val('watchMode'))
 $('watchLimit').hidden=$('watchFull').hidden||$('watchAll').checked
}
$('watchAdd').onclick=async()=>{
 try{
  await watches('watchAdd',{words:val('watchWords'),exclude:val('watchExclude'),depth:num('watchDepth'),hours:num('watchHours'),images:num('watchImages'),allGallery:$('watchAll').checked,phrase:$('watchPhrase').checked,mode:val('watchMode')})
  $('watchForm').open=false;$('watchWords').value='';$('watchExclude').value=''
 }catch(e){$('watchMsg').textContent=e.message}
}
const pollWatches=()=>watches().catch(e=>{$('watchMsg').textContent=e.message})
$('watchPanel').ontoggle=()=>{if($('watchPanel').open)pollWatches()}

scheduleRead(8000,()=>{if(!document.hidden)return pollWatches()})
pollWatches()

let postResult=null,postBusy=false
function postStats(output,truth,cut){
 const p=Object.keys(output).filter(t=>output[t]>=cut)
 const matched=truth.filter(t=>p.includes(t))
 const pct=n=>n?(100*matched.length/n).toFixed(1)+'%':'—'
 return {line:'Precision '+pct(p.length)+' · Recall '+pct(truth.length)+' · F1 '+pct((p.length+truth.length)/2),matched,missed:truth.filter(t=>!p.includes(t)),extra:p.filter(t=>!truth.includes(t))}
}
function reportPost(){
 const box=$('postReport');box.replaceChildren()
 if(!postResult)return
 const {raw,scores,truth,preview,post}=postResult
 const supported=truth.filter(t=>vocabulary.has(t)),cut=num('cut')/100
 const a=postStats(raw,supported,cut),b=postStats(scores,supported,cut)
 const im=document.createElement('img');im.src='data:image/jpeg;base64,'+preview;im.width=148;im.style.maxWidth='100%';im.alt='Checked post '+post;box.append(im)
 function line(s){const p=document.createElement('p');p.textContent=s;box.append(p)}
 line('Post '+post+' · Cutoff '+cut.toFixed(2)+' · Scored before learning')
 line('Original · '+a.line);line('With prior corrections · '+b.line)
 for(const [name,list] of [['Visual metadata · scored',postResult.visualMeta||[]],['Other metadata · reference only',postResult.otherMeta||[]],['Matched',b.matched],['Missed',b.missed],['Extra',b.extra],['Unsupported · excluded',truth.filter(t=>!vocabulary.has(t))],['Changed decisions',Object.keys(raw).filter(t=>(raw[t]>=cut)!==(scores[t]>=cut))]]){
  const info=document.createElement('details'),summary=document.createElement('summary')
  summary.textContent=name+' ('+list.length+')';info.append(summary)
  info.append(document.createTextNode(list.map(t=>raw[t]===undefined?t:t+' '+raw[t].toFixed(3)+' → '+scores[t].toFixed(3)).join(', ')));box.append(info)
 }
}
function togglePost(v){postBusy=v;for(const k of ['postUrl','postMode','checkPost','forgetPost'])$(k).disabled=v}
async function checkPost(){
 if(postBusy)return
 togglePost(true);postResult=null;reportPost();$('forgetPost').hidden=true
 $('postStatus').textContent='Fetching post and analyzing pixels locally…'
 try{
  const result=await api('postCheck',{url:val('postUrl').trim(),learn:$('postMode').selectedIndex===0})
  postResult=result
  $('postStatus').textContent=(result.learned?'Learned after scoring.':result.duplicate?'Already learned. Excluded this example from scoring.':'Test only. No changes.')+' '+result.count+' saved lessons.'
  $('forgetPost').hidden=!(result.learned||result.duplicate)
  reportPost();showArchives().catch(()=>{})
 }catch(e){$('postStatus').textContent=e.message}finally{togglePost(false)}
}
bind('checkPost',checkPost)
$('postUrl').addEventListener('paste',e=>{
 const link=e.clipboardData?.getData('text/plain')?.trim()
 if(!link||postBusy)return
 if(!/^https:\/\/danbooru\.donmai\.us\/posts\/\d+(?:\.json)?\/?(?:[?#]\S*)?$/.test(link)){
  e.preventDefault();openBatch(link);return
 }
 e.preventDefault();$('postUrl').value=link;checkPost()
})
$('postUrl').onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();checkPost()}}
$('cut').addEventListener('input',reportPost)
bind('forgetPost',async()=>{
 if(!postResult||postBusy)return
 togglePost(true)
 try{
  const count=await api('forgetPost',{post:postResult.lesson})
  showArchives().catch(()=>{})
  $('postStatus').textContent='Lesson removed. '+count+' saved lessons. Displayed scores are from the previous check.'
  $('forgetPost').hidden=true
 }finally{togglePost(false)}
})

function reliability(){
 const box=$('reliability');box.replaceChildren()
 const labeled=refs.filter(r=>r.answer?.some(t=>vocabulary.has(t))&&scans.get(r)?.full)
 if(!labeled.length)return
 const title=document.createElement('h4')
 title.textContent='Local label agreement · '+labeled.length+' labeled image'+(labeled.length===1?'':'s')
 box.append(title)
 for(const [lo,hi] of [[.85,1.01],[.60,.85],[.35,.60],[.05,.35]]){
  const row=document.createElement('p')
  function tally(adjusted){
   let n=0,k=0
   for(const item of labeled){
    const pred=(adjusted&&corrections.get(item))||scans.get(item).full
    for(const [tag,score] of Object.entries(pred)){
     if(score<lo||score>=hi)continue
     n++;if(item.answer.includes(tag))k++
    }
   }
   return n?k+'/'+n+' ('+Math.round(100*k/n)+'%)':'—'
  }
  row.textContent=lo.toFixed(2)+(hi>1?' and up':' to below '+hi.toFixed(2))+' · Original '+tally(false)+' · Adjusted '+tally(true)
  box.append(row)
 }
 const p=document.createElement('small')
 p.textContent='Each fraction counts listed tags among predictions in that score range, across labeled full images. These are sample results. Incomplete labels or a small set can be misleading. Local labels never update the tagger.'
 box.append(p)
}

const styleItems=new WeakMap(),characterItems=new WeakMap()
let projectItems=styleItems,trainingTarget='style'
let stopNight=false
$('pausePrep').onclick=()=>{stopNight=true;$('prepInfo').textContent='Pausing after this image…'}
$('startPrep').onclick=async()=>{
 const info=$('prepInfo')
 if(active||importing||sourceBusy||scanning){info.textContent='Wait for the current job to finish, then resume.';return}
 const files=refs.filter(r=>r.file&&!projectItems.get(r)?.caption?.trim()&&(!projectItems.get(r)?.role||projectItems.get(r).role==='skip'))
 if(!files.length){info.textContent='No images without captions to prepare. Add original files or choose Use as reference on gallery pages.';return}
 const cutoff=num('cut')/100,adjust=$('useLearning').checked
 stopNight=false;scanning=true
 const buttons=['trainTarget','startPrep','remove','clear','loadStyle','projectExport','saveStyle','joinSource']
 const was=buttons.map(k=>$(k).disabled)
 buttons.forEach(k=>$(k).disabled=true);$('pausePrep').disabled=false
 let done=0,empty=0
 const meter=$('prepMeter');meter.hidden=false;meter.max=files.length;meter.value=0
 try{
  for(const r of files){
   if(stopNight||active)break
   info.textContent='Checking '+(meter.value+1)+' of '+files.length+' · '+r.name
   await analyzeItem(r,false)
   const scores=adjust&&corrections.get(r)||scans.get(r).full
   const caption=Object.keys(scores).filter(k=>scores[k]>=cutoff).sort((a,b)=>scores[b]-scores[a]).map(k=>k.replaceAll('_',' ')).join(', ')
   const old=projectItems.get(r)
   if(!caption)empty++
   else if(refs.includes(r)&&!old?.caption?.trim()&&(!old?.role||old.role==='skip')){
    projectItems.set(r,{role:'skip',caption});done++
    if(selectedRef()===r)showProject()
   }
   meter.value++
  }
  info.textContent=(meter.value===files.length?'Finished':'Paused')+' · '+done+' captions drafted · '+empty+' without matching tags. Review before assigning. Save style project before closing.'
 }catch(e){info.textContent='Stopped after '+meter.value+' files. '+e.message+' Resume to skip existing captions.'}
 finally{scanning=false;$('pausePrep').disabled=true;buttons.forEach((k,i)=>$(k).disabled=was[i]);showProject();renderScan()}
}
