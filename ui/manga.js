// Page units are 1/1200 of trim width. Panels are always stored in reading order.
const mgLayouts={
 'Everyday · 5':[[29,55,45],[26,43,57],[45,100]],
 'Conversation · 6':[[29,57,43],[40,37,63],[31,60,40]],
 'Reaction · 5':[[25,100],[41,40,60],[18,100],[16,100]],
 'Tension · 6':[[24,45,55],[17,100],[25,36,64],[34,100]],
 'Impact · 4':[[17,60,40],[57,100],[26,100]],
 'Glance · 4':[[22,100],[19,100],[59,38,62]],
 'Quiet · 3':[[32,100],[22,100],[46,100]],
 'Turn · 5':[[36,100],[17,35,65],[47,62,38]],
 'Four beats':[[25,100],[25,100],[25,100],[25,100]],
 'Parallel strips':null,'Full page':[[100,100]]
}
const mgRhythms=[
 ['Everyday · 5','Set the scene','Notice a detail','Pause','Reaction','Return to the surroundings'],
 ['Tension · 6','Establish the room','Watch the speaker','Isolate the eyes','A small clue','Silent response','Reveal'],
 ['Impact · 4','Direction of motion','Anticipation','Impact','Aftermath'],
 ['Conversation · 6','Two-shot','Answer','Detail','Reaction','Counterpoint','Silence'],
 ['Glance · 4','Distance','Eye contact','Hesitation','Connection'],
 ['Everyday · 5','Setup','Expectation','Complication','Turn','Punchline'],
 ['Quiet · 3','Establish stillness','Small movement','Hold the moment']
]
const mgShots=[
 ['wide establishing shot','detail insert','medium shot','reaction portrait','wide shot'],
 ['wide establishing shot','medium shot','close-up on the eyes','extreme detail insert','silent reaction portrait','low angle wide shot'],
 ['wide dynamic angle','extreme close-up','dynamic low angle action shot','wide aftermath'],
 ['medium two-shot','over the shoulder','insert shot','reaction portrait','close-up','wide shot'],
 ['wide shot','extreme eye close-up','reaction portrait','intimate two-shot'],
 ['medium shot','over the shoulder','detail insert','close-up on eyes','wide exaggerated reaction'],
 ['wide establishing shot','detail insert','still wide shot']
]
const mgDefault=()=>({action:'',shot:0,cast:[],zoom:100,x:50,y:50,art:null,seed:Math.floor(Math.random()*2147483647),letters:[0,1,2].map(i=>({text:'',kind:i===2?1:0,x:i===0?74:26,y:21+i*26,font:30,width:47,tail:i%2}))})
const mgNew=()=>({role:0,layout:'Everyday · 5',format:0,genre:0,margin:64,gap:14,line:4,ink:0,panels:Array.from({length:8},mgDefault)})
let book={title:'Chapter 01',publication:0,binding:5,direction:0,number:true,size:2400,world:'',cast:'',style:'',pages:[mgNew()]}
let mp=0,mi=0,ml=0,mgClean=false,mgHistory=[],mgFuture=[],mgRev=0,mgDrag=null,mgSpreadAt=0,mgEdited=false
const mgPage=()=>book.pages[mp],mgPanel=()=>mgPage().panels[mi],mgLetter=()=>mgPanel().letters[ml]
const mgAssets=new Map(),mgJobs=new Map(),mgCanvas=$('mgPaper')
function mgTrim(){return [[1200,1700],[148,210],[182,257]][book.publication]}
function mgCover(p){return book.publication&&(p.role===1||p.role===2)}
function mgBoxes(p){
 const out=[],m=p.margin,g=p.gap,h=1700-2*m,rtl=!book.direction
 const inset=book.publication&&!mgCover(p)?book.binding*1200/mgTrim()[0]:0
 const insideRight=(book.pages.indexOf(p)%2===0)===rtl
 const left=m+(insideRight?0:inset),w=1200-2*m-inset
 if(p.format===2){
  for(let column=0;column<2;column++)for(let i=0;i<4;i++)out.push([left+(rtl?1-column:column)*(w+g*2)/2,m+i*(h+g)/4,(w-g*2)/2,(h-g*3)/4])
 }else{
  const rows=mgLayouts[p.layout],rowGap=g*1.7
  let y=m
  for(const [height,...widths] of rows){
   let x=m,ph=height*(h-rowGap*(rows.length-1))/100
   for(const width of widths){
    const pw=width*(w-g*(widths.length-1))/100
    out.push([left+(rtl?w-(x-m)-pw:x-m),y,pw,ph]);x+=pw+g
   }
   y+=ph+rowGap
  }
 }
 return out
}
function mgBeat(p,i){
 if(p.format===1||p.format===2)return ['Setup · Ki','Development · Shō','Turn · Ten','Conclusion · Ketsu'][i%4]
 if(p.format===3)return 'Full-page reveal'
 return mgRhythms[p.genre][i+1]||'Closing beat'
}
function mgSnapshot(){return JSON.stringify({book,mp,mi,ml})}
function mgPush(){
 if(inheritedStyle!==null){book.style=inheritedStyle;inheritedStyle=null}
 const old=mgSnapshot()
 if(mgHistory.at(-1)!==old)mgHistory.push(old)
 if(mgHistory.length>40)mgHistory.shift()
 mgFuture=[];mgEdited=true
}
function mgRestore(from,to){
 if(!from.length)return
 to.push(mgSnapshot());const v=JSON.parse(from.pop())
 book=v.book;mp=v.mp;mi=v.mi;ml=v.ml;mgRefresh()
}
function mgSet(fn){mgPush();fn();mgRefresh()}
function mgMaps(){return {Publication:[book,'publication'],Binding:[book,'binding'],Role:[mgPage(),'role'],Title:[book,'title'],Direction:[book,'direction'],Number:[book,'number'],Size:[book,'size'],World:[book,'world'],Cast:[book,'cast'],Style:[book,'style'],Format:[mgPage(),'format'],Genre:[mgPage(),'genre'],Layout:[mgPage(),'layout'],Margin:[mgPage(),'margin'],Gap:[mgPage(),'gap'],Line:[mgPage(),'line'],Ink:[mgPage(),'ink'],Shot:[mgPanel(),'shot'],Action:[mgPanel(),'action'],Seed:[mgPanel(),'seed'],X:[mgPanel(),'x'],Y:[mgPanel(),'y'],Zoom:[mgPanel(),'zoom'],Text:[mgLetter(),'text'],Kind:[mgLetter(),'kind'],Tail:[mgLetter(),'tail'],Width:[mgLetter(),'width'],Font:[mgLetter(),'font']}}
const mgIndexed=['Publication','Role','Direction','Format','Genre','Ink','Shot','Kind','Tail']
for(const key of Object.keys(mgMaps())){
 const el=$('mg'+key)
 let dirty=false
 el.onblur=()=>{dirty=false}
 el.oninput=()=>{
  if(!dirty||el.tagName==='SELECT'||el.type==='checkbox')mgPush()
  dirty=true
  const [o,k]=mgMaps()[key]
  o[k]=mgIndexed.includes(key)?el.selectedIndex:el.type==='checkbox'?el.checked:typeof o[k]==='number'?Number(el.value):el.value
  if(key==='Role'&&!mgCover(mgPage())&&mgPage().margin===0){Object.assign(mgPage(),{layout:mgRhythms[mgPage().genre][0],format:0,margin:64,line:4,ink:0})}
  if(key==='Role'&&mgCover(mgPage())){Object.assign(mgPage(),{layout:'Full page',format:3,margin:0,line:0,ink:2});mi=ml=0}
  if(key==='Format'||key==='Genre'){
   const p=mgPage()
   p.layout=[mgRhythms[p.genre][0],'Four beats','Parallel strips','Full page'][p.format]
  }
  if(['Format','Genre','Layout','Publication','Role'].includes(key)){mi=0;ml=0;mgRefresh()}
  else if(key==='Cast'){mgCast();mgPaint()}
  else mgPaint()
 }
}
function mgCast(){
 const holder=$('mgWho');holder.replaceChildren()
 book.cast.split('\n').forEach((line,i)=>{
  if(!line.trim())return
  const b=document.createElement('button');b.textContent=line.split('|')[0].trim()
  b.setAttribute('aria-pressed',String(mgPanel().cast.includes(i)))
  b.onclick=()=>mgSet(()=>{const p=mgPanel();p.cast=p.cast.includes(i)?p.cast.filter(v=>v!==i):[...p.cast,i]})
  holder.append(b)
 })
}
function mgPositive(p,i){
 const frame=p.panels[i]
 const cast=frame.cast.map(j=>book.cast.split('\n')[j]?.split('|').at(-1).trim())
 const shot=frame.shot?$('mgShot').options[frame.shot].textContent:p.format===3?'full-page illustration':p.format?['medium shot','medium close-up','reaction close-up','wide shot'][i%4]:mgShots[p.genre][i]||'medium shot'
 return withTriggers(base(),[...cast,book.world,frame.action,shot,inheritedStyle??book.style,p.ink===2?'color illustration':'monochrome, manga illustration, ink linework','single scene, no lettering'].filter(Boolean).join(', '))
}
function mgButtons(id,n,sel,click){
 const row=$(id);row.replaceChildren()
 for(let i=0;i<n;i++){
  const b=document.createElement('button');b.textContent=i+1;b.setAttribute('aria-pressed',String(i===sel));b.onclick=()=>click(i);row.append(b)
 }
}
function mgResults(){
 const e=$('mgResult'),before=e.value
 e.replaceChildren(new Option('Choose artwork',''))
 for(const r of [...results.values()].reverse())e.add(new Option(r.settings.label+' · '+r.file,r.id))
 if(results.has(before))e.value=before
}
function mgRefresh(){
 const p=mgPage(),n=mgBoxes(p).length
 mi=Math.min(mi,n-1)
 $('mgLayer').selectedIndex=ml
 $('mgLayout').replaceChildren()
 for(const k of (p.format?[p.layout]:Object.keys(mgLayouts).slice(0,8)))$('mgLayout').add(new Option(k,k))
 $('mgLayout').disabled=!!p.format
 for(const [key,[o,k]] of Object.entries(mgMaps())){
  const el=$('mg'+key)
  if(mgIndexed.includes(key))el.selectedIndex=o[k]
  else if(el.type==='checkbox')el.checked=o[k]
  else el.value=o[k]
 }
 $('mgLink').textContent=val('projectTitle')+'  /  '+mixLabel(base())
 $('mgPageLabel').textContent='PAGE '+String(mp+1).padStart(2,'0')+' / '+book.pages.length
 $('mgPanelLabel').textContent='Panel '+(mi+1)+' / '+n
 $('mgBeat').textContent=mgBeat(p,mi)
 $('mgHint').textContent=Array.from({length:n},(_,i)=>mgBeat(p,i)).join('  ›  ')
 $('mgEarlier').disabled=mp===0;$('mgLater').disabled=mp===book.pages.length-1;$('mgDelete').disabled=book.pages.length===1
 mgButtons('mgPages',book.pages.length,mp,i=>{mp=i;mi=ml=0;mgRefresh()})
 mgButtons('mgPanels',n,mi,i=>{mi=i;ml=0;mgRefresh()})
 mgCast();mgResults();mgPaint()
}
function mgWrap(ctx,text,limit){
 let lines=[]
 for(const paragraph of text.split('\n')){
  let line=''
  for(const word of paragraph.split(/\s+/)){
   const attempt=line?line+' '+word:word
   if(ctx.measureText(attempt).width<=limit){line=attempt;continue}
   if(line)lines.push(line);line=''
   for(const ch of word){
    if(ctx.measureText(line+ch).width>limit&&line){lines.push(line);line=''}
    line+=ch
   }
  }
  lines.push(line)
 }
 return lines
}
function mgLettering(ctx,l,box){
 const [x,y,w,h]=box
 const shape=l.kind,oval=shape===0||shape===2
 let bw=Math.min(w-20,w*l.width/100,oval?l.font*10.5:w)
 let size=l.font,lines,bh
 do{
  ctx.font=(shape===3?'italic 900 ':'bold ')+size+'px Arial,sans-serif'
  lines=mgWrap(ctx,l.text,bw*(oval?.72:.87))
  bh=lines.length*size*1.20*(oval?1.48:1)+size*1.10
  if(bh<=h-22||size<=14)break
  size--
 }while(true)
 if(oval){bw=Math.min(bw,Math.max(3.6*size,Math.max(...lines.map(t=>ctx.measureText(t).width))*1.46+size*.6));bh=Math.min(h-12,Math.max(bh,bw*.52))}
 const px=Math.max(x+bw/2+9,Math.min(x+w-bw/2-9,x+w*l.x/100))
 const py=Math.max(y+bh/2+9,Math.min(y+h-bh/2-9,y+h*l.y/100))
 ctx.save();ctx.translate(px,py);ctx.lineWidth=3;ctx.fillStyle='white';ctx.strokeStyle='#111';ctx.lineJoin='round'
 if(shape!==3){
  ctx.beginPath()
  if(!oval)ctx.rect(-bw/2,-bh/2,bw,bh)
  else ctx.ellipse(0,0,bw/2,bh/2,0,0,Math.PI*2)
  ctx.fill();ctx.stroke()
  if(oval&&l.tail!==2){
   const s=l.tail===0?-1:1
   if(shape===0){
    ctx.beginPath();ctx.moveTo(s*bw*.06,bh*.46);ctx.lineTo(s*bw*.30,Math.min(y+h-py-8,bh*.5+Math.min(size*1.25,bw*.18)));ctx.lineTo(s*bw*.2,bh*.42);ctx.fill();ctx.stroke()
   }else for(let i=1;i<4;i++){ctx.beginPath();ctx.arc(s*(bw*.1+12*i),bh*.48+16*i,11-i*2,0,Math.PI*2);ctx.fill();ctx.stroke()}
  }
 }else ctx.rotate(-.13)
 ctx.textAlign='center';ctx.textBaseline='middle';ctx.fillStyle='#111';ctx.strokeStyle='white';ctx.lineWidth=8
 lines.forEach((t,i)=>{const dy=(i-(lines.length-1)/2)*size*1.18;if(shape===3)ctx.strokeText(t,0,dy);ctx.fillText(t,0,dy)})
 ctx.restore();return {px,py,bw,bh,overflow:bh>h-22||size<l.font}
}
const mgDecoded=new Map()
async function mgDecode(id){
 if(mgDecoded.has(id))return mgDecoded.get(id)
 const blob=mgAssets.get(id)
 if(!blob)throw Error('Missing panel image')
 const url=URL.createObjectURL(blob)
 try{
  const im=await getImage(url)
  if(im.naturalWidth*im.naturalHeight>40000000)throw Error('Artwork exceeds 40 MP')
  mgDecoded.set(id,im)
  while(mgDecoded.size>6)mgDecoded.delete(mgDecoded.keys().next().value)
  return im
 }finally{URL.revokeObjectURL(url)}
}
let mgHits=[]
async function mgDraw(canvas,index,width,edit=false){
 const rev=edit?++mgRev:0,p=book.pages[index],boxes=mgBoxes(p),hits=[],warnings=[]
 const scale=width/1200,guide=edit&&!mgClean
 const images=await Promise.all(boxes.map((_,i)=>p.panels[i].art?mgDecode(p.panels[i].art):null))
 if(edit&&rev!==mgRev)return
 canvas.width=width;canvas.height=Math.round(width*mgTrim()[1]/mgTrim()[0])
 const c=canvas.getContext('2d');c.scale(scale,canvas.height/1700);c.fillStyle='#fff';c.fillRect(0,0,1200,1700)
 boxes.forEach((box,i)=>{
  const [x,y,w,h]=box,f=p.panels[i],im=images[i]
  c.save();c.beginPath();c.rect(x,y,w,h);c.clip()
  if(im){
   const iw=im.naturalWidth,ih=im.naturalHeight,k=Math.max(w/iw,h/ih)*f.zoom/100
   c.filter=['grayscale(1)','grayscale(1) contrast(1.52)','none'][p.ink]
   c.drawImage(im,x+(w-k*iw)*f.x/100,y+(h-k*ih)*f.y/100,iw*k,ih*k);c.filter='none'
  }else if(guide){
   c.fillStyle=i===mi?'#e5f3ed':'#f2f1ed';c.fillRect(x,y,w,h)
   c.fillStyle='#586a65';c.textAlign='center';c.font='bold 25px sans-serif';c.fillText(mgBeat(p,i),x+w/2,y+h*.49,w-24)
   c.font='22px sans-serif';c.fillText(f.action||'Place artwork',x+w/2,y+h*.49+36,w-30)
  }
  f.letters.forEach((l,j)=>{
   if(!l.text.trim())return
   const hit=mgLettering(c,l,box);hits.push({...hit,i,j})
   if(hit.overflow)warnings.push('Check lettering in panel '+(i+1))
  })
  c.restore()
  if(p.line){c.strokeStyle='#101010';c.lineWidth=p.line;c.strokeRect(x,y,w,h)}
  if(guide){
   if(i===mi){c.strokeStyle='#15876b';c.lineWidth=7;c.strokeRect(x+4,y+4,w-8,h-8)}
   const left=book.direction?x+8:x+w-56;c.fillStyle=i===mi?'#116f58':'#213339';c.fillRect(left,y+8,48,45)
   c.fillStyle='#fff';c.font='bold 26px sans-serif';c.textAlign='center';c.fillText(i+1,left+24,y+40)
  }
 })
 if(guide&&book.publication){const safe=5*1200/mgTrim()[0];c.save();c.strokeStyle='#e06549';c.setLineDash([12,8]);c.lineWidth=2;c.strokeRect(safe,safe,1200-safe*2,1700-safe*2);c.restore()}
 if(book.number&&p.margin>=(book.publication?42:35)&&!mgCover(p)){c.font='18px Georgia,serif';c.fillStyle='#151515';c.textAlign='center';c.fillText(index+1,600,1700-p.margin/2+5)}
 if(edit){mgHits=hits;$('mgMessage').textContent=warnings.join(' · ')||(guide?'Click a panel to edit it. Drag lettering to position it.':'Reader view · editing guides hidden')}
 return warnings
}
let mgRaf
function mgPaint(){
 $('mgBooklet').hidden=!book.publication
 if(book.publication){
  const [ww,hh]=mgTrim()
  $('mgPrintInfo').textContent=ww+' × '+hh+' mm · '+Math.round(book.size*25.4/ww)+' ppi at trim · '+book.binding+' mm extra inner margin. Trim only, no bleed. Verify printer specifications.'
 }
 $('mgUndo').disabled=!mgHistory.length;$('mgRedo').disabled=!mgFuture.length
 $('mgPrompt').value=mgPositive(mgPage(),mi)
 if($('mangaDesk').hidden)return
 cancelAnimationFrame(mgRaf);mgRaf=requestAnimationFrame(()=>mgDraw(mgCanvas,mp,1200,true).catch(e=>note(e.message)))
}
function mgPoint(e){const r=mgCanvas.getBoundingClientRect();return [(e.clientX-r.left)*1200/r.width,(e.clientY-r.top)*1700/r.height]}
mgCanvas.onpointerdown=e=>{
 if(mgClean)return
 const [x,y]=mgPoint(e),boxes=mgBoxes(mgPage())
 const i=boxes.findIndex(([a,b,w,h])=>x>=a&&x<=a+w&&y>=b&&y<=b+h)
 if(i<0)return
 const hit=[...mgHits].reverse().find(h=>h.i===i&&Math.abs(h.px-x)<h.bw/2&&Math.abs(h.py-y)<h.bh/2)
 mi=i;ml=hit?.j??0
 if(hit){mgPush();mgDrag=[hit.px-x,hit.py-y];mgCanvas.setPointerCapture(e.pointerId)}
 mgRefresh()
}
mgCanvas.onpointermove=e=>{
 if(!mgDrag)return
 const [x,y]=mgPoint(e),[a,b,w,h]=mgBoxes(mgPage())[mi],clamp=v=>Math.max(0,Math.min(100,v))
 mgLetter().x=clamp((x+mgDrag[0]-a)*100/w);mgLetter().y=clamp((y+mgDrag[1]-b)*100/h);mgPaint()
}
mgCanvas.onpointerup=mgCanvas.onpointercancel=()=>mgDrag=null
$('mgLayer').onchange=()=>{ml=$('mgLayer').selectedIndex;mgRefresh()}
bind('mgUndo',()=>mgRestore(mgHistory,mgFuture));bind('mgRedo',()=>mgRestore(mgFuture,mgHistory))
bind('mgClean',()=>{mgClean=!mgClean;$('mgClean').textContent=mgClean?'Show guides':'Hide guides';mgPaint()})
bind('mgSync',()=>mgSet(()=>book.style=val('style')))
bind('mgRemove',()=>mgSet(()=>mgPanel().art=null))
for(const [id,delta] of [['mgEarlier',-1],['mgLater',1]])bind(id,()=>mgSet(()=>{
 const [p]=book.pages.splice(mp,1);mp+=delta;book.pages.splice(mp,0,p)
}))
for(const id of ['mgAdd','mgDuplicate'])bind(id,()=>mgSet(()=>{
 const next=structuredClone(mgPage())
 if(id==='mgAdd'){if(mgCover(next))Object.assign(next,mgNew());next.panels=mgNew().panels;next.role=0}
 book.pages.splice(++mp,0,next);mi=ml=0
}))
bind('mgDelete',()=>{if(book.pages.length>1&&confirm('Remove this page from the chapter?'))mgSet(()=>{book.pages.splice(mp,1);mp=Math.max(0,mp-1);mi=ml=0})})
async function mgPlaceArt(blob,f){
 if(!['image/png','image/webp','image/jpeg'].includes(blob.type))throw Error('Choose PNG, WebP or JPEG artwork.')
 const key=crypto.randomUUID();mgAssets.set(key,blob)
 try{await mgDecode(key)}catch(e){mgAssets.delete(key);throw e}
 if(!book.pages.some(p=>p.panels.includes(f)))return
 mgSet(()=>{f.art=key;f.x=f.y=50;f.zoom=100})
}
bind('mgImport',()=>$('mgImage').click())
$('mgImage').onchange=async e=>{
 try{if(e.target.files[0])await mgPlaceArt(e.target.files[0],mgPanel())}catch(err){note(err.message)}finally{e.target.value=''}
}
async function mgGetArt(item,panel){
 if(!item)throw Error('Choose an image from Results first.')
 const r=await fetch(item.url)
 if(!r.ok)throw Error('Result unavailable.')
 await mgPlaceArt(await r.blob(),panel)
}
bind('mgPlace',()=>mgGetArt(results.get(val('mgResult')),mgPanel()))
function mgPlans(whole){
 checkMix(base())
 if(!online||!val('model'))throw Error('Select a checkpoint in Illustration Studio first.')
 if(active)throw Error('Wait for the running batch to finish.')
 const p=mgPage(),jobs=[],batch=crypto.randomUUID().slice(0,8)
 mgBoxes(p).forEach((box,i)=>{
  const f=p.panels[i]
  if(whole?!!f.art:i!==mi)return
  if(!f.action.trim())throw Error('Add an action for panel '+(i+1)+'.')
  if(!Number.isSafeInteger(f.seed)||f.seed<0)throw Error('Check the panel seed.')
  const q=base(),ratio=Math.min(2,Math.max(.5,box[2]/box[3])),dim=x=>Math.max(256,Math.min(2048,64*Math.round(x/64)))
  const area=q.width*q.height
  q.width=dim(Math.sqrt(area*ratio));q.height=dim(Math.sqrt(area/ratio))
  q.positive=mgPositive(p,i);q.negative=[q.negative,'speech bubble, text, panel borders, comic layout'].filter(Boolean).join(', ')
  q.seed=f.seed;q.label='Page '+(mp+1)+' · Panel '+(i+1)+' · '+batch
  jobs.push([q,f])
 })
 if(!jobs.length)throw Error('All panels on this page already have artwork.')
 pendingPlans=jobs.map(pair=>pair[0])
 $('details').textContent=val('model')+' · '+mixLabel(base())+' · Review each panel before starting.'
 $('queue').replaceChildren()
 for(const [q,f] of jobs){
  const li=document.createElement('li');li.textContent=q.label+' · '+q.width+' × '+q.height+' · seed '+q.seed
  const sub=document.createElement('small');sub.textContent=q.positive;li.append(sub);$('queue').append(li)
  mgJobs.set(q.label,{f,previous:f.art})
 }
 $('prompt').textContent=pendingPlans[0].positive
 $('confirm').textContent='Start '+jobs.length+' panel'+(jobs.length===1?'':'s');$('review').showModal()
}
bind('mgReview',()=>mgPlans(false));bind('mgReviewPage',()=>mgPlans(true))
function mgArrival(item){
 const job=mgJobs.get(item.settings.label)
 if(!job)return
 mgJobs.delete(item.settings.label)
 if(job.f.art===job.previous)mgGetArt(item,job.f).catch(e=>note(e.message))
}
function mgDownload(blob,name){
 const a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download=name;a.click()
 setTimeout(()=>URL.revokeObjectURL(a.href),60000)
}
async function mgArchive(){
 const copy=structuredClone(book),files=[],keys=new Map()
 copy.style=inheritedStyle??book.style
 for(const p of copy.pages)for(const f of p.panels)if(f.art){
  const image=mgAssets.get(f.art);if(!image)throw Error('Missing chapter artwork.')
  if(!keys.has(f.art)){
   const path='images/'+keys.size+'.'+image.type.split('/')[1]
   keys.set(f.art,path);files.push([path,image])
  }
  f.art=keys.get(f.art)
 }
 files.unshift(['chapter.json',new Blob([JSON.stringify({version:1,book:copy,profile:val('projectTitle'),model:val('model'),lora:val('lora'),characterLora:val('characterLora')})])])
 return projectZip(files)
}
bind('mgSave',async()=>mgDownload(await mgArchive(),'chapter.manga.zip'))
bind('mgLoad',()=>$('mgZip').click())
async function mgRead(file){
 const entries=await readArchive(file,'chapter.json')
 const record=JSON.parse(await entries.get('chapter.json').text()),data=record.book
 if(![0,1,2].includes(data.publication)||record.version!==1||!Array.isArray(data.pages)||!data.pages.length||![1200,2400,3600].includes(data.size)||typeof data.cast!=='string')throw Error('Invalid Manga Studio chapter.')
 const loaded=new Map()
 for(const p of data.pages){
  if(!Object.hasOwn(mgLayouts,p.layout)||!Number.isInteger(p.format)||p.format<0||p.format>3||!mgRhythms[p.genre]||p.panels?.length!==8||(p.layout==='Parallel strips')!==(p.format===2))throw Error('Invalid chapter layout.')
  for(const f of p.panels){
   if(!Array.isArray(f.cast)||typeof f.action!=='string'||!Array.isArray(f.letters)||f.letters.length!==3||!f.letters.every(l=>typeof l.text==='string'&&Number.isInteger(l.font)&&l.font>=14&&l.font<=72))throw Error('Invalid panel data.')
   if(f.art){
    const source=entries.get(f.art)
    if(!source||!f.art.startsWith('images/'))throw Error('Missing panel file.')
    if(!loaded.has(f.art))loaded.set(f.art,[crypto.randomUUID(),source.slice(0,source.size,'image/'+f.art.split('.').pop())])
    f.art=loaded.get(f.art)[0]
   }
  }
 }
 if(mgEdited&&!confirm('Replace this chapter? Save any edits first.'))return
 mgDecoded.clear();mgAssets.clear();mgJobs.clear()
 for(const [key,blob] of loaded.values())mgAssets.set(key,blob)
 inheritedStyle=null;book=data;mp=mi=ml=0;mgHistory=[];mgFuture=[];mgEdited=false;mgRefresh()
 if(record.model!==val('model')||record.lora!==val('lora')||(record.characterLora||'')!==val('characterLora')||record.profile!==val('projectTitle'))note('Chapter loaded. Check the original style, checkpoint and LoRA before rendering new art. '+[record.profile,record.model,record.lora].filter(Boolean).join(' · '))
}
$('mgZip').onchange=async e=>{try{if(e.target.files[0])await mgRead(e.target.files[0])}catch(err){note(err.message)}finally{e.target.value=''}}
async function mgProof(){
 const box=$('mgProofPages');box.replaceChildren()
 const pages=mgSpreadAt===0?[0]:[mgSpreadAt,mgSpreadAt+1].filter(i=>i<book.pages.length)
 $('mgSpreadLabel').textContent=pages.map(i=>i+1).join(' – ')
 $('mgSpreadPrev').disabled=!mgSpreadAt;$('mgSpreadNext').disabled=pages.at(-1)===book.pages.length-1
 for(const i of book.direction?pages:pages.reverse()){
  const canvas=document.createElement('canvas');box.append(canvas);await mgDraw(canvas,i,900)
 }
}
bind('mgProof',async()=>{mgSpreadAt=mp===0?0:mp-(mp%2===0?1:0);$('mgSpread').showModal();await mgProof()})
bind('mgSpreadPrev',()=>{mgSpreadAt=Math.max(0,mgSpreadAt-2);return mgProof()})
bind('mgSpreadNext',()=>{mgSpreadAt=mgSpreadAt===0?1:mgSpreadAt+2;return mgProof()})
bind('mgClose',()=>$('mgSpread').close())
async function mgPagesForOutput(print){
 const root=$('mgPrintPages'),images=[],issues=[]
 if(book.pages.some(p=>mgBoxes(p).some((_,i)=>!p.panels[i].art))&&!confirm('Some panels are blank. Export with blank spaces?'))return
 const c=document.createElement('canvas')
 for(let i=0;i<book.pages.length;i++){
  const warnings=await mgDraw(c,i,book.size)
  if(warnings.length)issues.push('Page '+(i+1)+' · '+warnings.join(', '))
  const blob=await new Promise(resolve=>c.toBlob(resolve,'image/png'))
  if(!blob)throw Error('Page is too large. Choose a smaller width.')
  images.push([String(i+1).padStart(4,'0')+'.png',blob])
 }
 if(issues.length&&!confirm(issues.join('\n')+'\nContinue anyway?'))return
 if(!print){mgDownload(await projectZip(images),'manga-pages.zip');return}
 $('mgSpread').close()
 try{
  for(const [,blob] of images){const im=await getImage(URL.createObjectURL(blob));root.append(im)}
  document.body.classList.add('printBook')
  if(window.desktopProof){
   $('mgPrint').disabled=true
   try{await new Promise(resolve=>{window.proofFinished=resolve;window.print()})}
   finally{delete window.proofFinished;$('mgPrint').disabled=false}
  }else window.print()
 }finally{document.body.classList.remove('printBook');for(const im of root.children)URL.revokeObjectURL(im.src);root.replaceChildren()}
}
bind('mgPrint',()=>mgPagesForOutput(true));bind('mgExport',()=>mgPagesForOutput(false))
