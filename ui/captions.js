// Review only the current training target. Export still uses the editable caption.
const captionTags=text=>text.split(',').map(canon).filter(Boolean)
const exclusiveTags=[
 ['indoors','outdoors'],['day','night'],['open_mouth','closed_mouth'],
 ['closed_eyes','one_eye_closed','open_eyes'],['standing','sitting','lying'],
 ['long_hair','short_hair'],['monochrome','colorful'],['full_body','portrait','upper_body'],
 ['from_front','from_behind'],['solo','multiple_girls'],['solo','multiple_boys'],['solo','group']
]
function captionStats(){
 const counts=new Map()
 let n=0
 for(const ref of refs){
  const row=projectItems.get(ref)
  if(!row?.caption?.trim()||row.role==='holdout')continue
  n++
  for(const tag of new Set(captionTags(row.caption)))counts.set(tag,(counts.get(tag)||0)+1)
 }
 return {counts,n}
}
function captionFlags(ref,stats){
 const item=projectItems.get(ref)||{},tags=captionTags(item.caption||''),unique=new Set(tags)
 const scores=$('useLearning').checked&&corrections.has(ref)?corrections.get(ref):scans.get(ref)?.full
 const cutoff=num('captionFloor')/100
 const single=unique.has('solo')&&!unique.has('heterochromia')&&!unique.has('multicolored_eyes')
 const rows=[]
 for(const tag of unique){
  const score=scores?.[tag],reasons=[]
  const duplicate=tags.indexOf(tag)!==tags.lastIndexOf(tag)
  const conflict=exclusiveTags.some(group=>group.includes(tag)&&group.some(t=>t!==tag&&unique.has(t)))||
    (single&&/^(blue|brown|black|red|green|purple|pink|yellow|grey|orange)_eyes$/.test(tag)&&
      [...unique].filter(t=>/^(blue|brown|black|red|green|purple|pink|yellow|grey|orange)_eyes$/.test(t)).length>1)
  const repeat=item.role!=='holdout'&&stats.n>=3&&(stats.counts.get(tag)||0)>=stats.n*.8
  if(conflict)reasons.push('Possible conflict')
  if(duplicate)reasons.push('Repeated in caption')
  if(Number.isFinite(score)&&score<cutoff)reasons.push('Below review threshold')
  if(repeat)reasons.push('Recurring in '+stats.counts.get(tag)+' of '+stats.n+' drafts and training captions')
  const accepted=item.approved?.includes(tag)
  rows.push({tag,score,reasons,accepted,flag:!accepted&&!!reasons.length,
   label:accepted?'Approved':conflict?'Conflict':duplicate||reasons.some(t=>t.startsWith('Below'))?'Review':repeat?'Recurring':Number.isFinite(score)?'Confident':'Unscored'})
 }
 return rows.sort((a,b)=>Number(b.flag)-Number(a.flag))
}
let captionBusy=false,captionRef=null,captionMap=null
function showCaptionReview(){
 const ref=selectedRef(),list=$('captionList')
 if(captionRef!==ref||captionMap!==projectItems){
  captionRef=ref;captionMap=projectItems;$('captionNotice').textContent=''
 }
 list.replaceChildren()
 if(!$('captionReview').open)return
 if(!ref?.file){$('captionStatus').textContent='Choose an original file first.';return}
 const rows=captionFlags(ref,captionStats())
 $('captionStatus').textContent=rows.length?rows.filter(x=>x.flag).length+' flagged · '+rows.length+' tags · '+trainingTarget:'Draft or enter a caption first.'
 for(const row of rows){
  if($('flagsOnly').checked&&!row.flag)continue
  const line=document.createElement('div'),description=document.createElement('span')
  line.className='row'
  description.style.flex='1'
  description.textContent=[row.tag,row.label,Number.isFinite(row.score)?Math.round(row.score*100)+'%':'',...row.reasons].filter(Boolean).join(' · ')
  line.append(description)
  for(const [label,vote] of [[row.accepted?'Recheck':'Approve',row.accepted?0:1],['Remove',-1]]){
   const button=document.createElement('button')
   button.textContent=label;button.disabled=captionBusy
   button.setAttribute('aria-label',label+' '+row.tag)
   button.onclick=()=>captionVote(ref,row.tag,vote)
   line.append(button)
  }
  list.append(line)
 }
}
async function captionVote(ref,tag,vote){
 if(captionBusy||selectedRef()!==ref)return
 const map=projectItems,item=map.get(ref),teach=$('teachCaption').checked
 if(!item)return
 const message=$('captionNotice')
 captionBusy=true;showCaptionReview()
 try{
  if(teach){
   if(!uploadReviews.has(ref))await analyzeItem(ref,false,true)
   const rec=uploadReviews.get(ref)
   if(!rec||rec.busy||map!==projectItems||selectedRef()!==ref||map.get(ref)!==item)throw Error('Check the selected image and try again.')
   const digest=rec.digest
   await api('reviewUpload',{digest,tag,vote,missing:true})
   for(const r of refs){
    const review=uploadReviews.get(r)
    if(review?.digest!==digest)continue
    if(vote)review.votes[tag]=vote
    else delete review.votes[tag]
   }
   renderReviews()
  }
  if(map.get(ref)!==item||!refs.includes(ref))throw Error('The draft changed. Caption left untouched.')
  const approved=new Set(item.approved||[])
  if(vote===1)approved.add(tag)
  else approved.delete(tag)
  const caption=vote<0?item.caption.split(',').filter(t=>canon(t)!==tag).map(t=>t.trim()).filter(Boolean).join(', '):item.caption
  map.set(ref,{...item,caption,approved:[...approved]})
  if(map===projectItems&&ref===selectedRef())showProject()
  if(desktopProjects)scheduleProject()
  if(map===projectItems&&ref===selectedRef())message.textContent=tag+' · '+(vote===1?'Approved':vote===0?'Back in review':'Removed from caption')+(teach?' · Tagger feedback saved. Undo feedback in Tagger.':' · Caption only.')
 }catch(e){message.textContent=e.message}
 finally{captionBusy=false;showCaptionReview()}
}
$('captionReview').ontoggle=showCaptionReview
$('captionFloor').oninput=$('flagsOnly').onchange=showCaptionReview
$('nextFlag').onclick=()=>{
 const stats=captionStats(),start=refs.indexOf(selectedRef())
 for(let i=1;i<=refs.length;i++){
  const index=(start+i)%refs.length
  if(captionFlags(refs[index],stats).some(r=>r.flag)){
   $('reference').selectedIndex=index
   $('reference').dispatchEvent(new Event('change',{bubbles:true}))
   showProject()
   $('captionNotice').textContent=index===start?'Only this caption has remaining flags.':''
   return
  }
 }
 $('captionNotice').textContent='No remaining flags for this target.'
}
