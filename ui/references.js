// Reference index. Never include unconfirmed character predictions in search.
let savedQueries=[]
function searchOptions(){
 $('savedSearches').replaceChildren(...savedQueries.map(t=>new Option(t,t)))
 const q=val('filterImages').trim().toLowerCase()
 $('bookmarkSearch').disabled=!q
 $('bookmarkSearch').textContent=savedQueries.includes(q)?'Forget search':'Save search'
}
$('bookmarkSearch').onclick=()=>{
 const q=val('filterImages').trim().toLowerCase()
 savedQueries=savedQueries.includes(q)?savedQueries.filter(x=>x!==q):[...savedQueries,q]
 searchOptions()
}
function libraryText(r,i){
 const tags=Object.entries(scans.get(r)?.full||{}).filter(([,n])=>n>=num('cut')/100).map(([t])=>t)
 const group=sourceMap.get(r.source)
 return canon([i+1,r.name,r.collection,r.identity,group?.title,styleItems.get(r)?.caption,characterItems.get(r)?.caption,...tags].filter(Boolean).join('|'))
}
function libraryMatch(r,i,q){
 const text=libraryText(r,i)
 return q.split(',').map(t=>t.trim()).filter(Boolean).every(t=>t.startsWith('-')?!text.includes(canon(t.slice(1))):text.includes(canon(t)))
}
function libraryInfo(r){
 return [r.collection,r.identity,styleItems.get(r)?.role==='train'?'Style train':styleItems.get(r)?.role==='holdout'?'Style test':'',characterItems.get(r)?.role==='train'?'Character train':characterItems.get(r)?.role==='holdout'?'Character test':''].filter(Boolean).join(' · ')
}
function libraryFields(){
 $('collection').value=selectedRef()?.collection||''
 $('collection').disabled=!selectedRef()
 $('collections').replaceChildren(...Array.from(new Set(refs.map(r=>r.collection).filter(Boolean)),t=>new Option(t,t)))
}
$('collection').oninput=()=>{const r=selectedRef();if(r)r.collection=val('collection').trim()}
$('findCollection').onclick=()=>{$('pickVisual').click();$('filterImages').value=val('collection');$('filterImages').oninput()}
async function fingerprint(r){
 if(r.fingerprint)return r.fingerprint
 const url=URL.createObjectURL(r.file)
 try{
  const im=await getImage(url),c=document.createElement('canvas');c.width=9;c.height=8
  const ctx=c.getContext('2d');ctx.fillStyle='white';ctx.fillRect(0,0,9,8);ctx.drawImage(im,0,0,9,8)
  const pixels=ctx.getImageData(0,0,9,8).data
  const y=i=>(pixels[i*4]*3+pixels[i*4+1]*6+pixels[i*4+2])/10
  let bits='',grey=''
  for(let j=0;j<72;j++)if(j%9!==8){bits+=y(j)>y(j+1)?'1':'0';grey+=Math.round(y(j)/17).toString(16)}
  const hash=new Uint8Array(await crypto.subtle.digest('SHA-256',await r.file.arrayBuffer()))
  return r.fingerprint={bits,grey,hash:Array.from(hash,x=>x.toString(16).padStart(2,'0')).join('')}
 }finally{URL.revokeObjectURL(url)}
}
function similarPrint(a,b){
 if(a.hash&&a.hash===b.hash)return 'Identical file'
 let count=0,error=0
 for(let i=0;i<64;i++){
  if(a.bits[i]!==b.bits[i]&&++count>6)return ''
  error+=Math.abs(parseInt(a.grey[i],16)-parseInt(b.grey[i],16))
  if(error>85)return ''
 }
 return 'Similar layout'
}
function* pairsFor(rows){
 const buckets=new Map()
 for(const r of rows){
  const a=r.fingerprint
  if(!a)continue
  const seen=new Set()
  for(let i=0;i<64;i+=10){
   const key=i+':'+a.bits.slice(i,i+10),list=buckets.get(key)||[]
   for(const b of list){
    if(seen.has(b))continue
    seen.add(b)
    const reason=similarPrint(a,b.fingerprint)
    if(reason)yield [b,r,reason]
   }
   list.push(r);buckets.set(key,list)
  }
 }
}
let duplicateRows=[],duplicateIndex=0,duplicateStop=false,indexBusy=false,reviewURLs=[]
function pairKey(a,b){
 for(const item of [a,b])item.libraryId??=newKey()
 return [a.libraryId,b.libraryId].sort().join('-')
}
function decision(a,b){return a.pairChoices?.[pairKey(a,b)]||b.pairChoices?.[pairKey(a,b)]||''}
function releasePair(){
 reviewURLs.forEach(u=>URL.revokeObjectURL(u));reviewURLs=[]
 $('pairImages').replaceChildren()
}
function showPair(){
 releasePair()
 const row=duplicateRows[duplicateIndex]
 $('pairActions').hidden=!row
 $('pairPrevious').disabled=!duplicateIndex
 if(!row){$('pairTitle').textContent=duplicateRows.length?'Review complete. Previous lets you change a decision.':'No similar pairs to review.';return}
 const [a,b,reason]=row
 $('pairTitle').textContent=(duplicateIndex+1)+' / '+duplicateRows.length+' · '+reason+' · '+(decision(a,b)||'Undecided')
 for(const r of [a,b]){
  const fig=document.createElement('div'),img=document.createElement('img'),label=document.createElement('small')
  img.draggable=false;img.src=URL.createObjectURL(r.file);reviewURLs.push(img.src);img.alt=r.name
  label.textContent=[r.name,libraryInfo(r)].filter(Boolean).join(' · ')
  fig.append(img,label);$('pairImages').append(fig)
 }
}
$('pairPrevious').onclick=()=>{duplicateIndex=Math.max(0,duplicateIndex-1);showPair()}
for(const b of $('pairActions').querySelectorAll('button'))b.onclick=()=>{
 const [a,r]=duplicateRows[duplicateIndex]
 if(b.dataset.choice)(a.pairChoices??={})[pairKey(a,r)]=b.dataset.choice
 duplicateIndex++;showPair()
}
$('pairDialog').onclose=()=>{releasePair();duplicateRows=[]}
let pairStart=null
$('pairImages').onpointerdown=e=>{pairStart=e.clientX}
$('pairImages').onpointercancel=()=>pairStart=null
$('pairImages').onpointerup=e=>{
 if(pairStart===null)return
 const dx=e.clientX-pairStart;pairStart=null
 if(Math.abs(dx)>80&&duplicateRows[duplicateIndex])$('pairActions').children[dx>0?0:2].click()
}
$('closePairs').onclick=()=>$('pairDialog').close()
$('stopIndex').onclick=()=>duplicateStop=true
async function indexReferences(rows=refs.filter(r=>r.file),status="indexInfo"){
 if(indexBusy)throw Error('Another image check is running.')
 if(!rows.length)throw Error('Add reference images first.')
 indexBusy=true;duplicateStop=false;$('stopIndex').hidden=false
 let skipped=0
 try{
  for(const [i,r] of rows.entries()){
   if(duplicateStop)break
   if(i%12===0){$(status).textContent='Checking images · '+(i+1)+' / '+rows.length;await new Promise(ok=>setTimeout(ok,0))}
   try{await fingerprint(r)}catch{skipped++}
  }
  $(status).textContent=(duplicateStop?'Stopped · ':'')+rows.filter(r=>r.fingerprint).length+' indexed · '+skipped+' unreadable'
 }finally{indexBusy=false;$('stopIndex').hidden=true}
}
$('reviewPairs').onclick=async()=>{
 try{
  await indexReferences()
  if(duplicateStop)return
  duplicateRows=[];duplicateIndex=0
  for(const [a,b,why] of pairsFor(refs.filter(r=>r.file))){
   if(!$('reviewAll').checked&&decision(a,b))continue
   duplicateRows.push([a,b,why])
   if(duplicateRows.length===200)break
  }
  showPair();$('pairDialog').showModal()
 }catch(e){$('indexInfo').textContent=e.message}
}
