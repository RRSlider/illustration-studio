let taskBusy=false,queueHold=false,previousTasks=null,renderState={}
$('tasksClose').onclick=()=>$('tasks').close()
$('resourcesLink').addEventListener('click',()=>$('tasks').close())
$('tasksOpen').onclick=()=>{$('tasks').showModal();showTasks()}
$('tasksPriority').onchange=()=>showTasks({priority:val('tasksPriority')})
$('tasksHold').onclick=()=>showTasks({suspended:!queueHold})
async function showTasks(options={}){
 if(taskBusy)return
 taskBusy=true;$('tasksHold').disabled=$('tasksPriority').disabled=true
 try{
  const d=await api('taskState',options),i=d.info
  if(!i)return
  queueHold=d.suspended;$('tasksHold').textContent=queueHold?'Resume queues':'Pause queues'
  $('tasksPriority').value=d.priority
  $('resources').textContent=[d.cpu==null?'CPU sampling…':'CPU '+d.cpu+'%',i.free==null?'':i.free+' / '+i.total+' MiB RAM free',i.hot?i.hot+' °C':'',i.device,i.gpuFree!=null?i.gpuFree+' MiB VRAM free':''].filter(Boolean).join(' · ')
  $('tasksNote').textContent=d.wait||'Resources available'
  const host=$('taskRows');host.replaceChildren()
  const add=(name,text,action,fn)=>panelCard('taskRows',name,text,action,()=>{$('tasks').close();fn()})
  const btn=(card,name,fn)=>{const b=document.createElement('button');b.textContent=name;b.onclick=async()=>{try{await fn();await showTasks()}catch(e){$('tasksNote').textContent=e.message}};card.append(b)}
  if(visualBusy)add('Visual profile',$('visualMessage').textContent,'Open',()=>openSection('visualStudy'))
  if(active){
   const progress=/^(\d+) \/ (\d+)/.exec(renderState.msg||'')
   const eta=progress&&session.at(-1)?.seconds?' · About '+Math.ceil((+progress[2]-progress[1]+1)*session.at(-1).seconds/60)+' min at last render speed':''
   const card=add('Render queue',$('status').textContent+eta,'Open',()=>switchWorkspace('generate'))
   if(!renderState.stop){
    btn(card,renderState.paused?'Resume':'Pause',async()=>{await api('pause');await poll()})
    btn(card,'Stop after image',async()=>{await api('stop');await poll()})
   }
  }
  const q=d.batch.queue
  if(q&&!q.finished){
   const card=add('Learning · '+q.mode,(d.batch.message||'Waiting')+' · '+q.checked+' analyzed · source '+(q.index+1)+' of '+q.sources.length+(q.artistProject&&q.artistProject!==workspaceID?' · Another project':''),'Manage',()=>openSection('batchPanel'))
   if(d.batch.active)btn(card,'Pause',()=>batchAction('batchPause'))
   else if(!q.sources.some(x=>x.site==='r34'))btn(card,'Resume',()=>batchAction('batchResume'))
  }
  if(d.labels?.running||d.labels?.paused){
   const card=add('Saved gallery labels',labelProgress(d.labels),'Manage',openMatches)
   btn(card,d.labels.paused?'Resume':'Pause',()=>labelCommand(d.labels.paused?'resume':'pause'))
  }
  for(const j of d.pages.filter(j=>j.state!=='complete')){
   const card=add('Gallery #'+j.gid,j.state+' · '+j.done+' / '+(j.total||'?')+' '+(j.detail||''),'Manage',openMatches)
   btn(card,j.state==='queued'?'Pause':'Resume',()=>api('pageJob',{gid:j.gid,command:j.state==='queued'?'paused':'queued'}))
  }
  for(const [running,title,status,target] of [[scanning,'Image analysis','scanMsg','analyzer'],[sourceBusy,'Gallery import','sourceMsg','sources'],[healthBusy,'Dataset check','healthMessage','datasetHealth'],[importing,'Import','refcount','refPane'],[indexBusy,'Indexing','indexInfo','libraryTools']]){
   if(running)add(title,$(status).textContent,'Open',()=>openSection(target))
  }
  if(!host.childElementCount)host.textContent='No pending work.'
 }catch(e){$('tasksNote').textContent=e.message}
 finally{taskBusy=false;$('tasksHold').disabled=$('tasksPriority').disabled=false}
}
async function poll(){
 if(polling)return;polling=true
 try{
  let s=await api('state',{after:session.length,last:session.at(-1)?.id})
  if(!Array.isArray(s?.items)||typeof s.busy!=='boolean')throw Error('Invalid render status')
  renderState=s
  $('tasksOpen').textContent=s.suspended?'Queues paused':'Tasks'+(active||batchWorking||pageWorking||scanning?' •':'')
  if($('tasks').open&&!$('taskRows').contains(document.activeElement))showTasks()
  if(active&&!s.busy&&$('notify').checked&&window.Notification?.permission==='granted')try{new Notification('Illustration Studio',{body:'Batch ended. Review the gallery.'})}catch{}
  if(active&&!s.busy)api('performance').then(r=>showPerformance(r)).catch(()=>{})
  active=s.busy;session=s.after===session.length?session.concat(s.items):s.items
  $('status').textContent=(s.stop?'Stopping · ':s.paused?'Paused after current · ':'')+s.msg+' · '+session.length+' saved'
  if(active&&s.job)$('status').textContent+=' · Rendering in progress. The gallery updates after each image.'
  if(s.optimization){
   const o=s.optimization,secs=Math.max(0,Math.floor(Date.now()/1000-o.start))
   $('status').textContent=(s.stop?'Stopping · ':s.paused?'Pausing · ':'')+'Batch '+o.batch+' of '+o.limit+' · Image '+o.position+'/4 · '+Math.floor(secs/60)+'m '+secs%60+'s · Cutoff '+new Date(o.deadline*1000).toLocaleTimeString()
  }
  if(s.waiting)$('status').textContent+=' · Waiting · '+s.waiting
  if(desktopProjects&&!active&&recoveryID!==workspaceID)checkRecovery().catch(e=>note(e.message))
  $('pause').hidden=$('stop').hidden=!active;$('pause').disabled=!active||s.stop;$('stop').disabled=!active||s.stop;$('pause').textContent=s.paused?'Resume':'Pause'
  update()
  let changed=false
  for(let item of s.items){
   if((desktopProjects&&item.project!==workspaceID)||results.has(item.id))continue
   let url=item.id+'.png'
   try{let im=await getImage(url);item.f={0:features(im)}}catch{item.f={}}
   results.set(item.id,{...item,url,boxes:{}});mgArrival(results.get(item.id));$('result').add(new Option(item.settings.label+' · '+item.file,item.id));changed=true
  }
  if(changed){gallery();draw();if(currentSpace==='review')reviewResults()}
  if($('overview').open&&!$('overview').contains(document.activeElement)&&!window.getSelection()?.toString())dashboard()
  qTick(s).catch(e=>qProgress(e.message))
  if($('lab').open&&!$('cards').open&&!checking&&(opt.running||s.busy||changed))syncOpt().catch(e=>$('labMessage').textContent=e.message)
 }catch(e){$('status').textContent='Disconnected · Check Studio terminal';$('run').disabled=true}
 finally{polling=false}
}
