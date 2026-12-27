function openSection(id){
 const section=$(id)
 showControl(section)
 for(let d=section;d;d=d.parentElement)if(d.tagName==='DETAILS')d.open=true
 $('tools').open=false
 section.querySelector('summary').focus({preventScroll:true})
 section.scrollIntoView({block:'start'})
}

document.querySelectorAll('[data-jump]').forEach(button=>button.onclick=()=>openSection(button.dataset.jump))
document.addEventListener('keydown',e=>{
 if(e.key==='Escape'&&$('tools').open){$('tools').open=false;$('tools').querySelector('summary').focus()}
})

document.addEventListener('click',e=>{if(!e.target.closest('#tools')||e.target.closest('button'))$('tools').open=false})
let thumbPage=0,thumbRevision=0
const pageSize=12
function pickerLabel(){
 libraryFields()
 const n=$('reference').selectedIndex,r=refs[n]
 $('pickVisual').disabled=!refs.length
 $('compactRef').textContent=r?r.name:'Expand to add images or choose a file'
 $('pickTitle').textContent=r?(n+1)+' · '+r.name:'Add references first'
 $('pickVisual').title=r?.name||'Choose a reference'
}
async function thumbnails(){
 searchOptions()
 const rev=++thumbRevision,query=val('filterImages').trim().toLowerCase(),box=$('tiles')
 const rows=refs.map((r,i)=>({r,i})).filter(({r,i})=>!query||libraryMatch(r,i,query))
 const count=Math.ceil(rows.length/pageSize)
 thumbPage=Math.min(Math.max(0,count-1),Math.max(0,thumbPage))
 $('backPage').disabled=!thumbPage;$('nextPage').disabled=thumbPage+1>=count
 $('thumbStatus').textContent=rows.length?'Page '+(thumbPage+1)+' of '+count+' · '+rows.length+' images':'No matching images'
 box.replaceChildren()
 const jobs=[]
 for(const {r,i} of rows.slice(thumbPage*pageSize,(thumbPage+1)*pageSize)){
  const b=document.createElement('button'),label=document.createElement('span')
  b.setAttribute('aria-pressed',String(r===selectedRef()));b.title=r.name
  b.onclick=()=>{
   const current=refs.indexOf(r)
   if(current===-1){thumbnails();return}
   $('reference').selectedIndex=current;$('reference').onchange();$('imagePicker').close()
  }
  if(r.file){
   const c=document.createElement('canvas');c.width=200;c.height=156;b.append(c)
   jobs.push(async()=>{
    const url=URL.createObjectURL(r.file)
    try{
     const im=await getImage(url)
     if(rev!==thumbRevision)return
     const k=Math.min(c.width/im.naturalWidth,c.height/im.naturalHeight),w=im.naturalWidth*k,h=im.naturalHeight*k
     c.getContext('2d').drawImage(im,(c.width-w)/2,(c.height-h)/2,w,h)
    }catch{c.replaceWith('Preview unavailable')}finally{URL.revokeObjectURL(url)}
   })
  }else b.append('Measurements only')
  label.textContent=(i+1)+' · '+r.name;b.append(label);box.append(b)
  if(libraryInfo(r)){const small=document.createElement('small');small.textContent=libraryInfo(r);b.append(small)}
 }
 for(const job of jobs){if(rev!==thumbRevision)return;await job()}
}
$('pickVisual').onclick=()=>{
 $('filterImages').value=''
 thumbPage=Math.floor(Math.max(0,$('reference').selectedIndex)/pageSize)
 $('imagePicker').showModal();$('filterImages').focus();thumbnails()
}
$('imagePicker').onclose=()=>{thumbRevision++;$('tiles').replaceChildren()}
$('filterImages').oninput=()=>{thumbPage=0;thumbnails()}
$('backPage').onclick=()=>{thumbPage--;thumbnails()}
$('nextPage').onclick=()=>{thumbPage++;thumbnails()}
$('closePicker').onclick=()=>$('imagePicker').close()
$('tiles').onkeydown=e=>{
 const i=Array.from($('tiles').children).indexOf(e.target)
 if(i<0)return
 const stride=getComputedStyle($('tiles')).gridTemplateColumns.split(' ').length
 const delta={ArrowLeft:-1,ArrowRight:1,ArrowUp:-stride,ArrowDown:stride}[e.key]
 if(delta){e.preventDefault();$('tiles').children[i+delta]?.focus()}
}
pickerLabel()
const startSection={'#batch':'batchPanel','#artists':'batchPanel','#watch':'watchPanel','#matches':'pageMatches','#sources':'sources','#analyzer':'analyzer','#learning':'learningPanel','#lora':'training'}[location.hash]
if(startSection)openSection(startSection)
if(location.hash==='#artists')artistInput.focus({preventScroll:true})
if(location.hash==='#manga')switchWorkspace('manga')
initialModels.then(()=>testPerformance(false))
/* DESKTOP_LIBRARY */
