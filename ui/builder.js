const modules=[
 ['identity','Identity and appearance',''],
 ['eyes','Face and eyes',''],
 ['outfit','Clothing','blue coat | white shirt | green sweater'],
 ['expression','Expression','smile | surprised | thoughtful'],
 ['background','Background','garden | cafe | seaside'],
 ['framing','Framing','portrait | upper_body | full_body'],
 ['lighting','Lighting','sunlight | moonlight | window_light'],
 ['style','Rendering style','']
]
function classifyPart(t){
 const k=canon(t)
 if(/smil|mouth|wink|frown|laugh|expression|surprised|crying|blush|grin|pout/.test(k))return 'expression'
 if(/hair|bangs|braid|ponytail/.test(k))return 'identity'
 if(groupTag(k)==='Face & eyes'||/face|freckles/.test(k))return 'eyes'
 if(/shirt|jacket|coat|skirt|dress|jeans|shoes|boots|sweater|pants|sleeve|hat$|uniform|scarf|outfit|hoodie/.test(k))return 'outfit'
 if(groupTag(k)==='Setting'||/garden|cafe|station|library|park$|forest/.test(k))return 'background'
 if(groupTag(k)==='Lighting & effects')return 'lighting'
 if(/^(portrait|upper_body|full_body|wide_shot|close-up|from_)/.test(k))return 'framing'
 return 'identity'
}
function moduleState(){
 return Object.fromEntries(modules.map(([k])=>[k,{mode:val('policy_'+k),text:val('part_'+k),choices:val('pool_'+k)}]))
}
function updatePart(k){
 const m=val('policy_'+k)
 $('part_'+k).readOnly=m!=='Edit'
 $('part_'+k).hidden=m==='Vary';$('pool_'+k).hidden=m!=='Vary'
}
function restoreParts(data){
 for(const [k] of modules){
  if(!data?.[k])continue
  $('policy_'+k).value=data[k].mode;$('part_'+k).value=data[k].text;$('pool_'+k).value=data[k].choices;updatePart(k)
 }
}
for(const [k,title,pool] of modules){
 const row=document.createElement('div');row.className='partRow'
 const label=document.createElement('label'),select=document.createElement('select')
 select.id='policy_'+k;label.textContent=title;label.append(select)
 for(const m of ['Edit','Lock','Vary'])select.add(new Option(m,m))
 select.onchange=()=>updatePart(k)
 row.append(label)
 for(const [key,description] of [['part_',' text'],['pool_',' choices separated by |']]){
  const field=document.createElement('textarea');field.rows=2;field.id=key+k;field.setAttribute('aria-label',title+description)
  if(key==='pool_'){field.value=pool;field.placeholder='First option | Second option'}
  row.append(field)
 }
 $('partRows').append(row);updatePart(k)
}
function loadParts(source){
 const groups=Object.fromEntries(modules.map(([k])=>[k,[]]))
 for(const t of source.scene.split(',').map(t=>t.trim()).filter(Boolean))groups[classifyPart(t)].push(t)
 for(const k of ['framing','lighting','style'])if(source[k])groups[k].push(source[k])
 for(const [k] of modules)if(val('policy_'+k)==='Edit')$('part_'+k).value=groups[k].join(', ')
 previewParts()
}
function resolvedParts(i){
 const p={},seed=num('partSeed')>>>0
 for(const [k] of modules){
  p[k]=val('part_'+k).trim()
  if(val('policy_'+k)!=='Vary')continue
  const choices=val('pool_'+k).split('|').map(x=>x.trim()).filter(Boolean)
  if(!choices.length)throw Error('Add options for '+k+' or switch to Edit.')
  let state=seed
  for(const ch of k)state=Math.imul(state^ch.charCodeAt(0),16777619)>>>0
  const cycle=Math.floor(i/choices.length)
  state^=cycle
  for(let j=choices.length-1;j>0;j--){
   state=(Math.imul(state,1664525)+1013904223)>>>0
   const n=Math.floor(state/4294967296*(j+1));[choices[j],choices[n]]=[choices[n],choices[j]]
  }
  p[k]=choices[i%choices.length]
 }
 return {scene:[p.identity,p.eyes,p.outfit,p.expression,p.background].filter(Boolean).join(', '),framing:p.framing,lighting:p.lighting,style:p.style}
}
function modulePlans(){
 const p=base(),count=num('partCount')
 if(!Number.isInteger(count)||count<1||count>16||!$('partSeed').checkValidity()||!val('partSeed'))throw Error('Check the variation seed and count.')
 const used=new Set(),rows=[]
 for(let i=0;i<count;i++){
  const parts=resolvedParts(i),text=Object.values(parts).filter(Boolean).join(', ')
  if(!text)throw Error('Add a subject or other prompt text.')
  const positive=artistPrompt(withTriggers(p,text),p.negative,parts.lighting||'')
  if(!used.has(positive))rows.push({...p,positive,label:'Variation '+(i+1)})
  used.add(positive)
 }
 return rows
}
function previewParts(){
 try{
  const rows=modulePlans()
  $('partPreview').textContent=rows.map((p,i)=>(i+1)+'. '+p.positive).join('\n')
  $('partMessage').textContent=rows.length+' distinct prompts · fixed image seed '+rows[0].seed
 }catch(e){$('partPreview').textContent='';$('partMessage').textContent=e.message}
}
$('openParts').onclick=()=>{
 if(!modules.some(([k])=>val('part_'+k)))loadParts(snapshot())
 previewParts();$('parts').showModal()
}
$('parts').oninput=previewParts
$('editorParts').onclick=()=>loadParts(snapshot())
$('imageParts').onclick=()=>{
 if($('saveTags').disabled){$('partMessage').textContent='Analyze a reference in Image tagger first.';return}
 loadParts(imagePrompts().text)
}
$('applyParts').onclick=()=>{
 try{modulePlans();apply({...resolvedParts(0),frame:'Custom',light:'Custom',mode:'Single image'});$('parts').close()}
 catch(e){$('partMessage').textContent=e.message}
}
$('runParts').onclick=()=>{
 try{
  if(!online||active)throw Error('Connect ComfyUI and wait for the current job to finish.')
  checkMix(base())
  const rows=modulePlans()
  if(rows.some(r=>r.positive.length>8000))throw Error('Shorten the prompt to 8,000 characters.')
  pendingPlans=rows
  $('details').textContent=rows[0].model+' · '+mixLabel(rows[0])+' · seed '+rows[0].seed
  $('queue').replaceChildren(...rows.map(r=>{const li=document.createElement('li');li.textContent=r.positive;return li}))
  $('prompt').textContent=rows[0].positive
  $('confirm').textContent='Start '+rows.length+' image(s)'
  $('parts').close();$('review').showModal()
 }catch(e){$('partMessage').textContent=e.message}
}
$('closeParts').onclick=()=>$('parts').close()

function assignment(r){
 const roles=[styleItems.get(r)?.role,characterItems.get(r)?.role]
 return {train:roles.includes('train'),test:roles.includes('holdout')}
}
function datasetReport(rows){
 const issues=[],summary=[],assigned=rows.filter(r=>assignment(r).train||assignment(r).test)
 const issue=(text,...items)=>issues.push({text,items})
 for(const [title,map] of [['Style',styleItems],['Character',characterItems]]){
  const train=rows.filter(r=>map.get(r)?.role==='train'),test=rows.filter(r=>map.get(r)?.role==='holdout')
  if(!train.length&&!test.length){summary.push(title+' · no assignments');continue}
  const tags=new Map(),ids=new Map(),expressions=new Set(),angles=new Set()
  let faces=0,eyes=0,scanned=0
  for(const r of train){
   const cap=map.get(r).caption||''
   if(!cap.trim())issue(title+' · missing training caption',r)
   if(r.boxes?.[1]||r.detected?.faceBox)faces++
   if(r.boxes?.[2]||r.detected?.boxes?.length)eyes++
   if(scans.get(r)?.full)scanned++
   if(r.identity)ids.set(r.identity,(ids.get(r.identity)||0)+1)
   const visual=Object.entries(scans.get(r)?.full||{}).filter(([,v])=>v>=num('cut')/100).map(([t])=>t)
   const labels=new Set([...cap.split(',').map(canon),...visual].filter(Boolean))
   for(const t of labels){
    tags.set(t,(tags.get(t)||0)+1)
    if(classifyPart(t)==='expression')expressions.add(t)
    if(/^(from_|profile|looking_back|head_tilt|facing_viewer|dutch_angle|three_quarter)/.test(t))angles.add(t)
   }
  }
  summary.push(title+' · '+train.length+' training, '+test.length+' held out, '+scanned+' tagged, '+faces+' face crops, '+eyes+' eye crops')
  if(!train.length){issue(title+' · no training examples');continue}
  if(!test.length)issue(title+' · reserve unseen examples for evaluation')
  if(!faces||!eyes)issue(title+' · face or eye coverage is unmeasured. Run detection or mark regions manually.')
  if(expressions.size<2||angles.size<2)issue(title+' · limited expression or angle evidence ('+expressions.size+' expression tags, '+angles.size+' angle tags). Review before adding more images.')
  if(title==='Character'&&ids.size>1)issue('Character · multiple confirmed identities. Check the assignments.',...train.filter(r=>r.identity).slice(0,5))
  if(title==='Style'&&train.length>=3&&Math.max(0,...ids.values())>=train.length*.8)issue('Style · one confirmed identity appears in at least 80% of training images.')
  const top=[...tags].sort((a,b)=>b[1]-a[1])
  const dominant=top.filter(([t,n])=>n>=.8*train.length&&['outfit','background'].includes(classifyPart(t)))
  if(train.length>=3&&dominant.length)issue(title+' · recurring clothing or setting in at least 80% of samples · '+dominant.slice(0,5).map(([t])=>t).join(', '))
  if(top.length)summary.push(title+' frequent tags · '+top.slice(0,8).map(([t,n])=>t+' × '+n).join(', '))
 }
 const both=rows.filter(r=>styleItems.get(r)?.role==='train'&&characterItems.get(r)?.role==='train')
 if(both.length)issue(both.length+' images train both targets. Check whether style and identity are sufficiently varied.',...both.slice(0,4))
 for(const r of assigned)if(assignment(r).train&&assignment(r).test)issue('Holdout used for training in the other target',r)
 const unknown=assigned.filter(r=>!r.fingerprint)
 if(unknown.length)issue(unknown.length+' files lack fingerprints. Similarity checks are incomplete.')
 let matches=0
 for(const [a,b,reason] of pairsFor(assigned)){
  const choice=decision(a,b)
  if(reason!=='Identical file'&&choice==='Unrelated')continue
  const leak=(assignment(a).train&&assignment(b).test)||(assignment(b).train&&assignment(a).test)
  issue((leak?'Possible holdout overlap':'Review pair')+' · '+(reason==='Identical file'?reason:choice||reason),a,b)
  if(++matches>=100){issue('Showing the first 100 matching pairs. Resolve these and run again.');break}
 }
 return {summary,issues}
}
function displayHealth(){
 const {summary,issues}=datasetReport(refs)
 const box=$('reportHealth');box.replaceChildren()
 for(const line of summary){
  const p=document.createElement('p');p.textContent=line;box.append(p)
 }
 for(const {text,items} of issues){
  const p=document.createElement('p');p.textContent=text+' '
  for(const r of items){
   const b=document.createElement('button');b.textContent='#'+(refs.indexOf(r)+1);b.title=r.name
   b.onclick=()=>{if(!refs.includes(r))return;$('reference').selectedIndex=refs.indexOf(r);draw();$('refPane').open=true;$('pickVisual').scrollIntoView({block:'center'})}
   p.append(b)
  }
  box.append(p)
 }
 $('healthMessage').textContent=issues.length+' review notes · rerun after edits'
}
let healthStop=false,healthBusy=false
$('stopHealth').onclick=()=>{healthStop=true;duplicateStop=true}
$('checkHealth').onclick=async()=>{
 if(healthBusy)return
 healthBusy=true;healthStop=false;$('stopHealth').hidden=false
 try{
  const rows=refs.filter(r=>r.file&&(assignment(r).train||assignment(r).test))
  if(!rows.length)throw Error('Assign training or holdout images first.')
  await indexReferences(rows,'healthMessage')
  if(!healthStop&&$('healthFaces').checked){
   for(const [i,r] of rows.entries()){
    if(healthStop)break
    $('healthMessage').textContent='Detecting regions · '+(i+1)+' / '+rows.length
    if(!r.detected)await autoRegions(r)
   }
  }
  displayHealth()
  if(healthStop)$('healthMessage').textContent='Stopped · partial report'
 }catch(e){displayHealth();$('healthMessage').textContent='Partial report · '+e.message}
 finally{healthBusy=false;$('stopHealth').hidden=true}
}

async function withImage(r,fn){
 const url=r.url||URL.createObjectURL(r.file)
 try{return await fn(await getImage(url))}
 finally{if(!r.url)URL.revokeObjectURL(url)}
}
async function autoRegions(r){
 if(r.detected)return r.detected
 return withImage(r,async im=>{
  const c=document.createElement('canvas'),k=Math.min(1,768/Math.max(im.width,im.height))
  c.width=Math.max(1,im.width*k);c.height=Math.max(1,im.height*k)
  c.getContext('2d').drawImage(im,0,0,c.width,c.height)
  r.detected=await api('optMeasure',{image:c.toDataURL('image/jpeg',.88).split(',')[1]})
  return r.detected
 })
}
function regionBoxes(r,mode){
 if(mode==='frame')return [[0,0,1,1]]
 const manual=r.boxes?.[mode==='face'?1:2]
 if(manual)return [manual]
 const found=r.detected
 if(!found)return []
 const boxes=mode==='face'?(found.faceBox?[found.faceBox]:[]):found.boxes||[]
 return boxes.map(([x,y,right,bottom])=>[x,y,right-x,bottom-y])
}
function scoreRegions(r,mode){
 if(mode==='frame')return r.f?.[0]||r.detected?.frame
 const manual=r.f?.[mode==='face'?1:2]
 if(manual)return manual
 if(mode==='face')return r.detected?.face
 const eyes=r.detected?.eyes
 if(eyes?.length)return eyes[0].map((_,i)=>eyes.reduce((n,e)=>n+e[i],0)/eyes.length)
}
function difference(a,b,mode){
 const x=scoreRegions(a,mode),y=scoreRegions(b,mode)
 if(!x?.length||x.length!==y?.length)return 'No paired measurements'
 return [[0,'Contrast'],[1,'Color'],[3,'Edges'],[5,'Highlights']].map(([i,label])=>label+' '+((y[i]-x[i])*100).toFixed(1)).join(' · ')
}
let comparisonVersion=0,compareBusy=false
function chosenComparison(){
 return [...$('compareList').querySelectorAll('input:checked')].map(e=>results.get(e.value)).filter(Boolean).reverse()
}
function activeTarget(){return refs[Number(val('compareRef'))]}
function compareColumn(r,ref,isRef,mode){
 const col=document.createElement('article'),title=document.createElement('strong'),caption=document.createElement('small')
 title.textContent=isRef?'Reference':r.settings.label+(r.settings.seed!=null?' · '+r.settings.seed:'')
 caption.textContent=isRef?r.name:r.file
 col.append(title,caption)
 const canvases=[],boxes=regionBoxes(r,mode)
 for(const box of boxes){
  const c=document.createElement('canvas');c.width=520;c.height=mode==='eyes'?300:540
  c.setAttribute('aria-label',title.textContent+' '+mode)
  col.append(c);canvases.push([c,box])
 }
 const summary=document.createElement('small')
 summary.textContent=!boxes.length?'No crop · detect or draw one in References':mode==='frame'?'Full image':r.boxes?.[mode==='face'?1:2]?'Manual region':mode==='eyes'?boxes.length+' detected eyes':'Largest detected face'
 col.append(summary)
 if(!isRef){
  if(ref){
   const delta=document.createElement('small')
   delta.textContent=difference(ref,r,mode);col.append(delta)
  }
  const key=ref?(ref.libraryId??=newKey()):'standalone'
  for(const label of ['Identity','Style','Expression']){
   const l=document.createElement('label'),s=document.createElement('select')
   l.textContent=label;s.setAttribute('aria-label',label+' for '+r.file)
   s.add(new Option('Unrated',''))
   for(let i=1;i<=5;i++)s.add(new Option(String(i),String(i)))
   s.value=r.reviewScores?.[key]?.[label]||''
   s.onchange=()=>{const scores=r.reviewScores??={};(scores[key]??={})[label]=s.value}
   l.append(s);col.append(l)
  }
 }
 $('compareGrid').append(col)
 return async()=>{
  if(!canvases.length)return
  try{
   await withImage(r,im=>{
    for(const [c,[x,y,w,h]] of canvases){
     const k=Math.min(c.width/(w*im.width),c.height/(h*im.height))*num('compareZoom')/100
     const W=w*im.width*k,H=h*im.height*k
     c.getContext('2d').drawImage(im,x*im.width,y*im.height,w*im.width,h*im.height,(c.width-W)/2,(c.height-H)/2,W,H)
    }
   })
  }catch{summary.textContent='Image unavailable'}
 }
}
async function drawComparison(){
 const version=++comparisonVersion,ref=activeTarget(),mode=val('compareMode'),rows=chosenComparison()
 $('compareGrid').replaceChildren()
 $('compareZoomValue').textContent=val('compareZoom')+'%'
 const jobs=[]
 if(ref)jobs.push(compareColumn(ref,ref,true,mode))
 for(const r of rows)jobs.push(compareColumn(r,ref,false,mode))
 $('compareGrid').style.gridTemplateColumns='repeat('+Math.max(1,jobs.length)+',minmax(190px,1fr))'
 for(const job of jobs){if(version!==comparisonVersion)return;await job()}
}
function selectComparison(){
 const list=$('compareList'),seed=val('compareSeed');list.replaceChildren()
 let n=0
 for(const r of [...results.values()].reverse()){
  if(seed!=='all'&&String(r.settings.seed??'imports')!==seed)continue
  const label=document.createElement('label'),b=document.createElement('input')
  b.type='checkbox';b.value=r.id;b.checked=n++<4
  b.onchange=()=>{
   if(chosenComparison().length>4){b.checked=false;$('compareInfo').textContent='Uncheck another result first.';return}
   drawComparison()
  }
  label.append(b,' '+r.settings.label+' · '+r.file);list.append(label)
 }
 $('compareInfo').textContent=n?'Showing up to four results. Change the selection below.':'Generate or import results first.'
 drawComparison()
}
$('openCompare').onclick=()=>{
 const el=$('compareRef');el.replaceChildren(new Option('No reference','-1'))
 refs.forEach((r,i)=>{if(r.file)el.add(new Option((i+1)+' · '+r.name,String(i)))})
 if(selectedRef()?.file)el.value=String(refs.indexOf(selectedRef()))
 const seeds=new Set([...results.values()].reverse().map(r=>String(r.settings.seed??'imports')))
 $('compareSeed').replaceChildren(new Option('All results','all'),...Array.from(seeds,k=>new Option(k==='imports'?'Imported images':'Seed '+k,k)))
 $('compareView').showModal();selectComparison()
}
$('compareSeed').onchange=selectComparison
for(const k of ['compareRef','compareMode','compareZoom'])$(k).onchange=drawComparison
$('detectComparison').onclick=async()=>{
 if(compareBusy)return
 compareBusy=true;$('detectComparison').disabled=true
 const rows=[activeTarget(),...chosenComparison()].filter(Boolean)
 try{
  for(const [i,r] of rows.entries()){
   if(!$('compareView').open)break
   $('compareInfo').textContent='Detecting regions · '+(i+1)+' / '+rows.length
   await autoRegions(r)
  }
  $('compareInfo').textContent='Manual boxes take priority. Missing crops can be drawn in References.'
  if(val('compareMode')==='frame')$('compareMode').value='face'
 }catch(e){$('compareInfo').textContent=e.message}
 finally{compareBusy=false;$('detectComparison').disabled=false;if($('compareView').open)drawComparison()}
}
$('closeCompare').onclick=()=>$('compareView').close()
$('compareView').onclose=()=>{comparisonVersion++;$('compareGrid').replaceChildren()}
$('exportRatings').onclick=()=>{
 const rows=[]
 for(const r of results.values())for(const [id,scores] of Object.entries(r.reviewScores||{})){
  rows.push({reference:refs.find(q=>q.libraryId===id)?.name||id,file:r.file,seed:r.settings.seed,label:r.settings.label,scores})
 }
 save('visual-reviews.json',{reviews:rows})
}
