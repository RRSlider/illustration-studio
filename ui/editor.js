
const desktopProjects=document.documentElement.hasAttribute('data-desktop')
const newKey=()=>crypto.randomUUID().replaceAll('-','')
let workspaceID=desktopProjects?newKey():null,linkedStudy='',requestedModels={}

'use strict'
const $=id=>document.getElementById(id),val=id=>$(id).value,num=id=>Number(val(id))
// Coalesce background status reads and avoid stacking slow requests.
const backgroundReads=[]
function scheduleRead(ms,fn){
 backgroundReads.push({ms,fn,next:Date.now()+ms,running:false})
}
setInterval(()=>{
 const now=Date.now()
 for(const task of backgroundReads){
  if(now<task.next||task.running)continue
  task.next=now+task.ms;task.running=true
  Promise.resolve().then(task.fn).catch(e=>note(e.message)).finally(()=>{task.running=false})
 }
},500)
function note(t=''){$('error').textContent=t}
function bind(id,fn){$(id).onclick=async()=>{try{note();await fn()}catch(e){note(e.message)}}}
async function api(action,extra={}){
 if(desktopProjects&&['run','optStart','optResume'].includes(action))extra={...extra,project:workspaceID}
 const r=await fetch(location.pathname,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({action,...extra})})
 if(!r.headers.get('content-type')?.includes('json'))throw Error('Connection lost. Check the Studio terminal.')
 const a=await r.json();if(!r.ok)throw Error(a);return a
}
function save(name,data){
 const url=URL.createObjectURL(new Blob([typeof data==='string'?data:JSON.stringify(data,null,2)],{type:name.endsWith('csv')?'text/csv':'application/json'}))
 const a=document.createElement('a');a.download=name;a.href=url;a.click();setTimeout(()=>URL.revokeObjectURL(url),3000)
}
function number(parent,id,text,v,min,max,step=1){
 let l=document.createElement('label'),el=document.createElement('input');l.textContent=text
 Object.assign(el,{type:'number',id,min,max,step,value:v,required:true});l.append(el);$(parent).append(l)
}
const fields=[['width','Width',768,256,2048,8],['height','Height',768,256,2048,8],['seed','Seed',42,0,9007199254740991],['steps','Steps',24,1,100],['cfg','CFG',5.5,0,30,.1],['denoise','Denoise',1,.01,1,.01],['strength','Model strength',.8,-2,2,.01],['clip','CLIP strength',.8,-2,2,.01],['characterStrength','Model strength',.8,-2,2,.01],['characterClip','CLIP strength',.8,-2,2,.01]]
fields.forEach((a,i)=>number(i<6?'numbers':i<8?'weights':'characterWeights',...a))
const regions=['Full image','Face','Eyes','Hair','Custom'],props=['Brightness contrast','Color intensity','Color variation','Edge density','Flat areas','Highlights','Dark areas','Strong edges']
regions.forEach((v,i)=>number('regionWeights','r'+i,v,[1,3,3,2,1][i],0,10,.5))
props.forEach((v,i)=>number('metricWeights','m'+i,v,1,0,10,.5))
const frame=[['head and shoulders portrait',768,768],['waist up, hands in frame',704,896],['full body, standing, entire figure from head to shoes, room above head and below feet, hands visible',640,960],['wide establishing shot, full figure in surroundings',960,640],['waist-up medium close shot, character fills most of the frame, large expressive face in sharp focus, unobstructed eyes, slightly off center, visible surroundings behind shoulders',960,640],['',768,768]]
const lights=['neutral daylight, natural skin tones, white balanced lighting','warm golden hour, sunlit rim','cool moonlight, blue rim light','soft diffused studio light','soft directional window light','']
const defaults={characterLora:'',styleTrigger:'',characterTrigger:'',tagScope:'all',promptMode:'Free text',tagFormat:'Underscores',suggestLight:false,scene:'solo, adult woman, 35 years old, short brown hair, teal overcoat, smiling, seaside train station',framing:frame[0][0],lighting:lights[0],style:'soft background, anime illustration, clean lineart, tapered outlines, bold upper eyelashes, eye catchlights, grouped hair locks, glossy hair, cel shading, soft gradients, narrow rim light, best quality',negative:'low quality, blurry, photograph, realistic, 3d, watermark, text, logo, sketch',styles:['fine tapered dark brown contours, thick sweeping upper eyelashes, luminous layered irises, small sharp white catchlights','sculpted groups of hair strands, broad broken ribbons of reflected light across the bangs, fine flyaway strands','warm peach skin, defined cel shadow shapes with soft gradient edges, thin rose rim light, restrained pinpoint highlights, simplified distant scenery'].join('\n'),mode:'Single image',count:4,values:'4.5, 5.5, 6.5',frame:'Head and shoulders',light:'Neutral daylight',baseline:false,combined:true,model:'Illustrious-XL-v2.0.safetensors',sampler:'euler_ancestral',scheduler:'normal',vae:'',lora:''}
fields.forEach(a=>defaults[a[0]]=a[2])
regions.forEach((_,i)=>defaults['r'+i]=num('r'+i));props.forEach((_,i)=>defaults['m'+i]=1)
let undo=null,online=false,active=false,session=[],pendingPlans=[],refs=[],results=new Map(),zoom=false
function snapshot(){return Object.fromEntries(Object.keys(defaults).map(k=>[k,typeof defaults[k]==='boolean'?$(k).checked:val(k)]))}
function apply(data,warn=true){
 if(Object.hasOwn(data,'lora'))data={characterLora:'',characterStrength:.8,characterClip:.8,styleTrigger:'',characterTrigger:'',...data}
 undo=snapshot();let missing=[]
 for(const k of Object.keys(defaults)){
  if(!(k in data))continue
  let el=$(k)
  if(el.tagName==='SELECT'&&![...el.options].some(o=>o.value===data[k])){
   if(warn){missing.push(k);el.selectedIndex=-1}continue
  }
  if(el.type==='checkbox')el.checked=!!data[k];else el.value=data[k]
  delete requestedModels[k]
 }
 if(missing.length)note('Unavailable settings. Check '+missing.join(', ')+' before running.')
 update();draw();gallery()
}
async function models(){
 let data
 try{data=await api('options')}
 catch(e){
  online=false
  $('connection').textContent='Generation is offline. Start ComfyUI and choose Refresh models. You can still work with references and manga pages.'
  update()
  throw e
 }
 data.characterLora=data.lora
 for(const [k,list] of Object.entries(data)){
  const el=$(k),old=requestedModels[k]??(val(k)||defaults[k]);el.replaceChildren()
  if(k==='vae'||k==='lora'||k==='characterLora')el.add(new Option(k==='vae'?'Use checkpoint VAE':'None',''))
  for(const v of list)el.add(new Option(v,v))
  if(list.includes(old)){el.value=old;delete requestedModels[k]}
  else if(requestedModels[k])el.selectedIndex=-1
 }
 online=!!val('model');$('connection').textContent=online?'Local ComfyUI connected. Use a standard checkpoint with CLIP and VAE.':'No checkpoints found. Install a compatible checkpoint and refresh.'
 update()
}
function dimensions(w,h){$('width').value=w;$('height').value=h;update()}
for(let b of document.querySelectorAll('[data-size]'))b.onclick=()=>dimensions(...b.dataset.size.split(','))
$('frame').onchange=()=>{let [p,w,h]=frame[$('frame').selectedIndex];$('framing').value=tagMode()?formatTags(tagFrames[$('frame').selectedIndex]):p;if(val('frame')!=='Custom'&&!$('lockSize').checked)dimensions(w,h)}
$('light').onchange=()=>{const i=$('light').selectedIndex;$('lighting').value=tagMode()?formatTags(tagLights[i]):lights[i];update()}
$('mode').onchange=()=>{const i=$('mode').selectedIndex;if(i>=3&&i<=6)$('values').value=['4.5, 5.5, 6.5','16, 20, 24','0.5, 0.75, 1','0.5, 0.75, 1'][i-3];update()}
function mixLabel(p){
 return [p.lora&&('Style · '+p.lora+' ('+p.strength+' / '+p.clip+')'),p.characterLora&&('Character · '+p.characterLora+' ('+p.characterStrength+' / '+p.characterClip+')')].filter(Boolean).join(' · ')||'No LoRA'
}
function withTriggers(p,text){
 const taken=new Set(text.split(',').map(canon)),add=[]
 for(const tag of [p.characterLora&&p.characterTrigger,p.lora&&p.styleTrigger]){
  if(tag?.trim()&&!taken.has(canon(tag))){add.push(tag.trim());taken.add(canon(tag))}
 }
 return [...add,text].filter(Boolean).join(', ')
}
function checkMix(p){
 if(p.lora&&p.lora===p.characterLora)throw Error('Choose different files for style and character, or set one slot to None.')
 if(Object.keys(requestedModels).length)throw Error('Refresh models or replace unavailable files.')
}
bind('compareMix',()=>{
 const p=base();checkMix(p)
 if(!p.lora||!p.characterLora)throw Error('Choose both a style and a character LoRA first.')
 if($('extraRun'))$('extraRun').open=true
 $('mode').value='Compare LoRA mix';update();switchWorkspace('generate');$('run').focus()
})
