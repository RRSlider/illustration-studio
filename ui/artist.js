let styleHistory=[]
let artistData=null, artistRequest=0,visualBusy=false,visualStop=false
const visualWeights={Eyes:100,Face:90,Rendering:80,Linework:80,Hair:70,Colors:60,Composition:30,Lighting:0}
for(const [name,n] of Object.entries(visualWeights)){
 const l=document.createElement('label'),input=document.createElement('input'),output=document.createElement('span')
 input.type='range';input.id='vis'+name;input.value=n;input.step=5
 output.id='val'+name;l.append(name+' ',output,input);$('visualSliders').append(l)
}
function visualCues(){
 const profile=artistData?.owner===workspaceID?artistData?.profile:null
 const cues=[]
 for(const k of Object.keys(visualWeights)){
  const group=profile?.[k],weight=num('vis'+k)
  $('val'+k).textContent=weight+'% · '+(group?.n||0)+' samples'
  if(!group)continue
  const v=group.values
  const label={Eyes:v[0]>.22?'bold upper lashes':v[8]>.04?'bright eye highlights':'soft iris shading',
   Face:v[7]>.27?'large expressive eyes':v[3]>.24?'strong facial shading':'soft facial shading',
   Rendering:v[0]>.55?'flat color areas':'detailed shading',Linework:v[0]>.14?'dense linework':'sparse linework',
   Colors:v[0]<.07?'muted palette':v[2]-v[4]>.06?'warm palette':'colorful palette',
   Hair:v[3]>.06?'bright hair highlights':'subtle hair highlights',
   Composition:v[18]>.38?'close-up portrait':v[18]!=null?'environmental portrait':'balanced composition',
   Lighting:v[0]<.36?'low key lighting':v[0]>.68?'high key lighting':'balanced lighting'}[k]
  if(weight)cues.push({k,label,weight,n:group.n})
 }
 return cues.sort((a,b)=>b.weight-a.weight)
}
function visualExtras(text,negative,lighting,slots){
 if(!slots||!$('visualPrompts').checked||tagMode())return []
 const used=(text+', '+negative).toLowerCase().replaceAll('eyelashes','lashes').replaceAll('_',' ')
 return visualCues().filter(x=>x.n>=2&&!used.includes(x.label)&&
  (x.k!=='Eyes'||$('artistEyes').checked)&&(x.k!=='Lighting'||($('artistLight').checked&&!lighting.trim()))&&
  (x.k!=='Composition'||!val('framing').trim())).slice(0,slots).map(x=>x.label)
}
const viewNames=['Unclassified','Single eye','Narrow pair','Open pair','Marked region','Wink','Closed eyes']
for(const key of ['referenceView','resultView']){
 const picker=$(key)
 for(const id of [3,2,5,6,1])picker.add(new Option(viewNames[id],String(id)))
 picker.onchange=()=>{
  const item=key==='referenceView'?selectedRef():[...results.values()].at(-1)
  if(item){item.eyeView=num(key);qSave()}
 }
}
function labelView(sample,item){
 if(item.eyeView&&[1,2,3,5,6].includes(item.eyeView)){
  const [id,scale=1]=sample.View||[]
  sample.View=[item.eyeView,id===1?scale*.65:scale]
 }
 return sample
}
function compareVisual(sample,profile,weights,matchViews=true){
 const [view,scale=1]=sample.View||[]
 const parts=[],scores={},details={}
 let sum=0,total=0,possible=0
 const similar=(key,useView)=>{
  const full=profile[key],group=useView?full?.views?.[view]:full
  if(!group||!sample[key])return null
  const diff=group.values.flatMap((x,i)=>x==null||sample[key][i]==null?[]:[Math.abs(x-sample[key][i])])
  return diff.length?100/(1+qMean(diff)*10):null
 }
 for(const [key,weight] of Object.entries(weights)){
  if(!weight||!profile[key])continue
  possible+=weight
  const extra={Eyes:'Lids',Face:'Contour'}[key]
  const matched=!!(extra&&matchViews&&view&&profile[key].views?.[view]?.n>=3)
  let score=similar(key,matched)
  if(score==null){parts.push(key+' unmeasured');continue}
  if(extra){
   const detail=similar(extra,matched)
   if(detail!=null){
    details[extra]={group:matched?profile[extra].views[view]:profile[extra],matched}
    score=score*.7+detail*.3
    parts.push((extra==='Lids'?'Lashes and iris ':'Contour and cheeks ')+Math.round(detail))
   }
  }
  let reliability=1
  if(view&&key==='Eyes')reliability=Math.max(.25,scale)*(view===1 ? .65 : view===4 ? .8 : 1)
  const effective=weight*reliability
  sum+=effective*score;total+=effective;scores[key]=Math.round(score)
  parts.push(key+' '+scores[key]+(matched?' (matched view)':''))
 }
 const coverage=possible?Math.round(100*total/possible):0
 if(view)parts.unshift(viewNames[view]+(view===1?' · possible wink, angle or occlusion':''))
 return {points:total?Math.round(sum/total):null,parts,coverage,scores,details}
}
// Indices follow the normalized Lids and Contour vectors in vision.py.
function showFaceReport(sample,details,name){
 const host=$('faceRows')
 host.replaceChildren()
 $('faceReport').hidden=true
 const sections=[
  ['Lids','Eyes',[[0,'Upper lid ink'],[2,'Lid curve variation'],[4,'Dark eye area'],[5,'Eye color spread'],[6,'Upper minus lower brightness'],[7,'Bright eye area'],[9,'Highlight height from top']]],
  ['Contour','Face',[[0,'Cheek width'],[1,'Lower face width'],[2,'Chin width'],[3,'Cheek warmth (red minus green)'],[5,'Cheek texture']]]
 ]
 for(const [key,title,metrics] of sections){
  if(!details[key])continue
  const {group,matched}=details[key]
  const table=document.createElement('table')
  const add=(row,tag,value)=>{
   const cell=document.createElement(tag)
   cell.textContent=value
   row.append(cell)
  }
  const head=table.createTHead().insertRow()
  for(const label of ['Measure','Result','Reference','Diff.'])add(head,'th',label)
  const body=table.createTBody()
  for(const [i,label] of metrics){
   const value=sample[key][i],ref=group.values[i]
   if(!Number.isFinite(value)||!Number.isFinite(ref))continue
   const row=body.insertRow()
   add(row,'th',label)
   for(const x of [value,ref])add(row,'td',(100*x).toFixed(1))
   const diff=Math.round(1000*(value-ref))/10
   add(row,'td',(diff>0?'+':'')+diff.toFixed(1))
  }
  if(!body.rows.length)continue
  const pool=matched?viewNames[sample.View[0]]:'Pooled'
  table.createCaption().textContent=title+' · '+pool+' · '+group.n+' samples'
  host.append(table)
 }
 if(host.childElementCount){
  const note=document.createElement('p')
  note.textContent=(name||'Compared result')+' · Values shown on a ×100 scale. Missing measurements are omitted.'
  host.prepend(note)
  $('faceReport').hidden=false
 }
}
function profileScore(sample,profile,result){
 const weights=Object.fromEntries(Object.keys(visualWeights).map(k=>[k,num('vis'+k)]))
 const byView=$('matchViews').checked
 const {points,parts,coverage,details}=compareVisual(sample,profile,weights,byView)
 showFaceReport(sample,details,result?.file||result?.id)
 if(points==null)return 'No comparable regions. Enable weights or mark a face and eyes in References. '+parts.join(' · ')
 parts.unshift(coverage+'% weighted coverage')
 let change=''
 if(result?.settings){
  const s=result.settings
  if(s.seed!=null&&s.model){
   const match=JSON.stringify([2,byView,sample.View?.[0],coverage,profile,weights,s.model,s.seed,s.width,s.height,s.steps,s.sampler,s.scheduler])
   const id=result.id||result.file
   const last=styleHistory.find(r=>r.match===match&&r.id!==id)
   if(last)change=' · '+(points>last.points?'+':'')+(points-last.points)+' points vs '+last.name
   styleHistory=[{id,name:result.file||id,match,points,parts,change},...styleHistory.filter(r=>r.id!==id)].slice(0,30)
   qSave()
  }
 }
 return points+' / 100'+change+' · '+parts.join(' · ')
}
async function runVisual(compare){
 if(visualBusy)return
 showFaceReport(null,{})
 const owner=workspaceID,items=compare?[...results.values()].slice(-1):groupRefs().filter(x=>x.file)
 if(!items.length)throw Error(compare?'Generate or import a result first.':'Add reference images first.')
 visualBusy=true;visualStop=false;$('stopVisual').hidden=false
 const msg=$('visualMessage')
 try{
  if(!compare)await saveArtistOwner()
  let done=0
  for(const r of items){
   if(visualStop||workspaceID!==owner)break
   msg.textContent='Measuring '+(done+1)+' of '+items.length
   const sample=await qMeasure(r,null,true)
   if(workspaceID!==owner||visualStop)break
   labelView(sample.styleFeatures,r)
   if(compare){
    const profile=artistData?.owner===owner?artistData.profile:null
    msg.textContent=profileScore(sample.styleFeatures,profile||{},r)
    return
   }
   const digest=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',await r.file.arrayBuffer())),x=>x.toString(16).padStart(2,'0')).join('')
   await localRequest('measure/'+owner+'/0',JSON.stringify({[digest]:sample.styleFeatures}));done++
  }
  msg.textContent=(visualStop?'Stopped · ':'')+done+' references measured. Exact duplicates count once.'
 }finally{visualBusy=false;$('stopVisual').hidden=true;if(!compare)await refreshArtist()}
}
for(const [id,compare] of [['measureRefs',false],['scoreLatest',true]])$(id).onclick=()=>runVisual(compare).catch(e=>$('visualMessage').textContent=e.message)
$('stopVisual').onclick=()=>{visualStop=true}
const eyeStyleTags=new Set(['eyelashes','long_eyelashes','eye_reflection','eyeshadow','thick_eyelashes'])
function resetArtist(){
 artistRequest++;artistData=null;styleHistory=[]
 for(const [name,n] of Object.entries(visualWeights))$('vis'+name).value=n
 $('visualPrompts').checked=$('studyVisual').checked=false
 $('matchViews').checked=true
 $('visualMessage').textContent=''
 showFaceReport(null,{})
 $('teachCaption').checked=false
 for(const k of ['artistAuto','artistEyes','artistLight','artistStudyUse'])$(k).checked=false
 $('artistMin').value='30';$('artistLimit').value='4'
 artistPreview()
}
function artistSuggestions(text,negative,lighting){
 const profile=artistData
 if(!profile||profile.owner!==workspaceID||!profile.images)return []
 const taken=new Set([text,negative].join(',').split(',').map(t=>canon(t).replace(/^\((.+?)(?::[\d.]+)?\)$/,'$1')))
 const groups=[['lineart','no_lineart'],['colorful','monochrome','greyscale','grayscale','sepia'],['long_eyelashes','eyelashes','thick_eyelashes'],['night','sunlight','dusk','sunset','twilight','moonlight']]
 const rows=[]
 for(const [tag,count] of Object.entries(profile.counts).sort(([a,x],[b,y])=>y-x||a.localeCompare(b))){
  if(count<2||100*count<profile.images*num('artistMin')||taken.has(tag))continue
  const ok=eyeStyleTags.has(tag)?$('artistEyes').checked:
    lightingTag.test(tag)?$('artistLight').checked&&!lighting.trim():renderingTag.test(tag)||visualMetadata.has(tag)
  if(!ok||groups.some(g=>g.includes(tag)&&g.some(x=>taken.has(x))))continue
  rows.push([tag,count]);taken.add(tag)
  if(rows.length>=num('artistLimit'))break
 }
 return rows
}
function artistPrompt(text,negative,lighting){
 if(!$('artistAuto').checked||!$('include_artist').checked||!text.trim())return text
 const extra=artistSuggestions(text,negative,lighting).map(([t])=>tagMode()?spelling(t):t.replaceAll('_',' '))
 return [text,...extra,...visualExtras(text,negative,lighting,num('artistLimit')-extra.length)].join(', ')
}
function artistPreview(){
 const on=$('artistAuto').checked, p=artistData?.owner===workspaceID?artistData:null
 $('artistStudyUse').checked=on
 const manual=plainEditor(),neg=promptValue('negative'),lighting=promptValue('lighting')
 const text=withTriggers({lora:val('lora'),characterLora:val('characterLora'),styleTrigger:promptValue('styleTrigger'),characterTrigger:promptValue('characterTrigger')},manual)
 const rows=artistSuggestions(text,neg,lighting)
 const additions=artistPrompt(text,neg,lighting).slice(text.length).replace(/^, /,'')
 const tags=rows.map(([k,n])=>k+' '+Math.round(n*100/p.images)+'%').join(' · ')
 const summary=p?.images?p.scans+(p.scans===1?' study':' studies')+' · '+p.images+' images':p?.profile?.Colors?.n?'Visual profile ready. No tag study yet.':'No completed studies in this project yet.'
 $('artistBadge').textContent=on?(!$('include_artist').checked?'Muted':additions?'Active':'Waiting for matching cues'):'Off'
 $('artistStats').textContent=summary+' '+(tags||'A tag must appear on at least two images, meet the frequency threshold and be absent from your prompts.')
 $('artistStudyNote').textContent=summary+' '+(on?'New prompts use matching tags after each completed scan.':'Turn on to use the findings in Generate.')
 $('artistApplied').hidden=!on||!additions
 $('artistApplied').textContent=on&&additions?'Artist study adds · '+additions+(tags?' · '+tags:''):''
 const cues=visualCues()
 $('visualNotes').textContent=cues.map(x=>x.label).join(' · ')
 const eyes=p?.profile?.Eyes,views=eyes?.views||{}
 $('viewCoverage').textContent=p?.profile?[
  ...Object.entries(views).map(([id,v])=>viewNames[id]+' '+v.n),
  'Eye regions '+(eyes?.n||0)+' / '+(p.profile.Colors?.n||0),
  'Lash and iris detail '+(p.profile.Lids?.n||0),
  'Cheek and contour detail '+(p.profile.Contour?.n||0),
  p.profile.Colors?.n&&!p.profile.Contour?'Study references again to add 2.0 measurements.':''
 ].filter(Boolean).join(' · '):'Study references to see detection coverage.'
 $('artistForget').disabled=!p?.images&&!p?.profile
}
async function saveArtistOwner(){
 const owner=workspaceID
 if(!readyProject||openingProject)throw Error('Wait for the project to open.')
 await persistProject(true)
 if(owner!==workspaceID||!projectRev)throw Error('Save the project and try again.')
 return owner
}
async function refreshArtist(){
 if(!desktopProjects)return
 const owner=workspaceID,request=++artistRequest
 const data=await localRequest('artist/'+owner+'/0')
 if(owner!==workspaceID||request!==artistRequest)return
 artistData={...data,owner}
 artistPreview()
}
$('artistPanel').hidden=!desktopProjects
$('artistStudyUse').onchange=()=>{
 $('artistAuto').checked=$('artistStudyUse').checked
 update()
}
$('artistPanel').onchange=()=>update()
$('artistStudyOpen').onclick=()=>{
 openSection('batchPanel')
 if(!$('batchMode').disabled){preferenceLoaded=true;$('batchMode').value='study';batchHint()}
}
bind('artistForget',async()=>{
 if(!confirm('Forget all Artist study findings for this project? Archived scans stay available. A running scan can add findings again.'))return
 const owner=workspaceID
 await persistProject(true)
 if(owner!==workspaceID)return
 await localRequest('forgetArtist/'+owner+'/'+projectRev)
 if(owner===workspaceID){resetArtist();update();scheduleProject()}
})
