const vocabulary=new Set(/* vocabulary */)
const scans=new WeakMap(), corrections=new WeakMap()
let cancelScan=false,scanning=false,shown=[],chosen=new Set(),currentView='',previousRef=null
const selectedRef=()=>refs[$('reference').selectedIndex]
const visualMetadata=new Set(["acrylic_paint_(medium)", "anime_coloring", "ballpoint_pen_(medium)", "calligraphy_brush_(medium)", "colored_pencil_(medium)", "crosshatching", "faux_traditional_media", "graphite_(medium)", "greyscale", "halftone", "high_contrast", "ink_(medium)", "lineart", "marker_(medium)", "millipen_(medium)", "mixed_media", "monochrome", "nib_pen_(medium)", "no_lineart", "outline", "painterly", "painting_(medium)", "pastel_(medium)", "screentones", "sepia", "sketch", "traditional_media", "watercolor_(medium)", "watercolor_pencil_(medium)"])
const visualLabels=new Set([...visualMetadata,...["candlelight", "backlighting", "sunlight", "moonlight", "sunset", "dappled_sunlight", "sidelighting", "spotlight", "light_rays", "neon_lights", "colored_shadow", "twilight", "shadow", "dusk", "night", "bokeh", "lens_flare"]])
const frameTag=/^(portrait|close-up|extreme_close-up|upper_body|lower_body|full_body|cowboy_shot|wide_shot|very_wide_shot|from_(above|below|side|behind|outside)|profile|dutch_angle|foreshortening|looking_back|head_tilt|depth_of_field|perspective|pov|[a-z_]+_focus|over_the_shoulder|cropped|multiple_views|split_screen|fisheye|panorama|vanishing_point|three_quarter_view)$/
const lightingTag=/^(cloudy_day|shaded_face|light|lights|sunlight|sunbeam|sunset|sunrise|moonlight|night|dusk|twilight|dawn|shadow|shade|tree_shade|colored_shadow|afterglow|bokeh|lens_flare|glow|glowing|reflection|candlelight|candle|dappled_sunlight|spotlight|backlighting|sidelighting|rim_lighting|ambient_light|light_(particles|rays|trail)|(?:neon|stage|city|christmas)_lights|(?:ceiling|hanging)_light|volumetric_lighting|dark|dim_lighting)$/
const renderingTag=/^(chibi|comic|spot_color|chromatic_aberration|abstract|surreal|flat_color|pastel_colors|limited_palette|thick_lineart|monochrome|multiple_monochrome|greyscale|grayscale|greyscale_with_colored_background|sepia|high_contrast|contrast|colorful|sketch|lineart|no_lineart|painterly|painting|watercolor|realistic|photorealistic|retro_artstyle|style_parody|official_style|anime_coloring|traditional_media|faux_traditional_media|pixel_art|3d|screentones|halftone|hatching_\(texture\)|linear_hatching|crosshatching|color_trace|(?:[a-z]+_)?outline|(?:ink|painting|watercolor|colored_pencil|pastel|acrylic_paint|pencil|graphite|ballpoint_pen|marker|watercolor_pencil|millipen|nib_pen)_\(medium\)|[a-z0-9_]+_\(style\))$/
function groupTag(t){
 if(frameTag.test(t))return 'Framing'
 if(lightingTag.test(t))return 'Lighting & effects'
 if(renderingTag.test(t)||visualMetadata.has(t))return 'Rendering'
 if(/eye|pupil|brow(?!n)|lash|blush|mouth|lips|smile|teeth|nose|wink|expression|fang|tongue|frown/.test(t))return 'Face & eyes'
 if(/hair|bangs|braid|ponytail/.test(t))return 'Hair'
 return /background|room|sky|outdoors|indoors|beach|window|landscape|water|sea$|cloud|building|tree|bed$/.test(t)?'Setting':'Subject & other'
}
const draftGroup={'Framing':'tagFraming','Lighting & effects':'tagLighting','Rendering':'tagStyle'}
function visualSuggestions(item){
 const hints=[],f=item?.f?.[0],box=item&&regionBoxes(item,'face')[0]
 const face=item?.boxes?.[1]?'Marked face':'Detected face'
 if(box?.[3]>=.45)hints.push(['tagFraming','close-up',face+' occupies '+Math.round(box[3]*100)+'% of image height'])
 else if(box?.[3]>=.28)hints.push(['tagFraming','portrait',face+' occupies '+Math.round(box[3]*100)+'% of image height'])
 if(f?.length===8){
  if(f[6]>.5)hints.push(['tagLighting','dark','Dark pixels '+Math.round(f[6]*100)+'%'])
  if(f[0]>.29)hints.push(['tagStyle','high_contrast','Brightness deviation '+f[0].toFixed(2)])
  if(f[1]<.025&&f[2]<.04)hints.push(['tagStyle','greyscale','Very little color variation'])
 }
 const v=item?.visualFeatures
 if(v){
  if(v.dark>.5)hints.push(['tagLighting','dark','Mostly dark pixels'])
  if(v.contrast>.27)hints.push(['tagStyle','high_contrast','Brightness deviation '+v.contrast.toFixed(2)])
  if(v.color<.025)hints.push(['tagStyle','greyscale','Very little color variation'])
  if(v.rim<-.18&&v.dark>.12)hints.push(['tagLighting','shadow','Darker edges than center'])
  if(v.color>.25&&f?.[2]>.12)hints.push(['tagStyle','colorful','Strong, varied colors'])
 }
 return hints
}
const danComparisons=new WeakMap()
function comparisonFor(item){
 return $('compareLooks').checked&&$('useLearning').checked?danComparisons.get(item):null
}
function danOptions(item,key){
 const group={tagFraming:'Framing',tagLighting:'Lighting',tagStyle:'Rendering'}[key]
 const section=comparisonFor(item)?.groups[group]
 const votes=uploadReviews.get(item)?.votes||{}
 return (section?.options||[]).filter(m=>!votes[m.tag]&&draftGroup[groupTag(m.tag)]===key)
  .map(m=>[key,m.tag,'Danbooru · '+m.posts.length+' of '+section.neighbors+' matches · '+Math.round(m.similarity*100)+'% similarity',m.suggest,m.posts])
}
function renderDanEvidence(item,view){
 $('compareLooks').disabled=!$('useLearning').checked
 const comparison=view===0&&comparisonFor(item)
 const host=$('danRows')
 host.replaceChildren()
 $('danEvidence').hidden=!comparison
 if(!comparison)return
 $('danSummary').textContent='Danbooru comparison · '+comparison.examples+' labeled examples'
 for(const [group,key] of Object.entries(draftGroup)){
  const section=document.createElement('div'),heading=document.createElement('strong')
  heading.textContent=group
  section.append(heading)
  const options=danOptions(item,key)
  if(!options.length)section.append(' · No additional close matches')
  for(const [,tag,source,suggest,posts] of options){
   const button=document.createElement('button'),note=document.createElement('small')
   button.textContent='+ '+spelling(tag)
   button.disabled=val(key).split(',').map(canon).includes(tag)
   button.onclick=()=>{
    if(selectedRef()!==item||$('scanView').selectedIndex!==0)return
    addReviewedTag(tag)
    button.disabled=true
   }
   note.textContent=source+' · '+(suggest?'Agreement':'Review only')+' · Posts '+posts.map(id=>'#'+id).join(', ')
   section.append(button,note)
  }
  host.append(section)
 }
}
function lookOptions(group,key,scores,item){
 const floor=num(key+'Floor')/100
 const ranked=Object.entries(scores).filter(([t,p])=>groupTag(t)===group&&p>=floor)
  .sort((a,b)=>b[1]-a[1]).map(([t,p])=>[key,t,p.toFixed(2)+($('useLearning').checked&&corrections.has(item)?' calibrated':' raw')])
 const review=$('useLearning').checked?uploadReviews.get(item):null
 const votes=review?.votes||{}
 const confirmed=Object.keys(votes).filter(t=>votes[t]===1&&groupTag(t)===group).map(t=>[key,t,'confirmed on this image'])
 const similar=(review?.memory||[]).filter(m=>groupTag(m.tag)===group&&!votes[m.tag])
  .map(m=>[key,m.tag,m.examples+' similar examples · '+Math.round(m.similarity*100)+'% similarity',m.examples>=2])
 return [...confirmed,...similar.filter(o=>o[3]),...danOptions(item,key),...ranked,...similar.filter(o=>!o[3]),...visualSuggestions(item).filter(h=>h[0]===key)]
  .filter(([,t])=>votes[t]!==-1)
}
function measuredText(item,key){
 if(tagMode())return ''
 const v=item.visualFeatures,box=regionBoxes(item,'face')[0]
 if(key==='tagFraming'){
  if(box?.[3]>.04)return 'face filling about '+Math.round(box[3]*100)+'% of the image height'
  return item.imageRatio?item.imageRatio>1.1?'horizontal composition':item.imageRatio<.9?'vertical composition':'square composition':''
 }
 if(!v||v.contrast<.035)return ''
 if(key==='tagLighting'){
  if(v.rim<-.12)return 'bright center with darker edges'
  if(v.rim>.12)return 'brighter edges around a darker center'
  if(v.dark<.03&&v.contrast<.2)return 'soft, low-contrast lighting'
  if(v.dark>.28)return 'deep shadows'
 }
 if(key==='tagStyle'){
  const palette=v.warmth>.075?'warm palette':v.warmth<-.075?'cool palette':''
  const detail=v.edges>.12?'dense fine detail':v.contrast<.16?'soft tonal transitions':''
  return [palette,detail].filter(Boolean).join(', ')
 }
 return ''
}
const estimatedFields=new Map()
function clearEstimates(){
 for(const [id,text] of estimatedFields)if(val(id)===text)$(id).value=''
 estimatedFields.clear()
 $('lookNote').textContent=''
}
async function fillLook(item){
 if(!item||item!==selectedRef()||$('scanView').selectedIndex!==0||!scans.get(item)?.full)return
 const scores=$('useLearning').checked&&corrections.has(item)?corrections.get(item):scans.get(item).full
 if(!val('tagFraming').trim()&&!lookOptions('Framing','tagFraming',scores,item).some(o=>o[3]!==false)&&item.file){
  try{await autoRegions(item)}catch{ /* Optional detector. Keep the tagger draft usable. */ }
  if(item!==selectedRef()||$('scanView').selectedIndex!==0||scanning)return
 }
 const added=[],empty=[]
 for(const [group,key] of Object.entries(draftGroup)){
  if(val(key).trim())continue
  const best=lookOptions(group,key,scores,item).find(option=>option[3]!==false)
  const text=best?spelling(best[1]):measuredText(item,key)
  if(!text){empty.push(group);continue}
  $(key).value=text
  estimatedFields.set(key,text)
  added.push(group+' · '+text+' ('+(best?.[2]||'image measurement')+')')
 }
 $('lookNote').textContent=[added.length?'Review estimates · '+added.join(' · '):'',empty.length?'Insufficient evidence for '+empty.join(', ')+'. Try a lower field minimum or mark the face.':'',!added.length&&!empty.length?'All visual fields already have text.':''].filter(Boolean).join(' ')
 if(added.length)$('saveTags').disabled=$('useDraftTags').disabled=false
 draftSuggestions([scores],item,0)
}
bind('teachLook',()=>{
 $('tagReview').open=true
 $('visualVotes').checked=true
 $('voteFilter').value=''
 $('votedOnly').checked=false
 reviewLimit=20
 renderReviews()
 $('tagReview').scrollIntoView({block:'start'})
})
bind('fillLook',()=>fillLook(selectedRef()))
bind('useLook',()=>{
 const text=Object.fromEntries(Object.entries(imagePrompts().text).filter(([k,v])=>k!=='scene'&&v.trim()))
 if(!Object.keys(text).length){$('lookNote').textContent='Fill or enter at least one visual field first.';return}
 if(text.framing)text.frame='Custom'
 if(text.lighting)text.light='Custom'
 apply(text);switchWorkspace('generate');$(Object.keys(text)[0]).focus()
})
function draftSuggestions(sets,item,view){
 const host=$('fieldSuggestions')
 host.replaceChildren()
 renderDanEvidence(item,view)
 const single=view===0&&sets.length===1
 $('fillLook').disabled=!single||scanning
 $('draftExtras').hidden=!single
 if(!single)return
 for(const [group,key] of Object.entries(draftGroup)){
  const row=document.createElement('div'),label=document.createElement('small')
  label.textContent=group+' · '
  row.append(label)
  const used=new Set(val(key).split(',').map(canon))
  for(const [,t,source] of lookOptions(group,key,sets[0],item)){
   if(used.has(t))continue
   used.add(t)
   const b=document.createElement('button')
   b.textContent='+ '+spelling(t)+' · '+source
   b.onclick=()=>{
    if(!val(key).split(',').map(canon).includes(t))$(key).value=[val(key).trim(),spelling(t)].filter(Boolean).join(', ')
    $('saveTags').disabled=$('useDraftTags').disabled=false
    $(key).dispatchEvent(new Event('input',{bubbles:true}))
    b.disabled=true
   }
   row.append(b)
   if(row.childElementCount>=6)break
  }
  if(row.childElementCount===1)label.textContent+='No additional suggestions'
  host.append(row)
 }
}
function regionKey(item){
 const i=$('region').selectedIndex
 return i&&item?.boxes?.[i]?i+'-'+JSON.stringify(item.boxes[i]):''
}
let lastTagDraft='',draftOwner=null
function imagePrompts(){
 const scene=[$('includeNames').checked?val('characterTags'):'',$('includeNames').checked?val('seriesTags'):'',val('tagSubject')].filter(Boolean).join(', ')
 return {format:'studio-image-prompts-1',text:{scene,framing:val('tagFraming'),lighting:val('tagLighting'),style:val('tagStyle')}}
}
function previewTags(force=false){
 const tags=chosen.size?[...chosen]:shown.map(r=>r.tag)
 const signature=JSON.stringify([$('reference').selectedIndex,currentView,tags,val('tagFormat')])
 if(signature===lastTagDraft&&draftOwner===selectedRef()&&!force)return
 draftOwner=selectedRef()
 lastTagDraft=signature
 $('characterTags').value=$('scanView').selectedIndex!==2&&selectedRef()?.identity?spelling(selectedRef().identity):'';$('seriesTags').value=''
 $('includeNames').checked=false
 fillTagDraft(tags)
}
function fillTagDraft(tags){
 clearEstimates()
 const fields={tagSubject:[],tagFraming:[],tagLighting:[],tagStyle:[]}
 for(const t of tags){
  const field=draftGroup[groupTag(t)]||'tagSubject'
  if(field!=='tagSubject'&&!chosen.size&&$('scanView').selectedIndex===0&&$('useLearning').checked&&uploadReviews.get(selectedRef())?.votes[t]===-1)continue
  fields[field].push(spelling(t))
 }
 for(const [k,list] of Object.entries(fields))$(k).value=list.join(', ')
 $('saveTags').disabled=$('useDraftTags').disabled=!tags.length
 $('tagDraftInfo').textContent=tags.length?(tags.length+(chosen.size?' selected':' visible')+' tags · Changing the selection refreshes these fields.'):'Analyze a reference or lower the cutoff first.'
}
function importImageTags(data){
 function tags(k){
  const values=data?.[k]??[]
  if(!Array.isArray(values)||values.length>5000||values.some(t=>typeof t!=='string'||t.length>100000))throw Error('Expected Image2Prompt tag arrays.')
  const split=[...new Set(values.flatMap(t=>t.split(',')).map(canon).filter(Boolean))]
  if(split.length>5000)throw Error('Too many tags.')
  return split
 }
 const general=tags('general_tags'),characters=tags('character_tags'),series=tags('copyright_tags')
 if(!general.length)throw Error('Choose Image2Prompt JSON containing general_tags.')
 fillTagDraft(general)
 $('draftExtras').hidden=true
 $('characterTags').value=characters.map(spelling).join(', ')
 $('seriesTags').value=series.map(spelling).join(', ')
 $('includeNames').checked=false
 $('tagDraftInfo').textContent='Imported '+general.length+' general tags. Names are excluded unless enabled.'
}
const secondOpinions=new WeakMap()
let promptBusy=false
async function promptStatus(){
 if(promptBusy)return
 try{
  const state=await api('promptStatus')
  if(promptBusy)return
  $('promptInstall').hidden=!!state.ready
  $('promptLocal').disabled=!state.ready||state.busy
  $('promptNotice').textContent=state.busy?'Image2Prompt is running in another window.':state.ready?'Ready · select a reference to analyze locally.':'Install once or import existing JSON below.'
 }catch(e){$('promptNotice').textContent=e.message}
}
function showOpinion(){
 const ref=selectedRef(),data=secondOpinions.get(ref),box=$('promptChoices')
 box.replaceChildren()
 $('promptCompare').hidden=!data
 if(!data)return
 const groups={tagFraming:'Framing',tagLighting:'Lighting',tagStyle:'Rendering',tagSubject:'Subject',characterTags:'Character',seriesTags:'Series'}
 const seen=new Set(Object.keys(groups).flatMap(k=>val(k).split(',').map(canon)))
 const items=[...new Set(data.general_tags.map(canon))].map(t=>[draftGroup[groupTag(t)]||'tagSubject',t])
 for(const [field,key] of [['character_tags','characterTags'],['copyright_tags','seriesTags']]){
  for(const t of new Set(data[field].map(canon)))items.push([key,t])
 }
 const shared=items.filter(([,t])=>seen.has(t))
 $('promptShared').textContent=ref.name+' · '+shared.length+' already in draft · '+(items.length-shared.length)+' additional suggestions'
 for(const [k,title] of Object.entries(groups)){
  const list=items.filter(([key,t])=>k===key&&!seen.has(t))
  if(!list.length)continue
  const h=document.createElement('h4');h.textContent=title;box.append(h)
  for(const [,tag] of list){
   const b=document.createElement('button')
   b.textContent='+ '+spelling(tag)
   b.onclick=()=>{
    if(ref!==selectedRef())return
    if(!val(k).split(',').map(canon).includes(tag))$(k).value=[val(k).trim(),spelling(tag)].filter(Boolean).join(', ')
    if(k==='characterTags'||k==='seriesTags')$('includeNames').checked=false
    $(k).dispatchEvent(new Event('input',{bubbles:true}))
    $('saveTags').disabled=$('useDraftTags').disabled=!['tagSubject','tagFraming','tagLighting','tagStyle'].some(id=>val(id).trim())
    $('imageDraft').open=true
    $('tagDraftInfo').textContent='Added Image2Prompt suggestions. Review before using. Refresh draft replaces edits.'
    showOpinion()
   }
   box.append(b)
  }
 }
}
async function runOpinion(setup=false){
 if(promptBusy)return
 const ref=selectedRef(),msg=$('promptNotice')
 if(setup&&!confirm('Install damoncao/Anime_Image2Prompt locally? The model is 4.43 GB plus dependencies. Allow extra free space and leave Studio open.'))return
 if(!setup&&!ref?.file){msg.textContent='Choose a reference with an original image first.';return}
 promptBusy=true
 $('promptInstall').disabled=$('promptLocal').disabled=true
 $('promptCancel').hidden=false
 const start=Date.now()
 const progress=()=>msg.textContent=(setup?'Installing model and dependencies…':'Analyzing '+ref.name+' locally…')+' '+Math.floor((Date.now()-start)/1000)+' s'
 progress()
 const timer=setInterval(progress,1000)
 try{
  if(setup){
   await api('promptSetup')
   $('promptInstall').hidden=true
   msg.textContent='Installation complete. Choose a reference.'
  }else{
   const url=URL.createObjectURL(ref.file)
   let image
   try{
    const im=await getImage(url),canvas=document.createElement('canvas')
    const k=Math.min(1,896/Math.max(im.naturalWidth,im.naturalHeight))
    canvas.width=Math.max(1,Math.round(im.naturalWidth*k));canvas.height=Math.max(1,Math.round(im.naturalHeight*k))
    const ctx=canvas.getContext('2d');ctx.fillStyle='white';ctx.fillRect(0,0,canvas.width,canvas.height);ctx.drawImage(im,0,0,canvas.width,canvas.height)
    image=canvas.toDataURL('image/jpeg',.91).split(',')[1]
    if(image.length>1000000)image=canvas.toDataURL('image/jpeg',.78).split(',')[1]
   }finally{URL.revokeObjectURL(url)}
   const result=await api('promptAnalyze',{image})
   secondOpinions.set(ref,result)
   msg.textContent='Finished '+ref.name+' in '+Math.round((Date.now()-start)/1000)+' seconds. '+(selectedRef()===ref?'Select suggestions below.':'Select that reference to review.')
   showOpinion()
  }
 }catch(e){msg.textContent=e.message}
 finally{
  clearInterval(timer);promptBusy=false
  $('promptCancel').hidden=true;$('promptInstall').disabled=false
  $('promptLocal').disabled=!$('promptInstall').hidden
 }
}
$('promptPanel').ontoggle=()=>{if($('promptPanel').open){showOpinion();promptStatus()}}
$('promptInstall').onclick=()=>runOpinion(true)
$('promptLocal').onclick=()=>runOpinion()
$('promptCancel').onclick=()=>api('promptStop').catch(e=>$('promptNotice').textContent=e.message)
$('promptDownload').onclick=()=>{
 const data=secondOpinions.get(selectedRef())
 if(data)save('Image2Prompt.json',Object.fromEntries(Object.entries(data).map(([k,values])=>[k,values.length?[values.join(',')]:[]])))
}
bind('externalTags',()=>$('externalTagsFile').click())
loadFile('externalTagsFile',importImageTags)
$('reviewTags').onclick=()=>{previewTags(true);renderScan()}
bind('saveTags',()=>save('image-prompts.json',imagePrompts()))
bind('useDraftTags',()=>{importPrompts(imagePrompts());switchWorkspace('generate');$('scene').focus()})
function renderNames(){
 const r=selectedRef(),v=$('scanView').selectedIndex,key=v===1?regionKey(r):'full'
 const scores=v===2?null:r?.characterScores?.[key]
 const cut=num('nameCut')/100,box=$('nameChoices')
 $('nameCutText').textContent=cut.toFixed(2);box.replaceChildren()
 const matches=Object.entries(scores||{}).filter(([,score])=>score>=cut).slice(0,3)
 const local=v===0?(r?.localMatches||[]).filter(m=>m.score>=cut):[]
 $('nameSummary').textContent='Possible characters · '+(v===2?'select one image':r?.identity||(matches.length+local.length))
 const status=$('nameStatus')
 status.textContent=v===2?'Choose one image to review names.':!scores?'Analyze this view to check for names.':r.rejected?.[key]?'Suggestions dismissed for this view.':matches.length?'Check the image before accepting.':'No match above the cutoff.'
 const button=(label,fn)=>{const b=document.createElement('button');b.textContent=label;b.onclick=fn;box.append(b)}
 if(!r||v===2)return
 if(v===0&&r.localMatches?.length&&!local.length)status.textContent+=' Best local similarity '+r.localMatches[0].score.toFixed(3)+' falls below the cutoff.'
 if(r.rejected?.[key])button('Show again',()=>{delete r.rejected[key];renderNames()})
 else if(matches.length||local.length){
  if(local.length)status.textContent='Local profile similarity · Check the image before accepting.'
  for(const m of local)button('Local · '+m.name+' · '+m.look+' · '+m.score.toFixed(3),()=>{
   r.identity=m.name;$('characterTags').value=spelling(m.name);$('includeNames').checked=false
   $('imageDraft').open=true;renderNames()
  })
  for(const [name,score] of matches)button(name+' · '+score.toFixed(2),()=>{
   r.identity=name;$('characterTags').value=spelling(name);$('includeNames').checked=false
   $('imageDraft').open=true;renderNames()
  })
  button('None of these',()=>{(r.rejected??={})[key]=true;renderNames()})
 }
 if(r.identity)button('Clear confirmed name',()=>{delete r.identity;$('characterTags').value='';$('includeNames').checked=false;renderNames()})
}
$('nameCut').oninput=renderNames
const uploadReviews=new WeakMap()
let reviewLimit=20
$('missingTag').oninput=()=>{
 const list=$('missingChoices'),q=canon(val('missingTag'))
 list.replaceChildren()
 if(q.length<2)return
 for(const t of candidates(q)){
  if(t.startsWith(q)&&list.children.length<12)list.append(new Option(t,t))
  if(list.children.length>=12)break
 }
}
$('missingTag').onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();$('learnMissing').click()}}
bind('learnMissing',async()=>{
 const tag=canon(val('missingTag')),ref=selectedRef()
 if(!tag){$('voteNotice').textContent='Type a missing tag first.';return}
 await saveReview(ref,tag,1,true)
})
async function saveReview(ref,tag,vote,missing=false){
 const review=uploadReviews.get(ref)
 if(!review||review.busy||selectedRef()!==ref||$('scanView').selectedIndex!==0)return
 review.busy=true;renderReviews()
 try{
  const result=await api('reviewUpload',{digest:review.digest,tag,vote,missing})
  for(const r of refs){
   const record=uploadReviews.get(r)
   if(record?.digest!==review.digest)continue
   if(vote)record.votes[tag]=vote
   else delete record.votes[tag]
  }
  if(selectedRef()!==ref)return
  if(missing&&vote===1){
   if(!draftGroup[groupTag(tag)])$('visualVotes').checked=false
   $('missingTag').value='';$('voteFilter').value=tag;$('votedOnly').checked=true
  }
  $('voteNotice').textContent=tag+' · '+(vote===1?'Saved as correct':vote===-1?'Saved as incorrect':'Vote removed')+' · '+result.count+' reviewed images for this tag. '+(result.paused?'Score correction paused.':'Analyze again to refresh suggestions.')
 }catch(e){if(selectedRef()===ref)$('voteNotice').textContent=e.message}
 finally{
  review.busy=false;renderReviews()
  if(selectedRef()===ref&&$('scanView').selectedIndex===0){
   const scores=($('useLearning').checked&&corrections.get(ref))||scans.get(ref)?.full
   if(scores)draftSuggestions([scores],ref,0)
  }
 }
}
function addReviewedTag(tag){
 const field=draftGroup[groupTag(tag)]||'tagSubject'
 if(!val(field).split(',').map(canon).includes(tag))$(field).value=[val(field).trim(),spelling(tag)].filter(Boolean).join(', ')
 $(field).dispatchEvent(new Event('input',{bubbles:true}))
 $('saveTags').disabled=$('useDraftTags').disabled=false
 $('imageDraft').open=true;$('voteNotice').textContent='Added '+tag+' to the draft.'
}
function renderReviews(){
 const ref=selectedRef(),review=uploadReviews.get(ref),box=$('voteList')
 box.replaceChildren()
 const hints=$('memoryHints');hints.replaceChildren()
 $('learnMissing').disabled=!review||review.busy||$('scanView').selectedIndex!==0
 const nearby=$('useLearning').checked?(review?.memory||[]).filter(r=>!Object.hasOwn(review.votes,r.tag)):[]
 $('voteCount').textContent=review?'· '+Object.keys(review.votes).length+' reviewed'+(nearby.length?' · '+nearby.length+' suggestions':''):''
 if(!$('tagReview').open)return
 if(!review||$('scanView').selectedIndex!==0){
  box.textContent='Choose Analyze reference to review a full image.'
  return
 }
 const scores=($('useLearning').checked&&corrections.get(ref))||scans.get(ref).full
 const filter=canon(val('voteFilter'))
 const visualOnly=$('visualVotes').checked
 const examples=nearby.filter(m=>!visualOnly||draftGroup[groupTag(m.tag)])
 if(examples.length){
  const h=document.createElement('h4');h.textContent='Similar examples · review before using';hints.append(h)
  for(const m of examples){
   const row=document.createElement('div');row.className='row'
   const label=document.createElement('span');label.textContent=m.tag+' · '+m.examples+' similar · '+Math.round(m.similarity*100)+'% similarity'
   row.append(label)
   for(const [title,value] of [['Confirm',1],['Reject',-1]]){
    const b=document.createElement('button');b.textContent=title;b.disabled=review.busy
    b.onclick=()=>saveReview(ref,m.tag,value,true);row.append(b)
   }
   hints.append(row)
  }
 }
 const danTags=visualOnly?Object.values(comparisonFor(ref)?.groups||{}).flatMap(g=>g.options.map(m=>m.tag)):[]
 const estimates=visualOnly?visualSuggestions(ref).map(h=>h[1]):[]
 const rows=[...new Set([...Object.keys(scores),...Object.keys(review.votes),...estimates,...danTags])]
  .filter(tag=>!visualOnly||draftGroup[groupTag(tag)])
  .filter(tag=>tag.includes(filter)&&(!$('votedOnly').checked||Object.hasOwn(review.votes,tag)))
  .map(tag=>[tag,scores[tag]]).sort((a,b)=>(b[1]??2)-(a[1]??2))
 if(!rows.length)box.textContent='No matching predictions.'
 for(const [tag,p] of rows.slice(0,reviewLimit)){
  const row=document.createElement('div'),label=document.createElement('span')
  row.className='row';label.style.flex='1';label.style.overflowWrap='anywhere'
  label.textContent=tag+' · '+(p==null?danTags.includes(tag)?'Danbooru example':estimates.includes(tag)?'Image estimate':'Added manually':p.toFixed(2));row.append(label)
  if(review.votes[tag]===1){
   const add=document.createElement('button');add.textContent='+ Draft';add.onclick=()=>addReviewedTag(tag);row.append(add)
  }
  for(const [title,vote] of [['Correct',1],['Incorrect',-1],['Undo',0]]){
   const b=document.createElement('button')
   b.textContent=title;b.setAttribute('aria-label',title+' '+tag)
   if(vote)b.setAttribute('aria-pressed',String(review.votes[tag]===vote))
   b.disabled=review.busy||vote===(review.votes[tag]||0)
   b.onclick=()=>saveReview(ref,tag,vote,p==null&&vote!==0)
   row.append(b)
  }
  box.append(row)
 }
 if(rows.length>reviewLimit){
  const b=document.createElement('button');b.textContent='Show more ('+(rows.length-reviewLimit)+')'
  b.onclick=()=>{reviewLimit+=20;renderReviews()};box.append(b)
 }
}
$('tagReview').ontoggle=renderReviews
for(const id of ['voteFilter','votedOnly','visualVotes'])$(id).oninput=()=>{reviewLimit=20;renderReviews()}
function renderScan(reset=false){
 renderNames()
 const item=selectedRef(),view=$('scanView').selectedIndex,cut=num('cut')/100
 const key=view===1?regionKey(item):'full'
 const sets=(view===2?groupRefs():[item]).map(r=>key==='full'&&$('useLearning').checked&&corrections.has(r)?corrections.get(r):scans.get(r)?.[key]).filter(Boolean)
 const id=view+':'+key
 if(previousRef!==item||id!==currentView||reset===true){
  if(previousRef!==item)$('truth').value=item?.answer?.join(', ')||''
  $('voteNotice').textContent='';reviewLimit=20
  $('voteFilter').value=$('missingTag').value='';$('votedOnly').checked=false
  chosen.clear();previousRef=item;currentView=id
 }
 $('cutValue').textContent=cut.toFixed(2)
 const totals=new Map()
 for(const s of sets)for(const [t,p] of Object.entries(s)){
  if(p<cut)continue
  const row=totals.get(t)||{tag:t,count:0,sum:0}
  row.count++;row.sum+=p;totals.set(t,row)
 }
 for(const t of chosen)if(!totals.has(t))chosen.delete(t)
 shown=[...totals.values()].filter(x=>x.tag.includes(canon(val('tagFilter')))).sort((a,b)=>b.count-a.count||b.sum-a.sum)
 previewTags()
 draftSuggestions(sets,item,view)
 renderReviews()
 if($('promptPanel').open)showOpinion()
 $('scanInfo').textContent=(view===2?sets.length+' of '+groupRefs().length+' full images · frequency':(item?.name||'No reference')+' · '+(view===1?val('region')+' crop':'full image'))+' · '+(sets.length?shown.length+' visible · '+chosen.size+' selected':'No analysis for this view')
 if(view===0&&item?.visualFeatures)$('scanInfo').textContent+=' · Full image + detail · '+Math.round(item.visualFeatures.dark*100)+'% dark pixels'
 const list=$('predictions');list.replaceChildren()
 for(const group of ['Face & eyes','Hair','Framing','Lighting & effects','Rendering','Setting','Subject & other']){
  const rows=shown.filter(r=>groupTag(r.tag)===group)
  if(!rows.length)continue
  const heading=document.createElement('h4');heading.textContent=group;list.append(heading)
  for(const r of rows){
   const b=document.createElement('button');b.textContent=r.tag+' · '+(view===2?r.count+'/'+sets.length:r.sum.toFixed(2))
   b.setAttribute('aria-pressed',String(chosen.has(r.tag)))
   b.title=knownTags.has(r.tag)?'Also in the autocomplete dictionary':'WD vocabulary only'
   b.onclick=()=>{chosen.has(r.tag)?chosen.delete(r.tag):chosen.add(r.tag);renderScan()}
   list.append(b)
  }
 }
 $('truth').disabled=$('compareTruth').disabled=!scans.get(item)?.full||view!==0
 comparePost(false)
}
async function analyzeItem(r,crop,identify=false){
 const key=crop?regionKey(r):'full'
 if(!r?.file)throw Error('Add an original image in References first.')
 if(!key)throw Error('Select a region and draw a box on the reference first.')
 const saved=scans.get(r)||{}
 if(saved[key]&&!identify)return
 const box=crop?r.boxes[$('region').selectedIndex]:[0,0,1,1]
 const url=URL.createObjectURL(r.file)
 try{
  const im=await getImage(url),c=document.createElement('canvas');c.width=c.height=448
  const ctx=c.getContext('2d'),[x,y,w,h]=box,W=w*im.naturalWidth,H=h*im.naturalHeight,k=448/Math.max(W,H)
  ctx.fillStyle='#fff';ctx.fillRect(0,0,448,448);ctx.imageSmoothingQuality='high'
  ctx.drawImage(im,x*im.naturalWidth,y*im.naturalHeight,W,H,(448-W*k)/2,(448-H*k)/2,W*k,H*k)
  if(!crop&&W>0&&H>0)r.imageRatio=W/H
  const pixels=ctx.getImageData(0,0,448,448).data
  let str=''
  for(let i=0;i<pixels.length;i+=8192)str+=String.fromCharCode(...pixels.subarray(i,i+8192))
  const compareLooks=!crop&&identify&&$('compareLooks').checked&&$('useLearning').checked
  let sourceDigest=''
  if(compareLooks&&crypto.subtle&&r.file.arrayBuffer){
   const bytes=await crypto.subtle.digest('SHA-256',await r.file.arrayBuffer())
   sourceDigest=Array.from(new Uint8Array(bytes),n=>n.toString(16).padStart(2,'0')).join('')
  }
  const pair=await api(crop?'analyze':'calibrated',{pixels:btoa(str),characters:true,compareLooks,sourceDigest})
  if(!crop){
   if(pair.danLooks)danComparisons.set(r,pair.danLooks)
   else danComparisons.delete(r)
  }
  if(!crop&&pair.uploadDigest)uploadReviews.set(r,{digest:pair.uploadDigest,votes:pair.feedback||{},memory:pair.memory||[],busy:false})
  saved[key]=pair.raw||pair
  ;(r.characterScores??={})[key]=pair.characters||{}
  if(!crop){corrections.set(r,pair.scores||saved[key]);r.localMatches=pair.learned||[];r.visualFeatures=pair.visualFeatures}
  scans.set(r,saved)
 }finally{URL.revokeObjectURL(url)}
}
function generateSignature(){
 return JSON.stringify([workspaceID,...['scene','style','lighting','framing','frame','light'].map(val)])
}
function transferScan(ref,signature){
 if(!signature||!$('autoGenerateTags').checked)return
 if(ref!==selectedRef()||$('scanView').selectedIndex!==0||signature!==generateSignature()){
  $('scanMsg').textContent+=' · Generate unchanged because your selection or settings changed.'
  return
 }
 const text=Object.fromEntries(Object.entries(imagePrompts().text).filter(([,v])=>v.trim()))
 if(!Object.keys(text).length){$('scanMsg').textContent+=' · No tags to send.';return}
 if(text.framing)text.frame='Custom'
 if(text.lighting)text.light='Custom'
 apply(text)
 $('scanMsg').textContent+=' · Sent to Generate. Undo settings to revert.'
}
async function scan(view){
 if(scanning)return
 const jobs=view===2?refs.filter(r=>r.file):[selectedRef()]
 if(!jobs.length||!jobs[0]?.file)throw Error('Add original images first.')
 if(view===0)clearEstimates()
 const signature=view===0&&$('autoGenerateTags').checked?generateSignature():null
 scanning=true;cancelScan=false;$('stopScan').disabled=false
 $('scanView').selectedIndex=view;renderScan(true)
 let done=0
 try{
  for(const r of jobs){
   if(cancelScan)break
   $('scanMsg').textContent='Analyzing '+(done+1)+' of '+jobs.length+' · '+r.name
   await analyzeItem(r,view===1,true);done++
  }
  $('scanMsg').textContent=(cancelScan?'Stopped · ':'Complete · ')+done+' of '+jobs.length+' checked'
 }catch(e){$('scanMsg').textContent=e.message}
 finally{scanning=false;$('stopScan').disabled=true;renderScan()}
 if(done===1&&!cancelScan){
  transferScan(jobs[0],signature)
  if(view===0&&$('autoLook').checked&&jobs[0]===selectedRef()){
   await fillLook(jobs[0])
   if(jobs[0]===selectedRef()&&$('lookNote').textContent.startsWith('Review estimates'))$('scanMsg').textContent+=' · Review visual estimates in Prompts from this image.'
  }
 }
}
for(const [i,k] of ['scanOne','scanCrop','scanSet'].entries())bind(k,()=>scan(i))
bind('stopScan',()=>{cancelScan=true})
for(const [id,value] of [['highOnly',85],['normalCut',35]])bind(id,()=>{$('cut').value=value;$('cut').dispatchEvent(new Event('input',{bubbles:true}))})
for(const id of ['scanView','cut','tagFilter','useLearning','compareLooks','tagFramingFloor','tagLightingFloor','tagStyleFloor'])$(id).addEventListener('input',()=>renderScan())
bind('selectShown',()=>{shown.forEach(r=>chosen.add(r.tag));renderScan()})
bind('clearChosen',()=>{chosen.clear();renderScan()})
function selectedTags(){if(!chosen.size)throw Error('Select tags first.');return [...chosen].map(spelling)}
bind('copyChosen',()=>navigator.clipboard.writeText(selectedTags().join(', ')))
bind('applyChosen',()=>{
 const id=val('scanTarget'),el=$(id),old=el.value.trim().replace(/,+$/,'')
 const existing=new Set(old.split(',').map(canon)),tags=selectedTags().filter(t=>!existing.has(canon(t)))
 if(!tags.length)return
 undo=snapshot();el.value=[old,...tags].filter(Boolean).join(', ')
 if(id==='lighting')$('light').value='Custom'
 if(id==='framing')$('frame').value='Custom'
 update();$('scanMsg').textContent='Added '+tags.length+' tags · Undo settings to revert'
})
bind('exportScan',()=>{
 const images=refs.filter(r=>scans.has(r)).map(r=>({name:r.name,scores:scans.get(r),adjusted:corrections.get(r)}))
 if(!images.length)throw Error('Analyze an image first.')
 save('wd-analysis.json',{model:'wd-vit-tagger-v3',scoreFloor:0.05,cutoff:num('cut')/100,images,selected:[...chosen]})
})
function comparePost(warn){
 reliability()
 const box=$('comparison');box.replaceChildren()
 if($('truth').disabled)return
 const item=selectedRef()
 if(warn){
  let raw=val('truth').trim()
  if(raw.startsWith('{')){
   const post=JSON.parse(raw)
   raw=[post.tag_string_general||'',...(post.tag_string_meta||'').split(/\s+/).filter(t=>visualLabels.has(t))].join(' ').trim()
  }
  if(typeof raw!=='string'||!raw.trim())throw Error('Paste general tags or JSON with tag_string_general.')
  item.answer=[...new Set(raw.split(/[,\s]+/).filter(Boolean).map(canon))]
 }
 if(!item?.answer)return
 if(warn)reliability()
 const pred=($('useLearning').checked&&corrections.get(item))||scans.get(item).full,truth=item.answer.filter(t=>vocabulary.has(t)),unknown=item.answer.filter(t=>!vocabulary.has(t))
 const predicted=Object.keys(pred).filter(t=>pred[t]>=num('cut')/100)
 const matches=truth.filter(t=>predicted.includes(t)),miss=truth.filter(t=>!predicted.includes(t)),extra=predicted.filter(t=>!truth.includes(t))
 const ratio=n=>n?(100*matches.length/n).toFixed(1)+'%':'—'
 const line=document.createElement('p');line.textContent='Precision '+ratio(predicted.length)+' · Recall '+ratio(truth.length)+' · F1 '+ratio((truth.length+predicted.length)/2);box.append(line)
 for(const [label,tags] of [['Matched',matches],['Missed',miss],['Extra predictions',extra],['Outside vocabulary · excluded',unknown]]){
  const p=document.createElement('p');p.textContent=label+' ('+tags.length+')  '+tags.join(', ');box.append(p)
 }
 const hint=document.createElement('small');hint.textContent='Cutoff changes update these scores. Missing labels can make valid predictions count as extras. This checks agreement with your labels, not style accuracy or training progress.';box.append(hint)
}
bind('compareTruth',()=>comparePost(true))
$('truth').oninput=()=>{if(selectedRef())delete selectedRef().answer;$('comparison').replaceChildren();reliability()}
