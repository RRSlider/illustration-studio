const projectFields=[['size','Resolution',1024,256,2048,64],['batch','Batch size',1,1,64],['steps','Training steps',1000,1,1000000],['save','Save every N steps',250,1,1000000],['rank','Rank',16,1,512],['alpha','Alpha',16,1,512],['rate','Learning rate',.0001,.0000001,.1,.0000001],['seed','Training seed',42,0,2147483647]]
for(const [id,label,...args] of projectFields)number('trainFields','train_'+id,label,...args)
$('trainFamily').onchange=()=>{$('train_size').value=val('trainFamily')==='SDXL'?1024:512}
const atFields=[
 ['rounds','Maximum rounds',10,1,100],['hours','Time limit in hours',8,.1,168,.1],
 ['patience','Stop after this many rounds without a clear gain',3,1,100],['gain','Minimum gain in points',1,0,100,.1],
 ['keep','Keep best checkpoints',3,1,20],['final','Final holdout count',1,1,10000],
 ['seeds','Seeds per prompt',2,1,8],['renderSteps','Preview steps',20,1,100],
 ['strength','LoRA strength',.8,.01,2,.01],['cfg','Preview CFG',5.5,0,30,.1],
 ['eyes','Eye weight',55,0,100],['face','Face weight',35,0,100],['frame','Scene weight',10,0,100],
 ['maxSize','Maximum resolution',1024,256,2048,64],['maxRank','Maximum rank',64,1,512],['port','ComfyUI port',8188,1,65535]]
atFields.forEach(([k,...args],i)=>number(i<4?'atLimits':'atDetails','at_'+k,...args))
const atChoices={rate:'Learning rate',steps:'Training steps',rank:'Rank and proportional alpha',size:'Resolution',face:'Extra face crops',eyes:'Extra eye crops',balance:'Reduce similar compositions',captions:'Clean or reorder caption tags'}
for(const [k,label] of Object.entries(atChoices)){
 const l=document.createElement('label'),b=document.createElement('input')
 b.type='checkbox';b.id='atTune_'+k;b.checked=true;l.append(b,' '+label);$('atTune').append(l)
}
function showAdaptive(){
 $('atPanel').hidden=$('atGuide').hidden=!$('atEnabled').checked
 $('gpuCommands').hidden=true
}
$('atEnabled').onchange=showAdaptive
$('atPreset').onchange=()=>{
 const p=[[3,2,2,1,14,45,30,25],[10,8,3,2,20,55,35,10],[20,16,5,4,30,50,35,15],[10,8,3,3,24,65,30,5]][$('atPreset').selectedIndex]
 if(p)['rounds','hours','patience','seeds','renderSteps','eyes','face','frame'].forEach((k,i)=>$('at_'+k).value=p[i])
}
$('atPanel').oninput=e=>{if(e.target.id.startsWith('at_'))$('atPreset').value='Custom'}
function adaptiveSettings(c,holdouts){
 const a={}
 for(const [k,label] of atFields){
  if(!$('at_'+k).checkValidity())throw Error('Check '+label)
  a[k]=num('at_'+k)
 }
 a.weights=[a.eyes,a.face,a.frame]
 a.prompts=[...new Set((val('atPrompts').trim()||val('qualityPrompts').trim()||qPrompt()).split('\n').map(x=>x.trim()).filter(Boolean))]
 a.negative=val('negative')
 a.tune=Object.keys(atChoices).filter(k=>$('atTune_'+k).checked)
 a.rollback=$('atRollback').checked;a.resume=$('atResume').checked
 if(holdouts<=a.final)throw Error('Hold out at least '+(a.final+1)+' images for tuning and the final check.')
 if(!a.tune.length||!a.weights.some(Boolean))throw Error('Choose at least one adjustment and one scoring region.')
 if(a.maxRank<c.rank||a.maxSize<c.size)throw Error('Raise the adaptive rank or resolution limit to fit your training settings.')
 if(!a.prompts.length||a.prompts.length>8)throw Error('Use one to eight evaluation prompts.')
 return a
}
$('atReport').onchange=async()=>{
 const box=$('atSummary'),file=$('atReport').files[0]
 if(!file)return
 try{
  const r=JSON.parse(await file.text())
  const display=v=>v==null?'unrated':v+' / 100'
  const lines=[r.reason||'In progress or paused',r.best?'Best · '+r.best.file+' · '+display(r.best.score):'No eligible checkpoint',
   'Final check · '+(r.final?display(r.final.score):'pending or unavailable')]
  for(const row of r.history){
   lines.push('Round '+row.round+' · '+row.change+' · '+display(row.score)+' · eyes '+row.regions.eyes+' · face '+row.regions.face+' · scene '+row.regions.frame)
   for(const x of row.checkpoints)lines.push('  '+x.source+' · '+display(x.score)+' · visible '+x.coverage+'/'+x.samples.length+' · possible copies '+x.copies+' · repeats '+x.repeats)
  }
  box.textContent=lines.join('\n')
 }catch{box.textContent='Choose report.json from an adaptive run.'}
}
const trainingKeys=[...[...$('adaptiveTraining').querySelectorAll('input:not([type=file]),select,textarea')].map(e=>e.id),'trigger','trainFamily','trainPrecision',...projectFields.map(([id])=>'train_'+id)]
const readRecipe=()=>Object.fromEntries(trainingKeys.map(k=>[k,$(k).type==='checkbox'?$(k).checked:val(k)]))
const originalRecipe=readRecipe()
let recipes={style:{...originalRecipe},character:{...originalRecipe}}
function trainingState(){
 recipes[trainingTarget]=readRecipe()
 return {target:trainingTarget,recipes}
}
function selectTraining(target,stored){
 if(stored)recipes={style:{...originalRecipe,...stored.style},character:{...originalRecipe,...stored.character}}
 else recipes[trainingTarget]=readRecipe()
 trainingTarget=target==='character'?'character':'style'
 $('trainTarget').value=trainingTarget
 projectItems=trainingTarget==='style'?styleItems:characterItems
 for(const k of trainingKeys)$(k)[$(k).type==='checkbox'?'checked':'value']=recipes[trainingTarget][k]
 showAdaptive()
 $('targetAdvice').textContent=trainingTarget==='style'?'Use varied characters, poses and settings in one consistent art style. Caption the subjects and scene so the style trigger can represent the rendering.':'Use one character across expressions, angles and outfits. Vary the visual style where possible. Caption changing details and keep identity tied to the character trigger.'
 $('projectExport').textContent='Export '+(trainingTarget==='style'?'style':'character')+' training ZIP'
 $('projectMessage').textContent='';$('gpuCommands').hidden=true
 showProject()
}
$('trainTarget').onchange=()=>selectTraining(val('trainTarget'))
let guideStage=0
const guideSteps=[
 ['Target','Choose Art style for rendering across subjects or Character for one identity. Use a separate trigger for each.','trainTarget'],
 ['Artwork','Add varied originals. Reserve distinct, unseen faces with visible eyes for evaluation. Run Dataset health to check duplicates and coverage.','refPane'],
 ['Captions','Draft captions, check flags in Intelligent caption review, then assign Training or Holdout. Existing assignments are preserved.','nightPrep'],
 ['Hardware','Check the rendering device below. Choose settings for the machine that will actually train. Run the launcher check there to verify CUDA.','performancePanel'],
 ['Train','Review training settings, choose standard or Adaptive, then export your private ZIP. Use the GPU guide to prepare the check and start commands.','adaptiveTraining'],
 ['Evaluate','For adaptive runs open report.json in Adaptive LoRA Training. Otherwise compare installed checkpoints or matching samples with held-out art in Quality Lab.','qualityLab'],
 ['Install','In Desktop choose File → Install LoRA, select a trusted .safetensors file and your ComfyUI folder. Alternatively copy it into models/loras. Refresh models and select the correct mixer slot.','mixer']]
function guideView(){
 const [name,help]=guideSteps[guideStage],h=hardwareReport?.info
 $('guideTarget').textContent=trainingTarget+' · '+(guideStage+1)+' of 7'
 $('guideHeading').textContent=(guideStage+1)+' · '+name
 $('guideText').textContent=help
 $('guidePrev').disabled=!guideStage;$('guideNext').disabled=guideStage===6
 for(const [i,b] of [...$('guideStages').children].entries())b.setAttribute('aria-pressed',String(i===guideStage))
 const advice=h?.backend==='cuda'?'CUDA detected. Start with batch 1, rank 8 or 16 and Quick. Memory fit needs a real test.':h?'Use a separate CUDA machine for this launcher. You can still prepare and evaluate here.':'Hardware check pending.'
 $('guideReady').textContent=guideStage===3?(h?.device||'')+' · '+advice:$('projectCount').textContent
}
for(const [i,[name]] of guideSteps.entries()){
 const b=document.createElement('button');b.textContent=name;b.onclick=()=>{guideStage=i;guideView()};$('guideStages').append(b)
}
$('guidePrev').onclick=()=>{guideStage=Math.max(0,guideStage-1);guideView()}
$('guideNext').onclick=()=>{guideStage=Math.min(6,guideStage+1);guideView()}
$('guideAction').onclick=()=>{
 const id=guideSteps[guideStage][2]
 if(id==='trainTarget'){$(id).focus();return}
 if(guideStage===4){$('trainingOptions').open=true;$('gpuGuide').open=true}
 if(guideStage===6)models().catch(e=>note(e.message))
 openSection(id)
}
function summaryProject(){
 let train=0,hold=0,empty=0,total=0
 for(const r of refs){
  const row=projectItems.get(r)
  if(!row||row.role==='skip')continue
  total+=r.file.size
  if(row.role==='holdout')hold++
  else{train++;if(!row.caption.trim())empty++}
 }
 if($('qualityLab').open)qPreview()
 $('projectCount').textContent=train+' training · '+hold+' held out · '+empty+' missing captions · '+(total/1048576).toFixed(1)+' MiB'
 guideView()
}
function showProject(){
 const r=selectedRef(),row=projectItems.get(r)
 $('projectName').textContent=r?.name||'Add a reference first'
 $('roleChoice').value=row?.role||'skip';$('trainCaption').value=row?.caption||''
 for(const key of ['roleChoice','trainCaption','keepTrain','keepHold','useTags'])$(key).disabled=!r?.file
 $('projectPrev').disabled=$('reference').selectedIndex<=0
 $('projectNext').disabled=!refs.length||$('reference').selectedIndex>=refs.length-1
 summaryProject();showCaptionReview()
}
function recordProject(){
 const r=selectedRef()
 if(r?.file){
  const old=projectItems.get(r)||{},caption=val('trainCaption')
  projectItems.set(r,{...old,role:val('roleChoice'),caption,approved:old.caption===caption?old.approved:[]})
 }
 summaryProject();showCaptionReview()
}
$('trainCaption').oninput=recordProject;$('roleChoice').onchange=recordProject
for(const id of ['Prev','Next'])bind('project'+id,()=>$(id.toLowerCase()).click())
for(const [id,value] of [['keepTrain','train'],['keepHold','holdout']])bind(id,()=>{
 if(value==='train'&&!val('trainCaption').trim())throw Error('Review a caption first.')
 $('roleChoice').value=value;recordProject();$('next').click()
})
bind('useTags',()=>{
 if($('scanView').selectedIndex===2)throw Error('Choose a single reference view first.')
 const tags=val('trainCaption').split(',').map(t=>t.trim()).filter(Boolean),seen=new Set(tags.map(canon))
 if(!chosen.size)throw Error('Select tags from the analyzer first.')
 for(const t of chosen)if(!seen.has(t))tags.push(t)
 $('trainCaption').value=tags.join(', ');recordProject()
})
const crcLookup=Uint32Array.from({length:256},(_,i)=>{
 for(let n=0;n<8;n++)i=(i>>>1)^((i&1)?0xedb88320:0)
 return i>>>0
})
