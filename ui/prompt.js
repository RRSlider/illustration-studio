const sourcesUI={scene:'Subject',framing:'Framing',lighting:'Lighting',style:'Rendering',styleTrigger:'Style trigger',characterTrigger:'Character trigger',artist:'Artist study',leader:'Loaded optimizer edits',negative:'Negative prompt'}
let loadedEdits=null
for(const [k,name] of Object.entries(sourcesUI)){
 const label=document.createElement('label'),b=document.createElement('input'),t=document.createElement('small')
 b.id='include_'+k;b.type='checkbox';b.checked=true;t.id='from_'+k
 label.style.borderLeft='3px solid '+({artist:'#bf94f2',leader:'#e49e53',negative:'#d76581',characterTrigger:'#68a4da',styleTrigger:'#68a4da'}[k]||'var(--tabInk)')
 label.style.paddingLeft='8px';label.style.overflowWrap='anywhere';label.append(b,' '+name,document.createElement('br'),t);$('influences').append(label)
}
function editorSignature(){return JSON.stringify(['scene','framing','lighting','style','negative'].map(val))}
function leaderActive(){return loadedEdits&&loadedEdits.signature===editorSignature()}
function promptValue(k){
 if(!$('include_'+k).checked)return ''
 if(leaderActive()&&!$('include_leader').checked&&Object.hasOwn(loadedEdits.original,k))return loadedEdits.original[k]
 return val(k)
}
function plainEditor(){
 return ['scene','framing','lighting','style'].map(k=>tagMode()?promptValue(k).trim().replace(/,+$/,''):promptValue(k).trim()).filter(Boolean).join(', ')
}
function promptPreview(){
 const skipped=Object.keys(sourcesUI).filter(k=>!$('include_'+k).checked&&(k!=='leader'||leaderActive()))
 $('promptBadge').textContent=skipped.length?skipped.length+' muted':'Review influences'
 if(!$('finalPreview').open)return
 const p=base(),text=withTriggers(p,plainEditor())
 for(const k of Object.keys(sourcesUI)){
  let value
  if(k==='leader')value=leaderActive()?'Loaded in the editor':''
  else if(k==='artist')value=artistPrompt(text,p.negative,promptValue('lighting')).slice(text.length).replace(/^, /,'')
  else if(k.endsWith('Trigger'))value=(k==='styleTrigger'?p.lora:p.characterLora)?val(k):''
  else value=promptValue(k)
  $('from_'+k).textContent=!$('include_'+k).checked?'Muted':value||'Inactive'
 }
 const box=$('finalText');box.replaceChildren()
 for(const row of plans()){
  const entry=document.createElement('p')
  entry.textContent=row.label+' · Seed '+row.seed+'\n'+row.positive+'\nNegative · '+(row.negative||'None')
  box.append(entry)
 }
}
$('finalPreview').ontoggle=promptPreview
$('restoreInfluences').onclick=()=>{for(const k of Object.keys(sourcesUI))$('include_'+k).checked=true;update()}
function base(){
 let p={};for(let [k] of fields)p[k]=num(k)
 for(let k of ['model','sampler','scheduler','lora','characterLora','styleTrigger','characterTrigger','vae','negative'])p[k]=val(k)
 for(const k of ['styleTrigger','characterTrigger','negative'])p[k]=promptValue(k)
 if(tagMode())p.negative=p.negative.trim().replace(/,+$/,'')
 p.positive=plainEditor()
 return {...p,positive:artistPrompt(withTriggers(p,p.positive),p.negative,promptValue('lighting')),label:'Single image'}
}
function plans(){
 const p=base(),mode=$('mode').selectedIndex
 if(mode===1){
  let lines=val('styles').split('\n').map(s=>s.trim()).filter(Boolean)
  let rows=lines.map((s,i)=>({...p,positive:p.positive+', '+s,label:'Style '+(i+1)}))
  if($('baseline').checked)rows.unshift({...p,label:'Baseline'})
  if($('combined').checked&&lines.length>1)rows.push({...p,positive:p.positive+', '+lines.join(', '),label:'Combined'})
  return rows
 }
 if(mode===2)return Array.from({length:Math.min(17,num('count'))},(_,i)=>({...p,seed:p.seed+i,label:'Seed '+(p.seed+i)}))
 if(mode===7){
  const plain=plainEditor()
  return ['Checkpoint','Style only','Character only','Both'].map((label,i)=>{
   const q={...p,label,lora:i&1?p.lora:'',characterLora:i&2?p.characterLora:''}
   q.positive=artistPrompt(withTriggers(q,plain),q.negative,promptValue('lighting'));return q
  })
 }
 if(mode>=3){
  let k=['cfg','steps','strength','characterStrength'][mode-3]
  return [...new Set(val('values').split(',').map(v=>v.trim()).filter(Boolean).map(Number))].map(v=>({...p,[k]:v,label:k+' '+v}))
 }
 return [p]
}
