let opt={},deck=[],pos=0,changes=[],pointer=null,zoomed=false,checking=false
function referenceInfo(){
 $('refHelp').textContent={refs:groupRefs().filter(r=>r.file).length+' original images available. Add files in References first.',marked:'Use only images with both regions marked. Include a separate box around one eye.',saved:'Reuse the selected experiment’s original measurements.',local:'Use measurements saved on this device. No source files are included.'}[val('targetLab')]
}
function budget(){
 $('memoryLabel').hidden=!desktopProjects
 $('freshLab').hidden=val('origin')==='resume'
 const n=4*num('rounds')-(val('origin')==='resume'?(opt.study?.pending.length||0):0)
 $('labBudget').textContent='Up to '+n+' images. A render already started can finish after the cutoff. Plug in and leave the app open.'
 referenceInfo()
}
function showLab(){
 const s=opt.study
 $('labHistory').hidden=!s;$('rateLab').disabled=!s?.items.length
 $('haltLab').disabled=!opt.running;$('beginLab').disabled=!!opt.running||active||checking
 if(!s)return
 $('leader').textContent=s.name+' · '+s.profile.count+' references · '+s.items.length+' images · '+s.message+' · CFG '+s.best.cfg+' · '+(s.best.tags.map(i=>s.lines[i]).join(', ')||'Original prompt')
 $('trend').textContent='Completed batches '+s.round+' · Partial batch '+s.pending.length+'/4 · '+s.weights.join(' / ')+' eyes, face, frame · Leader score vs candidate below'
 const focus=Object.keys(opt.nextFocus||{})
 const preserve=opt.nextPreserve||[]
 $('focusHint').hidden=!focus.length&&!preserve.length
 $('focusHint').textContent=['Next batch',focus.length?'Improve · '+focus.join(', '):'',preserve.length?'Preserve · '+preserve.join(', '):'',s.projectMemory?opt.memoryCount+' project images with reasons.':'Based on the last 32 images in this study.'].filter(Boolean).join('  /  ')
 $('labLog').replaceChildren()
 for(const [i,r] of s.log.entries()){
  let li=document.createElement('li')
  li.textContent=r.leaderScore+' vs '+r.candidateScore+' · '+r.decision+' · CFG '+r.candidate.cfg+' · '+(r.candidate.tags.map(k=>s.lines[k]).join(', ')||'Base')
  if(Object.keys(r.focus||{}).length)li.textContent+=' · Review focus · '+Object.keys(r.focus).join(', ')
  if(Object.keys(r.preserve||{}).length)li.textContent+=' · Preserve '+Object.keys(r.preserve).join(', ')+' · Candidate deduction '+r.keepCost
  $('labLog').append(li)
 }
}
async function syncOpt(key=val('past')||linkedStudy){
 opt=await api('optState',{key});for(const r of results.values())if(opt.votes[r.file])r.star=opt.votes[r.file]===1
 $('past').replaceChildren(...opt.names.map(([k,n])=>new Option(n+' · '+k.slice(0,5),k)))
 $('past').disabled=!opt.names.length
 if(!opt.names.length)$('past').add(new Option('No experiments saved',''))
 if(opt.study)$('past').value=opt.study.id
 if(opt.local&&!Array.from($('targetLab').options).some(o=>o.value==='local')){
  $('targetLab').add(new Option('Local measurement profile','local'))
  if(!groupRefs().length)$('targetLab').value='local'
 }
 showLab();budget()
}
bind('optOpen',async()=>{$('lab').showModal();$('labMessage').textContent='';await syncOpt()})
$('past').onchange=()=>{linkedStudy=val('past');return syncOpt()}
for(const k of ['origin','rounds','targetLab'])$(k).oninput=budget
$('exitLab').onclick=()=>$('lab').close()
$('haltLab').onclick=()=>{if(checking){checking=false;return}if(opt.running)$('stop').click()}
$('copyLeader').onclick=()=>{
 const s=opt.study
 const original=Object.fromEntries(['scene','style','lighting','negative','framing'].map(k=>[k,s.editorPrompt?.[k]??val(k)]))
 const winner=s.leaderPrompt
 apply({...s.base,cfg:s.best.cfg,negative:winner?.negative??s.base.negative,scene:winner?.positive??s.base.positive,framing:'',lighting:'',style:s.best.tags.map(i=>s.lines[i]).join(', '),mode:'Single image',frame:'Custom',light:'Custom'})
 loadedEdits={original,signature:editorSignature()};$('include_leader').checked=true;update()
 $('lab').close();switchWorkspace('generate');window.scrollTo(0,0)
}
$('restoreLab').onclick=()=>{
 const s=opt.study
 apply(s.editorPrompt||{scene:s.base.positive,negative:s.base.negative,framing:'',lighting:'',style:'',frame:'Custom',light:'Custom'})
 $('lab').close();switchWorkspace('generate');window.scrollTo(0,0)
}
async function collectMeasures(target){
 if(target==='marked')return groupRefs().filter(r=>r.f[0]&&r.f[1]&&r.f[2]).slice(0,500).map(r=>({frame:r.f[0],face:r.f[1],eyes:[r.f[2]]}))
 if(target!=='refs')return []
 const all=groupRefs().filter(r=>r.file),n=Math.min(all.length,12),rows=[]
 for(let j=0;j<n;j++){
  if(!checking)throw Error('Stopped before rendering.')
  $('labMessage').textContent='Measuring reference '+(j+1)+' of '+n
  const r=all[Math.round(j*(all.length-1)/Math.max(1,n-1))],url=URL.createObjectURL(r.file)
  try{
   let im=await getImage(url),c=document.createElement('canvas'),k=Math.min(1,768/Math.max(im.width,im.height))
   c.width=im.width*k;c.height=im.height*k;c.getContext('2d').drawImage(im,0,0,c.width,c.height)
   rows.push(await api('optMeasure',{image:c.toDataURL('image/jpeg',.89).split(',')[1]}))
  }finally{URL.revokeObjectURL(url)}
 }
 return rows
}
$('beginLab').onclick=async()=>{
 const msg=$('labMessage'),resume=val('origin')==='resume',target=val('targetLab')
 try{
  const p=resume?opt.study?.base:base()
  if(!resume)checkMix(p)
  if(!p?.positive||!p.model)throw Error('Select a saved experiment or fill in the prompt and checkpoint.')
  if(!resume&&target==='saved'&&!opt.study)throw Error('Choose a saved experiment first.')
  for(const field of $('lab').querySelectorAll('input[type=number]'))if(!field.closest('[hidden]')&&!field.reportValidity())return
  const payload={key:val('past'),name:val('studyName'),base:p,batches:num('rounds'),hours:num('hours'),lines:val('choices'),step:num('cfgDelta'),weights:['owEye','owFace','owFrame'].map(num),margin:num('gain'),influence:num('influence'),saved:target==='saved'?val('past'):null,local:target==='local'}
  if(!resume){
   payload.projectMemory=desktopProjects&&$('projectMemory').checked
   payload.editorPrompt=Object.fromEntries(['scene','framing','lighting','style','negative','frame','light','promptMode'].map(k=>[k,val(k)]))
  }
  if(!confirm((resume?'Resume '+opt.study.name:'Start '+payload.name)+'?\n'+$('labBudget').textContent+'\n'+p.model+' · '+p.width+' × '+p.height+' · '+p.steps+' steps\n'+((resume?opt.study.projectMemory:payload.projectMemory)?'Project swipe memory on\n':'Experiment-only feedback\n')+p.positive))return
  checking=true;$('beginLab').disabled=true;$('haltLab').disabled=false
  if(!resume)payload.measurements=await collectMeasures(target)
  if(!checking)throw Error('Stopped before submitting.')
  const answer=await api(resume?'optResume':'optStart',payload)
  msg.textContent='Started. Settings and results are saved after each image.'
  linkedStudy=answer.key;await syncOpt(answer.key);await poll()
 }catch(e){msg.textContent=e.message}
 finally{checking=false;showLab()}
}
const passOptions=['Face','Eyes','Anatomy','Art style','Missing tags','Character accuracy','Composition','Lighting']
let reasonWrites=Promise.resolve()
function showReasons(){
 const last=changes.at(-1)
 const r=last?.direction?deck[last.idx]:null
 $('passFeedback').hidden=!r
 if(!r)return
 const keep=last.direction===1
 $('reasonLabel').textContent='Image '+(last.idx+1)+(keep?' · What should stay?':' · What needs work?')+' Optional.'
 for(const b of $('reasonList').children){
  b.textContent=keep&&b.dataset.reason==='Missing tags'?'Matched tags':b.dataset.reason
  b.setAttribute('aria-pressed',String(!!opt.reasons?.[r.file]?.includes(b.textContent)))
 }
}
for(const option of passOptions){
 const b=document.createElement('button')
 b.textContent=b.dataset.reason=option
 b.onclick=()=>{
  const reason=b.textContent
  const last=changes.at(-1)
  if(voting||!last?.direction)return
  const file=deck[last.idx].file
  const saved=opt.reasons??={}
  const selected=new Set(saved[file]||[])
  if(selected.has(reason))selected.delete(reason)
  else selected.add(reason)
  const reasons=saved[file]=[...selected]
  showReasons()
  $('reasonStatus').textContent=''
  reasonWrites=reasonWrites.then(async()=>{
   try{await api('optVote',{file,vote:last.direction,reasons})}
   catch(e){
    $('reasonStatus').textContent='Could not save reasons for '+file+' · '+e.message
    if(saved[file]===reasons){
     try{saved[file]=(await api('optState')).reasons?.[file]||[]}catch{saved[file]=[]}
     showReasons()
    }
   }
  })
 }
 $('reasonList').append(b)
}
function displayCard(){
 showReasons()
 const r=deck[pos],im=$('cardImage')
 im.style.transform='';$('gesture').textContent=''
 $('undoCard').disabled=!changes.length
 for(let k of ['skipCard','keepCard','passCard'])$(k).disabled=!r
 $('zoomCard').disabled=!r?.faceBox
 $('zoomCard').textContent=zoomed?'Full image':'Face & eyes'
 $('cardCount').textContent=r?(pos+1)+' / '+deck.length+' · '+r.file:'Review complete'
 $('cardMeta').textContent=r?[r.settings?.label,r.points!=null?'Score '+r.points+' · Face '+r.face+' · Eyes '+(r.eyes.join(' / ')||'undetected'):'',({'1':'Kept','-1':'Passed'})[opt.votes[r.file]],opt.reasons?.[r.file]?.join(', ')].filter(Boolean).join(' · '):'All caught up. Your images remain in the gallery.'
 im.hidden=!r;if(!r)return
 im.src=r.url||'archive/'+r.id+'.png'
 if(zoomed&&r.faceBox){
  const [l,t,x,y]=r.faceBox
  im.style.transformOrigin='center'
  im.style.transform='scale('+Math.min(4,.88/Math.max(x-l,y-t))+') translate('+(50-(l+x)*50)+'%, '+(50-(t+y)*50)+'%)'
 }else im.style.transformOrigin='center'
}
async function startCards(study){
 await reasonWrites
 $('reasonStatus').textContent=''
 await syncOpt()
 deck=study?[...opt.study.items].reverse():[...results.values()].reverse().map(r=>opt.study?.items.find(o=>o.file===r.file)||r)
 if(!deck.length&&!study&&opt.study)deck=[...opt.study.items].reverse()
 deck.sort((a,b)=>Number(!!opt.votes[a.file])-Number(!!opt.votes[b.file]))
 pos=0;changes=[];zoomed=false;$('cards').showModal();displayCard()
}
let voting=false
async function vote(value){
 if(voting)return
 voting=true
 try{
  const undo=value===null,idx=undo?changes.at(-1)?.idx:pos,r=deck[idx]
  if(!r)return
  let v=undo?changes.at(-1).old:value
  await reasonWrites
  const saved=opt.reasons??={}
  const oldReasons=saved[r.file]||[]
  const reasons=undo?changes.at(-1).oldReasons:v===opt.votes[r.file]?oldReasons:[]
  if(v!==0||undo){
   await api('optVote',{file:r.file,vote:v,reasons})
   saved[r.file]=reasons
  }
  if(undo){changes.pop();pos=idx}else{changes.push({idx,old:opt.votes[r.file]||0,oldReasons,direction:v});pos++}
  if(v!==0||undo){opt.votes[r.file]=v;const card=results.get(r.id);if(card){card.star=v===1;gallery()}}
  displayCard()
 }catch(e){$('cardMeta').textContent=e.message}finally{voting=false}
}
bind('openCards',()=>startCards(false));bind('rateLab',()=>startCards(true))
$('exitCards').onclick=()=>$('cards').close()
$('cards').onclose=async()=>{await reasonWrites;if($('lab').open)syncOpt()}
$('zoomCard').onclick=()=>{zoomed=!zoomed;displayCard()}
for(const [id,v] of [['passCard',-1],['keepCard',1],['skipCard',0],['undoCard',null]])$(id).onclick=()=>vote(v)
$('cards').onkeydown=e=>{const keys={ArrowLeft:-1,ArrowRight:1,ArrowDown:0,Backspace:null};if(e.key in keys){e.preventDefault();if(!e.repeat)vote(keys[e.key])}}
const pad=$('deck')
pad.onpointerdown=e=>{if(e.isPrimary){pointer=e.clientX;pad.setPointerCapture(e.pointerId)}}
pad.onpointermove=e=>{
 if(pointer===null||!e.isPrimary)return
 const dx=e.clientX-pointer
 $('cardImage').style.transform='translateX('+dx+'px) rotate('+dx/35+'deg)'
 $('gesture').textContent=Math.abs(dx)>55?(dx>0?'KEEP':'PASS'):''
}
pad.onpointerup=e=>{if(pointer===null||!e.isPrimary)return;const d=e.clientX-pointer;pointer=null;displayCard();if(Math.abs(d)>55)vote(Math.sign(d))}
pad.onpointercancel=()=>{pointer=null;displayCard()}
$('buildCommand').onclick=()=>{
 const ps=$('shellType').selectedIndex===1
 const data=['trainPy','trainRoot','trainCode','trainModel'].map(k=>val(k).trim())
 $('gpuCommands').hidden=true
 if(data.some(v=>!v||/[\r\n]/.test(v))||!data[3].toLowerCase().endsWith('.safetensors')){$('guideMessage').textContent='Complete all paths, including a .safetensors file.';return}
 const q=v=>"'"+v.replaceAll("'",ps?"''":"'\\''")+"'"
 const [python,root,code,model]=data
 const cmd=(ps?'& ':'')+q(python)+' '+q(root+(ps?'\\':'/')+'train_project.py')+' --sd-scripts '+q(code)+' --checkpoint '+q(model)+(data[4]?' --comfy-root '+q(data[4]):'')
 $('dryCommand').value=cmd;$('goCommand').value=cmd+' --start';$('gpuCommands').hidden=false;$('guideMessage').textContent='Commands ready. Review the paths on the GPU machine.'
}
$('gpuGuide').oninput=()=>{$('gpuCommands').hidden=true}
