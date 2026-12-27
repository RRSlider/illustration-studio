const qOriginals=(role,target=trainingTarget)=>refs.filter(r=>r.file&&(target==='style'?styleItems:characterItems).get(r)?.role===role)
const projectFields=[['size','Resolution',1024,256,2048,64],['batch','Batch size',1,1,64],['steps','Training steps',1000,1,1000000],['save','Save every N steps',250,1,1000000],['rank','Rank',16,1,512],['alpha','Alpha',16,1,512],['rate','Learning rate',.0001,.0000001,.1,.0000001],['seed','Training seed',42,0,2147483647]]
for(const [id,label,...args] of projectFields)number('trainFields','train_'+id,label,...args)
$('trainFamily').onchange=()=>{$('train_size').value=val('trainFamily')==='SDXL'?1024:512}
const trainingKeys=['trigger','trainFamily','trainPrecision',...projectFields.map(([id])=>'train_'+id)]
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
 ['Captions','Draft captions, review changing features, then assign Training or Holdout. Existing assignments are preserved.','nightPrep'],
 ['Hardware','Check the rendering device below. Choose settings for the machine that will actually train. Run the launcher check there to verify CUDA.','performancePanel'],
 ['Train','Review training settings, then export your private ZIP. Use the GPU guide to prepare the check and start commands.','gpuGuide'],
 ['Evaluate','Use the same prompts and seeds for each checkpoint. Inspect results against your held-out originals in Compare.','mixer'],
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
 summaryProject()
}
function recordProject(){
 const r=selectedRef()
 if(r?.file)projectItems.set(r,{role:val('roleChoice'),caption:val('trainCaption')})
 summaryProject()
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
