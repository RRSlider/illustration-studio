const tagCategories=new Map()
for(const record of /* categories */)tagCategories.set(record.slice(1),record[0])
const tagLabels={'0':'General','3':'Series','4':'Character'}
const knownTags=tagCategories, tagFields=['scene','framing','lighting','style','negative','styles']
const tagMode=()=>val('promptMode')==='Danbooru tags'
const canon=s=>s.trim().toLowerCase().replace(/\\([()])/g,'$1').replace(/ +/g,'_')
const spelling=t=>(val('tagFormat')==='Spaces'?t.replaceAll('_',' '):t).replace(/[()]/g,'\\$&')
const tagFrames=['portrait','upper_body','full_body, standing','wide_shot, full_body','upper_body, looking_at_viewer','']
const tagLights=['sunlight','sunset, backlighting','moonlight, night','spotlight','window, sunlight','']
function formatTags(s){return s.split(', ').map(spelling).join(', ')}
const lightRules=[
 [/candl|lantern|fireplace|moody|bedroom/,'Candlelit room',['candlelight','dim_lighting','sidelighting','bokeh']],
 [/moon|night|twilight|stars|evening/,'Night',['moonlight','backlighting','city_lights']],
 [/beach|ocean|sea\b|sunset|dusk|golden.hour/,'Coast & sunset',['sunset','backlighting','reflection','sunlight']],
 [/street|city|neon|rain/,'City',['neon_lights','city_lights','reflection']],
 [/forest|garden|trees|park/,'Outdoors',['dappled_sunlight','light_rays','sunbeam']],
 [/window|morning|indoors|room/,'Window',['sunlight','sunbeam','sidelighting']],
 [/studio|portrait|face|eyes|close.up/,'Portrait',['sidelighting','backlighting','eye_reflection','spotlight']]
]
let hintsKey=''
function refreshHints(){
 const box=$('lightHints'),enabled=$('suggestLight').checked
 box.hidden=!enabled
 if(!enabled)return
 const context=['scene','lighting','framing','style'].map(val).join(', ').toLowerCase()
 const key=context+'|'+val('tagFormat')+val('promptMode')
 if(key===hintsKey)return
 hintsKey=key;box.replaceChildren()
 const used=new Set(context.split(/[,\n]/).map(canon))
 const hits=lightRules.filter(([re])=>re.test(context))
 if(!hits.length)hits.push(lightRules.at(-1))
 const title=document.createElement('small');title.textContent='Add to lighting · '+hits[0][1];box.append(title)
 const row=document.createElement('div');row.className='row';box.append(row)
 for(const t of new Set(hits.flatMap(r=>r[2]))){
  if(used.has(t)||!knownTags.has(t))continue
  const b=document.createElement('button');b.type='button';b.textContent=tagMode()?spelling(t):t.replaceAll('_',' ')
  b.onclick=()=>{undo=snapshot();$('light').value='Custom';$('lighting').value=[val('lighting').trim().replace(/,+$/,''),b.textContent].filter(Boolean).join(', ');update()}
  row.append(b);if(row.childElementCount===5)break
 }
 if(!row.childElementCount)title.textContent='All suggested lighting tags are present.'
}
let prefixGroups
function candidates(q){
 if(!prefixGroups){
  prefixGroups=new Map()
  for(const t of knownTags.keys()){
   const keys=new Set([t.slice(0,2)])
   for(let i=t.indexOf('_');i>=0;i=t.indexOf('_',i+1))keys.add(t.slice(i+1,i+3))
   for(const k of keys){
    if(!prefixGroups.has(k))prefixGroups.set(k,[])
    prefixGroups.get(k).push(t)
   }
  }
 }
 return prefixGroups.get(q.slice(0,2))||[]
}
const menu=$('tagMenu')
let picked=-1,owner=null,commit=null
function dismiss(){
 if(owner){owner.removeAttribute('aria-activedescendant');owner.setAttribute('aria-expanded','false')}
 picked=-1;owner=null;commit=null;menu.hidden=true;menu.replaceChildren()
}
function suggest(el){
 dismiss()
 if(!tagMode()||el.selectionStart!==el.selectionEnd)return
 const s=el.value,pos=el.selectionStart,head=s.slice(0,pos)
 const a=Math.max(head.lastIndexOf(','),head.lastIndexOf('\n'))+1
 let end=s.slice(pos).search(/[,\n]/);end=end<0?s.length:pos+end
 const part=s.slice(a,end),lead=part.match(/^\s*\(*/)[0],tail=part.match(/(?::[\d.]+)?\)*\s*$/)[0]
 const start=a+lead.length,stop=end-tail.length
 const q=canon(s.slice(start,Math.min(pos,stop)))
 if(q.length<2||q.length>100||pos<start||stop<start)return
 const taken=new Set((s.slice(0,a)+','+s.slice(end)).split(/[,\n]/).map(canon))
 const first=[],more=[],names=[]
 const scope=val('tagScope')
 for(const t of candidates(q)){
  if(scope!=='all'&&tagCategories.get(t)!==scope)continue
  if(names.length<4&&tagCategories.get(t)==='4'&&t.split('_').includes(q)&&!taken.has(t))names.push(t)
  else if(t.startsWith(q)&&!taken.has(t))first.push(t)
  else if(more.length<7&&t.includes('_'+q)&&!taken.has(t))more.push(t)
  if(first.length===7)break
 }
 const matches=names.concat(first,more).slice(0,7)
 if(knownTags.has(q)&&!taken.has(q)&&(scope==='all'||scope===tagCategories.get(q))){
  const exact=matches.indexOf(q)
  if(exact>=0)matches.splice(exact,1)
  matches.unshift(q);matches.splice(7)
 }
 if(!matches.length)return
 owner=el;el.setAttribute('aria-expanded','true');el.parentElement.after(menu);menu.hidden=false
 commit=i=>{
  const t=matches[i];if(!t||el.value!==s)return dismiss()
  const add=stop===s.length&&el.id!=='styles'?', ':''
  undo=snapshot();el.setRangeText(spelling(t)+add,start,stop,'end')
  dismiss();el.focus();el.dispatchEvent(new Event('input',{bubbles:true}));dismiss()
 }
 matches.forEach((t,i)=>{
  const b=document.createElement('button');b.type='button';b.tabIndex=-1;b.id='tagOpt'+i;b.setAttribute('role','option');b.textContent=t+' · '+tagLabels[tagCategories.get(t)]
  b.onmousedown=e=>e.preventDefault();b.onclick=()=>commit?.(i);menu.append(b)
 })
}
for(const id of tagFields){
 const el=$(id);el.setAttribute('aria-controls','tagMenu');el.setAttribute('aria-autocomplete','list')
 el.addEventListener('input',e=>{if(id==='lighting')$('light').value='Custom';if(id==='framing')$('frame').value='Custom';if(!e.isComposing)suggest(el)})
 el.addEventListener('click',()=>suggest(el))
 el.addEventListener('blur',()=>{if(owner===el)dismiss()})
 el.addEventListener('keydown',e=>{
  if(e.isComposing||owner!==el)return
  const n=menu.children.length
  if(['ArrowDown','ArrowUp'].includes(e.key)){
   e.preventDefault();picked=e.key==='ArrowDown'?(picked+1)%n:(picked<1?n-1:picked-1)
   Array.from(menu.children).forEach((b,i)=>b.setAttribute('aria-selected',String(i===picked)))
   el.setAttribute('aria-activedescendant','tagOpt'+picked)
  }else if((e.key==='Tab'&&!e.shiftKey)||(e.key==='Enter'&&picked>=0)){
   e.preventDefault();commit(Math.max(0,picked))
  }else if(['Escape','ArrowLeft','ArrowRight','Home','End','Tab'].includes(e.key))dismiss()
 })
}
function tagUpdate(){
 $('tagOptions').hidden=!tagMode()
 if(!tagMode())dismiss()
 refreshHints()
}
bind('normalizeTags',()=>{
 undo=snapshot()
 for(const id of tagFields)$(id).value=val(id).replace(/[^,\n]+/g,s=>knownTags.has(canon(s))?s.replace(/\S.*\S|\S/,spelling(canon(s))):s)
 update()
})
