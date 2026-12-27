let artistData=null,artistRequest=0
const eyeStyleTags=new Set(['eyelashes','long_eyelashes','eye_reflection','eyeshadow','thick_eyelashes'])
function resetArtist(){
 artistRequest++;artistData=null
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
 return [text,...extra].join(', ')
}
function artistPreview(){
 const on=$('artistAuto').checked, p=artistData?.owner===workspaceID?artistData:null
 $('artistStudyUse').checked=on
 const manual=plainEditor(),neg=promptValue('negative'),lighting=promptValue('lighting')
 const text=withTriggers({lora:val('lora'),characterLora:val('characterLora'),styleTrigger:promptValue('styleTrigger'),characterTrigger:promptValue('characterTrigger')},manual)
 const rows=artistSuggestions(text,neg,lighting)
 const additions=artistPrompt(text,neg,lighting).slice(text.length).replace(/^, /,'')
 const tags=rows.map(([k,n])=>k+' '+Math.round(n*100/p.images)+'%').join(' · ')
 const summary=p?.images?p.scans+(p.scans===1?' study':' studies')+' · '+p.images+' images':'No completed studies in this project yet.'
 $('artistBadge').textContent=on?(!$('include_artist').checked?'Muted':additions?'Active':'Waiting for matching cues'):'Off'
 $('artistStats').textContent=summary+' '+(tags||'A tag must appear on at least two images, meet the frequency threshold and be absent from your prompts.')
 $('artistStudyNote').textContent=summary+' '+(on?'New prompts use matching tags after each completed scan.':'Turn on to use the findings in Generate.')
 $('artistApplied').hidden=!on||!additions
 $('artistApplied').textContent=on&&additions?'Artist study adds · '+additions+(tags?' · '+tags:''):''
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
