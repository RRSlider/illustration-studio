// A matched experiment uses the normal render queue and the project's holdouts.
let qualityStudy=null,qualityBusy=false
const qMean=a=>a.reduce((s,v)=>s+v,0)/a.length
const qRound=v=>Math.round(v*10)/10
const qOriginals=(role,target=trainingTarget)=>refs.filter(r=>r.file&&(target==='style'?styleItems:characterItems).get(r)?.role===role)
function qPrompt(){
 return ['scene','framing','lighting','style'].map(k=>val(k).trim().replace(/,+$/,'')).filter(Boolean).join(', ')
}
function qFiles(){
 const host=$('qualityFiles'),checked=new Set([...host.querySelectorAll('input:checked')].map(e=>e.value))
 host.replaceChildren()
 const files=[...$('lora').options].map(o=>o.value).filter(Boolean).sort((a,b)=>a.localeCompare(b,undefined,{numeric:true}))
 if(!files.length)host.textContent='No LoRAs found. Refresh after copying files or compare existing samples.'
 for(const name of files){
  const l=document.createElement('label'),b=document.createElement('input')
  b.type='checkbox';b.value=name;b.checked=checked.has(name)
  l.append(b,' '+name);host.append(l)
 }
}
function qGroup(){
 const row=document.createElement('div'),name=document.createElement('input'),pick=document.createElement('input'),remove=document.createElement('button'),list=document.createElement('small')
 name.placeholder='Checkpoint name or step';name.setAttribute('aria-label','Checkpoint name');name.maxLength=160
 pick.type='file';pick.multiple=true;pick.accept='image/jpeg,image/png,image/webp';pick.setAttribute('aria-label','Matched sample files')
 remove.textContent='Remove';remove.onclick=()=>{row.remove();qPreview()}
 row.className='row';row.append(name,pick,remove,list);$('qualityGroups').append(row)
 pick.onchange=()=>{list.textContent=qSorted(pick.files).map(f=>f.name).join(' · ');qPreview()}
}
const qSorted=files=>[...files].sort((a,b)=>a.name.localeCompare(b.name,undefined,{numeric:true}))
function qDesign(){
 const weights=['qualityEyes','qualityFace','qualityFrame'].map(num)
 if(!weights.some(Boolean)||weights.some(x=>!Number.isFinite(x)||x<0||x>100))throw Error('Use weights from 0 to 100 and at least one positive weight.')
 const key=newKey(),target=trainingTarget
 if(val('qualityMethod')==='import'){
  const groups=[...$('qualityGroups').children].map(r=>({name:r.children[0].value.trim(),files:qSorted(r.children[1].files)}))
  if(groups.length<2||groups.some(g=>!g.name)||new Set(groups.map(g=>g.name.toLowerCase())).size!==groups.length)throw Error('Name at least two different checkpoints.')
  const n=groups[0].files.length
  if(!n||groups.some(g=>g.files.length!==n))throw Error('Choose the same number of images for every checkpoint.')
  return {target,key,weights,groups,n,names:groups.map(g=>g.name),source:'import'}
 }
 const names=[...$('qualityFiles').querySelectorAll('input:checked')].map(e=>e.value)
 if(!names.length||names.length<2&&!$('qualityBase').checked)throw Error('Select two LoRAs, or one LoRA and the base model.')
 if($('qualityBase').checked)names.unshift('')
 const prompts=[...new Set((val('qualityPrompts').trim()||qPrompt()).split('\n').map(s=>s.trim()).filter(Boolean))]
 const seeds=num('qualitySeeds'),style=target==='style',basePlan=base()
 if(!prompts.length)throw Error('Enter a test prompt.')
 if(!Number.isInteger(seeds)||seeds<1||seeds>8)throw Error('Choose 1–8 seeds per prompt.')
 if(names.length*seeds*prompts.length>16)throw Error('This needs '+names.length*seeds*prompts.length+' images. Reduce checkpoints, prompts or seeds to fit 16.')
 const trigger=val('qualityTrigger').trim()||val('trigger').trim()||(style?basePlan.styleTrigger:basePlan.characterTrigger)
 if(!(style?basePlan.strength||basePlan.clip:basePlan.characterStrength||basePlan.characterClip))throw Error('Increase the selected LoRA strength in the mixer.')
 const plans=[]
 const seedStart=basePlan.seed
 if(!Number.isSafeInteger(seedStart+seeds-1))throw Error('Choose a lower starting seed.')
 for(const [pi,text] of prompts.entries()){
  const positive=withTriggers({lora:true,styleTrigger:trigger},text)
  for(let i=0;i<seeds;i++)for(const [candidate,name] of names.entries()){
   const test=pi*seeds+i,seed=seedStart+i
   plans.push({...basePlan,positive,seed,lora:style?name:'',characterLora:style?'':name,
    styleTrigger:style?trigger:'',characterTrigger:style?'':trigger,
    qualityKey:key,candidate,test,label:'Lab · '+(name||'Base')+' · P'+(pi+1)+' · '+seed})
  }
 }
 return {target,key,weights,n:prompts.length*seeds,names,plans,prompts,seeds,trigger,source:'render'}
}
function qPreview(){
 $('qualitySet').textContent=(trainingTarget==='style'?'Art style':'Character')+' · '+qOriginals('holdout').length+' held out · '+qOriginals('train').length+' training'
 const render=val('qualityMethod')==='render'
 $('qualityRender').hidden=!render;$('qualityImport').hidden=render
 $('qualityStart').textContent=render?'Review and render':'Compare samples'
 try{
  const d=qDesign()
  $('qualityPlan').textContent=d.names.length+' candidates × '+d.n+' samples = '+d.names.length*d.n+' images'+(render?' · '+d.plans[0].model+' · '+d.plans[0].width+'×'+d.plans[0].height+' · trigger '+(d.trigger||'none')+performanceEstimate(d.plans):'')
 }catch(e){$('qualityPlan').textContent=e.message}
}
function qPrint(im){
 const c=document.createElement('canvas');c.width=9;c.height=8
 const ctx=c.getContext('2d');ctx.fillStyle='white';ctx.fillRect(0,0,9,8);ctx.drawImage(im,0,0,9,8)
 const px=ctx.getImageData(0,0,9,8).data,y=i=>(px[i*4]*3+px[i*4+1]*6+px[i*4+2])/10
 let bits='',grey=''
 for(let j=0;j<72;j++)if(j%9!==8){bits+=y(j)>y(j+1)?'1':'0';grey+=Math.round(y(j)/17).toString(16)}
 return {bits,grey}
}
async function qMeasure(r,weights,styleFeatures=false){
 return withImage(r,async im=>{
  const c=document.createElement('canvas'),k=Math.min(1,1280/Math.max(im.naturalWidth,im.naturalHeight))
  c.width=Math.max(1,Math.round(im.naturalWidth*k));c.height=Math.max(1,Math.round(im.naturalHeight*k))
  c.getContext('2d').drawImage(im,0,0,c.width,c.height)
  let image=c.toDataURL('image/jpeg',.92).split(',')[1]
  if(image.length>970000)image=c.toDataURL('image/jpeg',.72).split(',')[1]
  const measured=await api('optMeasure',{image,quality:true,styleFeatures,hair:r.boxes?.[3],manual:{face:r.boxes?.[1],eyes:r.boxes?.[2]}})
  const {quality,styleFeatures:visual,...regions}=measured
  r.detected=regions
  return {...quality,styleFeatures:visual,print:qPrint(im)}
 })
}
function qProfile(rows){
 const profiles={}
 for(const k of ['eyes','face','frame']){
  const values=rows.flatMap(r=>r[k])
  if(!values.length)continue
  profiles[k]=values[0].map((_,i)=>{
   const col=values.map(v=>v[i]).filter(Number.isFinite),center=median(col)
   if(!col.length)return null
   return [center,(i===11?.22:i>=28?.035:i>=12?.085:i>=8?.07:.035)+median(col.map(v=>Math.abs(v-center)))]
  })
 }
 return profiles
}
function qRegion(profile,vectors){
 if(!profile||!vectors.length)return {value:0,line:0,color:0,detail:0,each:[]}
 const rows=vectors.map(v=>{
  const errors=profile.map((p,i)=>p&&Number.isFinite(v[i])?Math.abs(v[i]-p[0])/p[1]:null)
  const score=cols=>100/(1+qMean(cols.map(i=>errors[i])))
  const line=score([0,3,4,6]),color=score([1,2,8,9,10]),detail=score([5,7])
  const layout=score(errors.slice(12,28).map((_,i)=>12+i))
  const base=.28*line+.22*color+.2*detail+.2*layout+.1*score([11])
  const local=errors.slice(28).map((_,i)=>28+i).filter(i=>errors[i]!=null)
  return {value:local.length?.65*base+.35*score(local):base,line,color,detail}
 })
 const each=rows.map(r=>qRound(r.value)),combine=k=>qMean(rows.map(r=>r[k]))
 return {each,value:(combine('value')+Math.min(...each))/2,line:combine('line'),color:combine('color'),detail:combine('detail')}
}
function qScore(profile,sample,weights){
 const [eyes,face,frame]=['eyes','face','frame'].map(k=>qRegion(profile[k],sample[k]))
 const blend=k=>qRound((eyes[k]*weights[0]+face[k]*weights[1]+frame[k]*weights[2])/weights.reduce((a,b)=>a+b))
 return {points:blend('value'),eyes:qRound(eyes.value),face:qRound(face.value),frame:qRound(frame.value),
  eyeScores:eyes.each,line:blend('line'),color:blend('color'),detail:blend('detail'),
  visible:(!weights[0]||eyes.each.length>0)&&(!weights[1]||face.each.length>0)}
}
function qRank(study,samples){
 const ranks=study.names.map((name,candidate)=>{
  const rows=samples.filter(r=>r.candidate===candidate).sort((a,b)=>a.test-b.test)
  if(rows.length!==study.n||rows.some((r,i)=>i!==r.test))throw Error('Incomplete matched results. No winner selected.')
  const avg=k=>qRound(qMean(rows.map(r=>r[k])))
  const coverage=rows.filter(r=>r.visible).length,copies=rows.filter(r=>r.copy).length,repeats=rows.filter(r=>r.repeat).length
  const points=avg('points'),floor=Math.min(...rows.map(r=>r.points))
  return {name:name||'Base model',candidate,rows,coverage,copies,repeats,points,floor,eye:avg('eyes'),face:avg('face'),frame:avg('frame'),
   line:avg('line'),color:avg('color'),detail:avg('detail'),rank:qRound(.8*points+.2*floor),eligible:coverage>=Math.ceil(.75*rows.length)&&!copies&&repeats<rows.length/2}
 }).sort((a,b)=>Number(b.eligible)-Number(a.eligible)||b.rank-a.rank)
 const eligible=ranks.filter(r=>r.eligible)
 const leader=eligible[0],runner=eligible[1]
 let recommendation='No recommendation. Check missing regions, repeated layouts or possible copies, then rescore.',winner=null
 if(leader&&runner){
  const wins=leader.rows.filter((r,i)=>r.points>runner.rows[i].points).length
  if(leader.rank-runner.rank<1)recommendation='Too close to call. '+leader.name+' and '+runner.name+' are within one point. Try more seeds.'
  else{
   winner=leader.candidate
   const tentative=study.n<3||study.originals.length<3||wins<=study.n/2
   recommendation=(tentative?'Tentative pick · ':'Recommended · ')+leader.name+' · '+qRound(leader.rank-runner.rank)+' points ahead of '+runner.name+' · won '+wins+' of '+study.n+' paired samples.'
   if(!study.names[winner])recommendation+=' The tested LoRAs did not improve on the base model.'
   if(tentative)recommendation+=' Verify on more originals and prompts.'
  }
 }else if(leader)recommendation='Only '+leader.name+' passed the checks. Review the others before choosing.'
 return {ranks,winner,recommendation}
}
function qProgress(text,i=0,n=0){
 $('qualityStatus').textContent=text
 const el=$('qualityProgress');el.hidden=!n
 if(n){el.max=n;el.value=i}
}
function qControls(){
 const waiting=qualityStudy?.state==='rendering',busy=qualityBusy||waiting
 $('qualityStart').disabled=!!busy
 $('qualityStop').hidden=!busy
 $('qualityPause').hidden=!waiting||qualityBusy
 $('qualityRetry').hidden=!!busy||!qualityStudy
 $('qualitySave').hidden=!qualityStudy?.report
 $('qualityBadge').textContent=busy?'· Working':qualityStudy?.report?'· Report ready':''
}
let qCancel=false
function qGuard(){
 if(qCancel)throw Error('Comparison stopped. Saved images are still available.')
}
async function qPrepare(d){
 const train=qOriginals('train',d.target),hold=qOriginals('holdout',d.target)
 if(!hold.length)throw Error('Mark original artwork as Hold out for this training target first.')
 const fingerprints=[],accepted=[],skipped=[],measurements=[]
 for(const [i,r] of [...train,...hold].entries()){
  qGuard()
  qProgress('Checking originals · '+r.name,i,train.length+hold.length)
  const fp=await fingerprint(r)
  if(i<train.length){fingerprints.push({...fp,name:r.name,role:'training'});continue}
  const match=fingerprints.find(x=>similarPrint(x,fp))
  if(match){skipped.push(r.name+' resembles '+match.name);continue}
  const sample=await qMeasure(r,d.weights)
  if((d.weights[0]&&!sample.eyes.length)||(d.weights[1]&&!sample.face.length)){
   skipped.push(r.name+' · missing face or eyes');continue
  }
  fingerprints.push({...fp,name:r.name,role:'holdout'})
  accepted.push({name:r.name,hash:fp.hash,index:refs.indexOf(r)})
  measurements.push(sample)
 }
 if(!accepted.length)throw Error('No usable holdouts. '+skipped.slice(0,3).join(' · ')+'. Draw Face and Eyes boxes in References or add other originals.')
 d.originals=accepted;d.skipped=skipped;d.trainCount=train.length;d.fingerprints=fingerprints;d.profile=qProfile(measurements)
}
function qResults(d){
 return [...results.values()].filter(r=>r.settings?.qualityKey===d.key)
}
function qReview(d,row){
 const ref=d.originals.map(o=>refs.find(r=>r.fingerprint?.hash===o.hash)).find(Boolean)
 if(!results.has(row.id)){qProgress('This sample is no longer in Results.');return}
 if(!ref){qProgress('The original artwork is no longer in this project.');return}
 $('openCompare').click()
 $('compareRef').value=String(refs.indexOf(ref));$('compareMode').value='eyes'
 const ids=d.report.ranks.filter(r=>r.candidate!==row.candidate).map(r=>r.rows[row.test].id)
 const chosen=new Set([row.id,...ids.slice(0,3)])
 for(const b of $('compareList').querySelectorAll('input'))b.checked=chosen.has(b.value)
 $('compareInfo').textContent='Matched sample '+(row.test+1)+' · choose another original, region or checkpoint above.'
 drawComparison()
}
function qReport(d){
 const host=$('qualityOutput');host.replaceChildren()
 if(!d?.report)return
 const add=(to,tag,text)=>{const e=document.createElement(tag);e.textContent=text;to.append(e);return e}
 add(host,'h3',d.report.recommendation)
 const winner=d.report.ranks.find(r=>r.candidate===d.report.winner)
 if(winner){
  const next=d.report.ranks.find(r=>r.eligible&&r!==winner)
  const deltas=[['Eyes','eye'],['Face','face'],['Frame','frame']].map(([name,k])=>{
   const diff=qRound(winner[k]-next[k]);return name+' '+(diff>0?'+':'')+diff
  })
  add(host,'p','Compared with '+next.name+' · '+deltas.join(' · '))
 }
 add(host,'p',(d.target==='style'?'Style':'Character')+' · '+d.originals.length+' originals · '+d.trainCount+' training images checked · '+d.n+' samples each · eye / face / frame weights '+d.weights.join(' / '))
 if(!d.trainCount)add(host,'small','No training files supplied. Copy checks cover holdouts only.')
 if(d.skipped.length){
  const box=add(host,'details','');add(box,'summary','Excluded originals · '+d.skipped.length)
  for(const s of d.skipped)add(box,'p',s)
 }
 const wrap=add(host,'div','');wrap.style.overflowX='auto'
 const table=add(wrap,'table',''),head=add(table,'tr','')
 for(const title of ['Checkpoint','Rank score','Eyes','Face','Frame','Linework','Color','Detail','Usable'])add(head,'th',title)
 for(const a of d.report.ranks){
  const row=add(table,'tr','')
  for(const v of [a.name,a.rank,a.eye,a.face,a.frame,a.line,a.color,a.detail,a.coverage+'/'+d.n])add(row,'td',String(v))
  if(d.report.winner===a.candidate)row.style.fontWeight='bold'
 }
 add(host,'small','Rank score combines 80% average and 20% weakest sample. At least 75% must show the weighted regions. Possible copies are excluded, as are checkpoints where half or more of the samples repeat a previous layout.')
 const win=d.report.winner
 if(win!=null&&d.source==='render'&&d.names[win]){
  add(host,'button','Load pick in mixer').onclick=()=>{
   const style=d.target==='style',slot=style?'lora':'characterLora',p=d.plans.find(p=>p.candidate===win)
   if(![...$(slot).options].some(o=>o.value===d.names[win])){qProgress('Refresh installed LoRAs first.');return}
   apply({lora:style?d.names[win]:'',characterLora:style?'':d.names[win],...(style?{strength:p.strength,clip:p.clip,styleTrigger:d.trigger}:{characterStrength:p.characterStrength,characterClip:p.characterClip,characterTrigger:d.trigger})})
   openSection('mixer');qProgress('Loaded the tested LoRA alone. Undo settings restores your previous mix.')
  }
 }
 for(const a of d.report.ranks){
  const box=add(host,'details','')
  add(box,'summary',a.name+' · lowest '+a.floor+(a.copies?' · possible copy':'')+(a.repeats?' · '+a.repeats+' repeated layouts':'')+(a.coverage<d.n?' · missing regions':''))
  if(d.prompts?.length>1)for(const [i,p] of d.prompts.entries()){
   const points=a.rows.filter(r=>Math.floor(r.test/d.seeds)===i).map(r=>r.points)
   add(box,'p','Prompt '+(i+1)+' · '+qRound(qMean(points))+' points · '+p)
  }
  for(const r of a.rows){
   const line=add(box,'div','');line.className='row'
   add(line,'span','Sample '+(r.test+1)+(r.seed!=null?' · seed '+r.seed:'')+' · '+r.file+' · '+r.points+' points · face '+r.face+' · eyes '+(r.eyeScores.join(' / ')||'missing')+(r.copy?' · resembles '+r.copy:'')+(r.repeat?' · similar to another output':''))
   add(line,'button','Inspect eyes').onclick=()=>qReview(d,r)
  }
 }
}
function qSave(){if(desktopProjects&&typeof scheduleProject==='function')scheduleProject()}
async function qEvaluate(study,refresh=false){
 const d={...study},items=qResults(d)
 if(items.length!==d.names.length*d.n)throw Error('Incomplete batch · '+items.length+' of '+d.names.length*d.n+'. No recommendation. Check Generate for errors or recover unfinished jobs.')
 if(refresh){
  d.weights=['qualityEyes','qualityFace','qualityFrame'].map(num)
  if(!d.weights.some(Boolean)||d.weights.some(x=>!Number.isFinite(x)||x<0||x>100))throw Error('Check the region weights.')
  await qPrepare(d)
 }
 const samples=[],seen=[]
 for(const [i,r] of items.entries()){
  qGuard()
  qProgress('Measuring face and eyes · '+(i+1)+' / '+items.length,i,items.length)
  const sample=await qMeasure(r,d.weights),p=r.settings
  const copy=d.fingerprints.find(fp=>similarPrint(fp,sample.print))
  const repeat=seen.some(x=>x.candidate===p.candidate&&similarPrint(x.print,sample.print))
  seen.push({candidate:p.candidate,print:sample.print})
  samples.push({id:r.id,file:r.file,candidate:p.candidate,test:p.test,seed:p.seed,copy:copy?.name||'',repeat,...qScore(d.profile,sample,d.weights)})
 }
 qGuard()
 d.report=qRank(d,samples);d.state='complete'
 Object.assign(study,d)
 qReport(d);qProgress('Complete · '+samples.length+' images scored. Open a checkpoint below for matched close-ups.')
}
function qFailure(e){
 if(qualityStudy?.state==='rendering'||qualityStudy?.state==='scoring')qualityStudy.state=qualityStudy.report?'complete':'incomplete'
 qProgress(e.message||String(e))
}
async function qTick(s){
 const d=qualityStudy
 if(!d||qualityBusy||d.state!=='rendering')return
 const count=qResults(d).length,total=d.names.length*d.n
 qProgress('Rendering · '+count+' / '+total+' · '+s.msg,count,total)
 $('qualityPause').textContent=s.paused?'Resume':'Pause'
 if(s.busy)return
 qualityBusy=true;d.state='scoring';qControls()
 try{await qEvaluate(d)}catch(e){qFailure(e)}
 finally{qualityBusy=false;qControls();qSave()}
}
async function qImport(d){
 const pending=[]
 try{
  for(const [candidate,g] of d.groups.entries())for(const [test,f] of g.files.entries()){
   qGuard()
   if(!/\.(png|webp|jpe?g)$/i.test(f.name))throw Error('Choose PNG, JPEG or WebP images.')
   const url=URL.createObjectURL(f),id='local-'+newKey()
   const item={id,url,local:true,boxes:{},file:f.name,settings:{qualityKey:d.key,candidate,test,label:g.name+' · sample '+(test+1)}}
   pending.push(item)
   const im=await getImage(url)
   item.f={0:features(im)};item.settings.width=im.naturalWidth;item.settings.height=im.naturalHeight
  }
 }catch(e){for(const r of pending)URL.revokeObjectURL(r.url);throw e}
 for(const r of pending){
  results.set(r.id,r);$('result').add(new Option(r.settings.label+' · '+r.file,r.id))
 }
 delete d.groups;gallery();draw()
}
async function qStart(retry=false){
 if(qualityBusy||qualityStudy?.state==='rendering')return
 qualityBusy=true;qCancel=false;qControls()
 try{
  if(active)throw Error('Wait for the current render to finish.')
  if(retry){
   const d=qualityStudy
   if(!d)throw Error('Start a comparison first.')
   d.state='scoring'
   await qEvaluate(d,true);return
  }
  const d=qDesign()
  if(d.plans){
   if(!online||!d.plans[0].model)throw Error('Connect ComfyUI and choose a base checkpoint or use existing samples.')
   for(const [k] of fields)if(!$(k).reportValidity())throw Error('Check '+k)
   if(!confirm('Render '+d.plans.length+' images with '+d.plans[0].model+'?'+performanceEstimate(d.plans)+'\n'+d.names.map(n=>n||'Base model').join('\n')+'\n\n'+d.plans.filter(p=>p.candidate===0&&p.seed===d.plans[0].seed).map(p=>p.positive).join('\n')))return
  }
  await qPrepare(d);qGuard()
  if(d.plans){
   await api('run',{plans:d.plans})
   d.state='rendering';qualityStudy=d;qReport(null);active=true
   qProgress('Started · leave Studio open. You can use other tabs.')
  }else{
   await qImport(d)
   qualityStudy=d;d.state='scoring';qReport(null)
   await qEvaluate(d)
  }
 }catch(e){qFailure(e)}
 finally{qualityBusy=false;qControls();qSave()}
}
$('qualityLab').ontoggle=()=>{if($('qualityLab').open){qFiles();qPreview()}}
$('qualityLab').oninput=qPreview
$('qualityRefresh').onclick=async()=>{try{await models();qFiles();qPreview()}catch(e){qProgress(e.message)}}
$('qualityAdd').onclick=qGroup
$('qualityCurrent').onclick=()=>{$('qualityPrompts').value=qPrompt();qPreview()}
$('qualityExamples').onclick=()=>{$('qualityPrompts').value='portrait of an adult woman, looking at viewer, soft window light, detailed eyes\n'+
 'adult woman in a blue coat, three-quarter view, smiling, busy evening street, detailed eyes';qPreview()}
$('qualityAssign').onclick=()=>openSection('training')
$('qualityStart').onclick=()=>qStart()
$('qualityRetry').onclick=()=>qStart(true)
$('qualityStop').onclick=()=>{if(qualityStudy?.state==='rendering')$('stop').click();else qCancel=true}
$('qualityPause').onclick=()=>$('pause').click()
$('qualitySave').onclick=()=>{
 const {fingerprints,profile,...report}=qualityStudy
 save('lora-quality.json',{format:'studio-quality-1',...report})
}
qGroup();qGroup()
