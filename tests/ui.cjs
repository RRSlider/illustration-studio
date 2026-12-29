const {JSDOM}=require('jsdom'),fs=require('fs'),assert=require('node:assert')
const html=fs.readFileSync('index.html','utf8')
let errors=[],requests=[],fake={items:[],busy:false,msg:'Ready'}
const dom=new JSDOM(html,{url:'http://127.0.0.1:3000/test/',runScripts:'dangerously',beforeParse(w){
 w.addEventListener('error',e=>errors.push(e.error))
 w.HTMLCanvasElement.prototype.toDataURL=()=> 'data:image/jpeg;base64,YQ=='
 w.HTMLCanvasElement.prototype.getContext=()=>({fillRect(){},clearRect(){},fillText(){},drawImage(){},getImageData(){return {data:new Uint8Array(192*192*4)}},strokeRect(){}})
 w.HTMLDialogElement.prototype.showModal=function(){this.open=true}
 w.HTMLDialogElement.prototype.close=function(){this.open=false}
 w.HTMLImageElement.prototype.decode=async()=>{}
 w.requestAnimationFrame=()=>1;w.cancelAnimationFrame=()=>{}
 w.scrollTo=(_,y)=>{w.scrollY=y}
 w.fetch=async(url,opts)=>{let d=JSON.parse(opts.body);requests.push(d);return {ok:true,headers:{get:()=> 'application/json'},json:async()=>d.action==='options'?{model:['Sample'],lora:['LoRA','Portrait'],vae:['vae'],sampler:['euler_ancestral'],scheduler:['normal']}:fake}}
}})
const w=dom.window,el=k=>w.document.getElementById(k),go=code=>w.eval(code),tick=()=>new Promise(r=>setTimeout(r,60))
w.HTMLElement.prototype.scrollIntoView=()=>{}
;(async()=>{
 await tick();assert.deepEqual(errors,[]);assert.equal(el('run').disabled,false);assert.equal(go('plans().length'),1)
 {
  const state=go('snapshot()')
  go("qFiles()")
  for(const box of el('qualityFiles').querySelectorAll('input'))box.checked=true
  el('qualityPrompts').value='portrait\nevening street'
  el('qualitySeeds').value=2;el('qualityTrigger').value='my_style'
  const study=go('qDesign()')
  assert.equal(study.plans.length,12)
  for(let i=0;i<12;i+=3){
   const matched=study.plans.slice(i,i+3)
   assert.equal(new Set(matched.map(p=>p.seed)).size,1)
   assert.equal(new Set(matched.map(p=>p.positive)).size,1)
   assert.equal(new Set(matched.map(p=>p.lora)).size,3)
   assert(matched.every(p=>p.characterLora===''&&p.positive.startsWith('my_style, ')))
  }
  assert.notEqual(study.plans[0].seed,study.plans[3].seed)
  assert.deepEqual(go('snapshot()'),state)
  el('qualitySeeds').value=3
  assert.throws(()=>go('qDesign()'),/16/)
  el('qualitySeeds').value=2
  go("selectTraining('character')")
  assert(go("qDesign().plans.every(p=>!p.lora)"))
  go("selectTraining('style')")
  const out=go(`(()=>{
    const v=n=>Array(28).fill(n),sample=(eyes,face,frame)=>({eyes:eyes==null?[]:[v(eyes),v(eyes)],face:[v(face)],frame:[v(frame)]})
    const profile=qProfile([sample(.1,.1,.1)])
    const score=s=>qScore(profile,s,[55,35,10])
    const a=score(sample(.1,.1,.5)),b=score(sample(.5,.1,.1)),missing=score(sample(null,.1,.1))
    const d={names:['one','two'],n:2,originals:[1,2,3]}
    const rank=(x,y)=>qRank(d,[x,x,y,y].map((r,i)=>({...r,candidate:i>>1,test:i%2})))
    return {a,b,missing,pick:rank(a,b).winner,tie:rank(a,a).winner,copy:rank({...a,copy:'original'},b).winner,
     noEyes:rank(missing,b).winner,repeat:rank({...a,repeat:true},b).winner,inspection:rank(a,b).recommendation}
  })()`)
  assert(out.a.points>out.b.points)
  assert.equal(out.a.eyeScores.length,2)
  assert.equal(out.missing.eyes,0)
  assert.equal(out.pick,0)
  assert.equal(out.tie,null);assert.equal(out.copy,null);assert.equal(out.noEyes,null);assert.equal(out.repeat,null)
  assert.match(out.inspection,/Tentative/)
  assert.throws(()=>go("qRank({names:['one','two'],n:2},[])"),/Incomplete/)
  el('qualityPrompts').value='';el('qualityTrigger').value=''
  console.log('Quality Lab paired settings, both slots, eye priority, coverage, duplicates and ties passed')
 }
 const original=go('JSON.stringify(snapshot())')
 go(`showPerformance({info:{device:'cpu',backend:'cpu',free:1400,total:7600},config:{mode:'Auto',threads:2,reserve:1024,temperature:85,learn:true},limits:{name:'Conservative',threads:2,reserve:1024,temperature:85},recommended:'Conservative',ms:7,samples:[{...base(),seconds:1200},{...base(),seconds:1080}]},true)`)
 assert.match(el('estimate').textContent,/19 min/)
 assert.match(el('profileBadge').textContent,/Conservative/)
 assert.equal(go('JSON.stringify(snapshot())'),original)
 el('perfMode').value='Custom';el('perfMode').onchange()
 assert(!el('perfCustom').hidden)
 el('perfSave').click();await tick()
 assert(requests.some(d=>d.action==='configureHardware'&&d.config.threads===2))
 go('hardwareReport=null;update()')
 console.log('Performance controls, time estimates and artistic settings isolation passed')
 el('batchLinks').value='https://danbooru.donmai.us/posts?tags=sky'
 assert.equal(el('batchMode').value,'test')
 assert(!el('batchAllDanbooru').checked)
 el('batchAllDanbooru').checked=true
 el('batchPages').value='3'
 el('batchGo').click();await tick()
 assert(requests.some(d=>d.action==='batchStart'&&d.pages===3&&d.mode==='test'&&d.allDanbooru===true))
 go(`renderBatch({active:false,message:'Paused',queue:{sources:[{site:'dan',start:1,tags:'sky'}],index:0,page:1,pages:3,mode:'test',scanned:1,checked:20,duplicates:0,learned:0,skipped:0,held:0,top:[['sky',10]],metrics:{},recent:[],issues:[]}})`)
 assert(el('batchStatus').textContent.includes('Page 2'))
 assert(!el('batchResume').hidden)
 assert(el('batchReport').textContent.includes('sky (10)'))
 go('renderBatch({})')
 assert(!el('batchAllDanbooru').checked)
 go(`renderBatch({active:false,message:'Paused',queue:{sources:[{site:'dan',start:1,tags:'sky',allDanbooru:true,before:433}],index:0,page:103,pages:3,mode:'test',scanned:103,checked:20,duplicates:0,learned:0,skipped:0,held:0,top:[],metrics:{},recent:[],issues:[]}})`)
 assert(el('batchAllDanbooru').disabled&&el('batchAllDanbooru').checked)
 assert(el('batchStatus').textContent.includes('Page 104 · All Danbooru pages'))
 assert(!el('batchProgress').hasAttribute('value'))
 go('renderBatch({})')
 el('batchAllDanbooru').checked=false
 console.log('Multi-page tagger defaults and resume controls passed')
 const artistFetch=w.fetch
 w.fetch=async(url,opts)=>{
  const d=JSON.parse(opts.body);requests.push(d)
  const results={artistFind:{artists:[{name:'sample_artist',count:45,link:'https://danbooru.donmai.us/artists/23'}]},artistPreview:{jpeg:'YWJj'},batchArchives:{archives:[],lessons:3}}
  return {ok:true,headers:{get:()=> 'application/json'},json:async()=>results[d.action]||{}}
 }
 const prior=requests.length
 el('findArtist').value='sample'
 await go('searchArtists(true)')
 assert(el('artistList').querySelector('img').src.startsWith('data:image/jpeg;base64,'))
 const artistKey=key=>el('findArtist').dispatchEvent(new w.KeyboardEvent('keydown',{key,bubbles:true}))
 artistKey('ArrowDown');artistKey('Enter')
 assert(el('batchLinks').value.endsWith('/artists/23'))
 el('findArtist').value='sample';await go('searchArtists(true)')
 el('artistList').firstChild.click()
 assert.equal(el('batchLinks').value.split('/artists/23').length,2)
 assert(!requests.slice(prior).some(d=>d.action==='batchStart'))
 await go('showArchives()')
 assert(el('savedLessons').textContent.includes('3 saved lessons'))
 w.fetch=artistFetch
 console.log('Artist preview, keyboard selection, duplicate prevention and lesson counter passed')
 const watchFetch=w.fetch
 w.fetch=async(url,opts)=>{
  const d=JSON.parse(opts.body)
  if(!d.action.startsWith('watch'))return watchFetch(url,opts)
  requests.push(d)
  const rules=[{id:1,words:'Example',unread:1,total:1,depth:2,hours:6,enabled:1,mode:'notify'}]
  return {ok:true,headers:{get:()=> 'application/json'},json:async()=>d.action==='watchList'?[{link:'https://e-hentai.org/g/1/abcdef1234/',title:'Example gallery'}]:{rules}}
 }
 el('watchWords').value='Example';el('watchAdd').click();await tick()
 assert(requests.some(d=>d.action==='watchAdd'&&d.hours===6&&d.depth===2&&d.mode==='match'))
 assert(!el('watchAlert').hidden)
 el('watchRules').querySelector('button').click();await tick()
 assert(el('watchResults').textContent.includes('Example gallery'))
 w.fetch=watchFetch
 console.log('Watchlist defaults, notifications and match review passed')
 const matchFetch=w.fetch
 assert.equal(el('matchFilter').value,'priority')
 let queueState={total:5,done:1,failed:0,running:true}
 w.fetch=async(url,opts)=>{
  const d=JSON.parse(opts.body)
  if(d.action==='pageLabelQueue'){
   assert.equal(d.command,'pause')
   queueState={...queueState,running:false,paused:true}
  }
  return {ok:true,headers:{get:()=> 'application/json'},json:async()=>({jobs:[],galleries:[],labels:queueState,rows:[],total:0})}
 }
 await go('matchState(true)')
 assert(el('labelQueue').textContent.includes('1 / 5 pages updated'))
 await el('labelQueue').querySelector('button').onclick()
 assert(el('labelQueue').textContent.includes('Resume label update'))
 let priorityVote=false
 w.fetch=async(url,opts)=>{
  const d=JSON.parse(opts.body)
  if(!d.action.startsWith('page'))return matchFetch(url,opts)
  if(d.action==='pageVote')priorityVote=true
  const matches=['beach','gloves'].filter(t=>!d.skip?.includes(t)&&!(priorityVote&&t==='beach')).map(tag=>({
   label:tag,tag,score:.18,raw:.18,reviewKey:tag,priority:'Low score',priorReviews:0,state:'weak',decision:'auto'
  }))
  return {ok:true,headers:{get:()=> 'application/json'},json:async()=>({total:1,remaining:matches.length,
   rows:[{gid:5,page:2,digest:'demo',matches,unsupported:[],lessons:0}]})}
 }
 await go('loadMatches()')
 assert(el('matchGrid').textContent.includes('Low score'))
 assert(!el('matchGrid').querySelector('details'))
 const reviewButton=t=>[...el('matchGrid').querySelectorAll('button')].find(b=>b.textContent===t)
 await reviewButton('Skip').onclick()
 assert(!priorityVote&&!el('matchGrid').textContent.includes('beach'))
 await el('restoreSkipped').onclick()
 assert(el('matchGrid').textContent.includes('beach'))
 await reviewButton('Confirm').onclick()
 assert(priorityVote&&!el('matchGrid').textContent.includes('beach'))
 assert(el('matchGrid').textContent.includes('gloves'))
 el('matchFilter').value='all'
 let reviewed='auto'
 w.fetch=async(url,opts)=>{
  const d=JSON.parse(opts.body)
  if(!d.action.startsWith('page'))return matchFetch(url,opts)
  requests.push(d)
  if(d.action==='pageVote')reviewed=d.vote
  const rows=[{gid:5,page:1,title:'Example',lessons:0,digest:'fixture',matches:[{label:'location:beach',tag:'beach',score:.86,raw:.82,state:'match',decision:reviewed}],unsupported:['artist:sample']}]
  return {ok:true,headers:{get:()=> 'application/json'},json:async()=>({rows,total:1})}
 }
 await go('loadMatches()')
 assert(el('matchGrid').textContent.includes('location:beach · 86%'))
 assert(el('matchGrid').textContent.includes('artist:sample'))
 assert(el('matchGrid').textContent.includes('Gallery metadata'))
 const legacyCard=go("pageCard({gid:5,page:1,matches:[{label:'other:outfit',tag:'',kind:'manual',state:'manual',decision:'auto'},{label:'female:catgirl',tag:'cat_girl',unscored:true,state:'weak',decision:'auto'}],unsupported:[]})")
 assert(legacyCard.textContent.includes('Manual only'))
 assert(legacyCard.textContent.includes('Score new labels'))
 ;[...el('matchGrid').querySelectorAll('button')].find(b=>b.textContent==='Confirm').click()
 await tick()
 assert(el('matchGrid').textContent.includes('Confirmed'))
 assert(requests.some(d=>d.action==='pageVote'&&d.page===1&&d.vote==='yes'))
 go("showGalleryLearning({mode:'auto',reviewed:2,automatic:8,checks:34,shifts:{sky:.11},pending:['rain'],blocked:{sunlight:{losses:3}}})")
 assert.equal(el('galleryMode').value,'auto')
 assert(el('galleryReport').textContent.includes('Rolled back — sunlight'))
 assert(el('galleryReport').textContent.includes('Waiting — rain'))
 w.fetch=async(url,opts)=>{requests.push(JSON.parse(opts.body));return {ok:true,headers:{get:()=> 'application/json'},json:async()=>({mode:'off'})}}
 el('galleryMode').value='off';await el('galleryMode').onchange()
 assert(requests.some(d=>d.action==='pageLearning'&&d.mode==='off'))
 assert(el('galleryReport').textContent.includes('is off'))
 w.fetch=matchFetch
 console.log('Page evidence and local review passed')
 const ids=Array.from(w.document.querySelectorAll('[id]'),n=>n.id)
 assert.equal(ids.length,new Set(ids).size,'Every control needs a unique ID')
 for(const button of w.document.querySelectorAll('[data-jump]')){
   el('refPane').open=false
   el('tools').open=true
   button.click()
   assert(!el(button.dataset.jump).closest('[role=tabpanel]').hidden && !el('tools').open)
   const section=el(button.dataset.jump)
   assert(section.open && section.querySelector('summary')===w.document.activeElement)
   section.open=false
 }
 el('tools').open=true
 w.document.dispatchEvent(new w.KeyboardEvent('keydown',{key:'Escape'}))
 assert(!el('tools').open)
 console.log(ids.length,'unique IDs and Tools navigation passed')

 for(const d of w.document.querySelectorAll('details')){
   assert(d.querySelector(':scope > summary')?.textContent.trim())
   const initial=d.open
   d.querySelector('summary').click()
   assert.equal(d.open,!initial)
   d.open=initial
 }
 for(const control of w.document.querySelectorAll('input:not([type=file]):not([type=hidden]),select,textarea')){
   assert(control.labels.length || control.getAttribute('aria-label'),control.id+' needs a label')
 }
 for(const [id,style] of [['theme','light'],['wide','wide'],['touchMode','handheld']]){
   el(id).click();assert(w.document.body.classList.contains(style))
   el(id).click();assert(!w.document.body.classList.contains(style))
 }
 for(const id of ['frame','light','mode']){
   const field=el(id),initial=field.selectedIndex
   for(const option of field.options){
     field.selectedIndex=option.index;field.onchange()
     assert(!/undefined/.test(el('framing').value+el('lighting').value))
   }
   field.selectedIndex=initial;field.onchange()
 }
 go('apply(defaults,false)')
 console.log('Disclosure menus, control labels, display settings and prompt selectors passed')
 el('promptMode').value='Danbooru tags'
 for(const [scope,word,label,expected] of [['4','miku','Character','hatsune_miku'],['3','touh','Series','touhou'],['0','blue_ey','General','blue_eyes']]){
   el('tagScope').value=scope
   el('scene').value='solo, '+word
   el('scene').dispatchEvent(new w.Event('input',{bubbles:true}))
   const choices=[...el('tagMenu').children]
   assert(choices.length && choices.every(c=>c.textContent.endsWith(label)))
   const item=choices.find(c=>c.textContent.startsWith(expected+' ·'))
   assert(item);item.click();assert.equal(el('scene').value,'solo, '+expected+', ')
 }
 go('apply(defaults,false)')
 console.log('Character, series and general autocomplete passed')
 const promptBefore=go('snapshot()')
 el('galleryKey').value='SECRET_TEST'
 const savedPrompts=go('promptDocument()')
 assert(!JSON.stringify(savedPrompts).includes('SECRET_TEST'))
 el('scene').value='temporary';el('seed').value='313'
 go('importPrompts('+JSON.stringify(savedPrompts)+')')
 assert.equal(el('scene').value,promptBefore.scene);assert.equal(el('seed').value,'313')
 assert.equal(el('model').value,promptBefore.model)
 assert.throws(()=>go("importPrompts({format:'studio-prompts-1',text:{}})"))
 go("importImageTags({general_tags:['sky, portrait, sunset, lineart, sky'],character_tags:['Test Pilot'],copyright_tags:['Test Series']})")
 const generated=go('imagePrompts()')
 assert.equal(generated.text.scene,'sky')
 assert.equal(generated.text.lighting,'sunset')
 assert.equal(generated.text.style,'lineart')
 assert.equal(generated.text.framing,'portrait')
 assert(!JSON.stringify(generated).includes('SECRET_TEST'))
 el('includeNames').checked=true
 assert(go('imagePrompts().text.scene').includes('test_pilot'))
 el('useDraftTags').click()
 assert.equal(el('negative').value,promptBefore.negative);assert.equal(el('seed').value,'313')
 el('undo').click();assert.equal(el('scene').value,promptBefore.scene)
 el('galleryKey').value=''
 go('apply(defaults,false)')
 console.log('Prompt files, tag grouping, optional names and undo passed')
 go("apply({lora:'LoRA',characterLora:'Portrait',styleTrigger:'style_x',characterTrigger:'person_y',strength:.6,characterStrength:.95})")
 el('compareMix').click()
 const comparison=go('check()')
 assert.equal(comparison.length,4)
 assert.equal(new Set(comparison.map(x=>x.seed)).size,1)
 comparison.forEach((p,i)=>{
   assert.equal(!!p.lora,!!(i&1));assert.equal(!!p.characterLora,!!(i&2))
   assert.equal(p.positive.includes('style_x'),!!(i&1))
   assert.equal(p.positive.includes('person_y'),!!(i&2))
 })
 assert.equal(comparison[3].characterStrength,.95)
 assert.equal(comparison[3].strength,.6)
 el('mode').value='Character LoRA sweep';el('mode').onchange()
 assert.deepEqual(Array.from(go('check()'),p=>p.characterStrength),[.5,.75,1])
 assert(go('check().every(p=>p.strength===.6)'))
 el('characterLora').value='LoRA';assert.throws(()=>go('check()'))
 go("apply({lora:'LoRA'})")
 assert.equal(el('characterLora').value,'');assert.equal(el('styleTrigger').value,'')
 go('apply(defaults,false)')
 const savedNet=w.fetch
 w.fetch=async()=>{throw Error('Offline')}
 await el('refresh').onclick()
 assert(el('run').disabled && el('connection').textContent.includes('offline'))
 w.fetch=savedNet
 await el('refresh').onclick()
 assert(!el('run').disabled)
 const optFixture={names:[['lab','Study']],study:{id:'lab',name:'Study',base:go('base()'),lines:['lashes'],round:0,pending:[],best:{cfg:5,tags:[]},profile:{count:9},weights:[55,35,10],items:[{id:'123',file:'a.png',settings:{label:'Leader'},points:40,eyes:[30,40],face:35,faceBox:[.2,.1,.55,.49]},{id:'124',file:'b.png',settings:{label:'Test'}}],log:[]},votes:{}}
 const reviewRequests=[]
 w.fetch=async(url,opts)=>{
  const d=JSON.parse(opts.body)
  if(!d.action.startsWith('opt'))return savedNet(url,opts)
  reviewRequests.push(d)
  return {ok:true,headers:{get:()=> 'application/json'},json:async()=>optFixture}
 }
 await el('optOpen').onclick()
 assert(el('lab').open)
 assert(el('leader').textContent.includes('9 references'))
 await el('rateLab').onclick()
 assert(el('cards').open)
 await el('keepCard').onclick()
 assert.equal(reviewRequests.at(-1).vote,1)
 el('zoomCard').click()
 assert(el('cardImage').style.transform.includes('scale'))
 await el('undoCard').onclick()
 assert.equal(reviewRequests.at(-1).vote,0)
 el('deck').setPointerCapture=()=>{}
 el('deck').onpointerdown({isPrimary:true,clientX:120,pointerId:2})
 el('deck').onpointerup({isPrimary:true,clientX:25})
 await tick()
 assert.equal(reviewRequests.at(-1).vote,-1)
 const lastPass=reviewRequests.at(-1).file
 assert(!el('passFeedback').hidden)
 const chips=el('reasonList').children
 assert.equal(chips.length,8)
 chips[0].click();chips[1].click();chips[0].click()
 await go('reasonWrites')
 assert.equal(reviewRequests.at(-1).file,lastPass)
 assert.deepEqual([...reviewRequests.at(-1).reasons],['Eyes'])
 assert.equal(chips[1].getAttribute('aria-pressed'),'true')
 await el('undoCard').onclick()
 assert.equal(reviewRequests.at(-1).vote,0)
 assert.equal(reviewRequests.at(-1).reasons.length,0)
 assert(el('passFeedback').hidden)
 await el('passCard').onclick()
 chips[2].click()
 await go('reasonWrites')
 el('cards').dispatchEvent(new w.KeyboardEvent('keydown',{key:'ArrowRight'}))
 await tick()
 assert.equal(reviewRequests.at(-1).vote,1)
 assert.equal(el('cardCount').textContent,'Review complete')
 assert(!el('passFeedback').hidden)
 assert.equal(reviewRequests.at(-1).reasons.length,0)
 assert.equal(chips[4].textContent,'Matched tags')
 const keptFile=reviewRequests.at(-1).file
 chips[1].click();chips[4].click()
 await go('reasonWrites')
 assert.equal(reviewRequests.at(-1).vote,1)
 assert.deepEqual([...reviewRequests.at(-1).reasons],['Eyes','Matched tags'])
 assert.notEqual(keptFile,lastPass)
 await el('undoCard').onclick()
 assert.equal(reviewRequests.at(-1).vote,0)
 assert.equal(chips[4].textContent,'Missing tags')
 assert.equal(chips[2].getAttribute('aria-pressed'),'true')
 await el('keepCard').onclick()
 assert.equal(chips[2].getAttribute('aria-pressed'),'false')
 console.log('Keep reasons, final image, undo and switching direction passed')
 assert.deepEqual([...optFixture.reasons[lastPass]],['Anatomy'])
 console.log('Optional multi-reason passes, undo and next-image isolation passed')
 el('cards').close()
 const oldEditor=go('snapshot()')
 el('optMethod').value='adaptive';el('optMethod').oninput()
 assert(!el('adaptiveBox').hidden&&el('classicBox').hidden)
 const ab=optFixture.study
 ab.adaptive={wanted:['purple_eyes'],avoid:['glasses'],priority:['purple_eyes'],locked:[],mix:35,strength:10,patience:3}
 ab.editorPrompt={scene:'purple_eyes',negative:'blur',framing:'',lighting:'',style:''}
 ab.leaderPrompt={positive:'(purple_eyes:1.10)',negative:'blur'}
 ab.best.edits={purple_eyes:110}
 ab.log=[{tag:'purple_eyes',start:0,weight:110,decision:'Promoted candidate',candidate:ab.best}]
 ab.items=Array.from({length:4},(_,i)=>({id:'i'+i,settings:{seed:42+Math.floor(i/2),positive:'test',negative:''},eyes:[50,50],confidence:{glasses:0,purple_eyes:i%2?.8:.1}}))
 go('showLab();showPair()')
 assert.equal(el('apImages').querySelectorAll('img').length,2)
 assert(el('apScores').textContent.includes('10% → 80%'))
 assert(el('labLog').textContent.includes('0/2'))
 el('copyLeader').click()
 assert.equal(el('scene').value,'(purple_eyes:1.10)')
 el('restoreLab').click()
 assert.equal(el('scene').value,'purple_eyes')
 assert.equal(el('negative').value,'blur')
 w.restoreTestEditor=oldEditor;go('apply(window.restoreTestEditor)')
 el('optMethod').value='classic';el('optMethod').oninput()
 console.log('Adaptive controls, seed comparison, leader and original prompt passed')
 el('trainPy').value='/a b/python';el('trainRoot').value='/art';el('trainCode').value='/scripts';el('trainModel').value='/a.safetensors'
 el('buildCommand').click()
 assert.equal(el('dryCommand').value,"'/a b/python' '/art/train_project.py' --sd-scripts '/scripts' --checkpoint '/a.safetensors'")
 assert.equal(el('goCommand').value,el('dryCommand').value+' --start')
 w.fetch=savedNet
 console.log('Swipe, keyboard, undo, zoom, training guide passed')

 const before=go('JSON.stringify(snapshot())')
 const reqCount=requests.length
 for(let i=0;i<el('tourTopic').options.length;i++){
  el('tourOpen').click();el('tourTopic').selectedIndex=i;el('tourTopic').onchange()
  for(let j=0;j<6&&!el('tourPanel').hidden;j++){assert(w.document.querySelector('.tourTarget'));el('tourNext').click()}
  assert(el('tourPanel').hidden)
 }
 assert.equal(go('JSON.stringify(snapshot())'),before)
 assert(!requests.slice(reqCount).some(x=>!['state','options'].includes(x.action)))
 {
  const prev=w.fetch
  w.fetch=async(url,opts)=>JSON.parse(opts.body).action==='gallerySearch'?{ok:true,headers:{get:()=> 'application/json'},json:async()=>[{title:'Example <b>gallery</b>',link:'https://e-hentai.org/g/4/abcdef1234/'}]}:prev(url,opts)
  el('ehQuery').value='Example'
  await el('ehSearch').onclick()
  assert(!el('ehHits').querySelector('b'))
  assert(el('batchAllGallery').checked)
  const add=[...el('ehHits').querySelectorAll('button')].find(b=>b.textContent==='Add to batch')
  await add.onclick()
  assert(el('batchLinks').value.includes('/g/4/abcdef1234/'))
  el('batchLinks').value=''
  w.fetch=prev
 }
 w.Blob=Blob;w.TextEncoder=TextEncoder
 el('touchMode').click();assert(w.document.body.classList.contains('handheld'))
 el('touchMode').click();assert(!w.document.body.classList.contains('handheld'))
 w.exampleFiles=[1,2,3].map(x=>Object.assign(new Blob([new Uint8Array([x,0,1,2])]),{name:"private-"+x+".png"}))
 go('refs=window.exampleFiles.map(file=>({file,name:file.name,boxes:{},f:{}}));projectItems.set(refs[0],{role:"train",caption:"blue eyes"});projectItems.set(refs[1],{role:"holdout",caption:"green eyes"})')
 el('trigger').value='my_style'
 const project=await go('buildProject()')
 const packed=Buffer.from(await project.arrayBuffer())
 assert(packed.includes(Buffer.from('holdout/00002.png')));assert(packed.includes(Buffer.from('train/00001.txt')))
 assert(packed.includes(Buffer.from('my_style, blue eyes')));assert(!packed.includes(Buffer.from('private-')))
 assert(!packed.includes(Buffer.from('00003.png')))
 assert(!packed.includes(Buffer.from('vision.py')))
 el('atEnabled').click()
 await assert.rejects(go('buildProject()'),/Hold out/)
 go('projectItems.set(refs[2],{role:"holdout",caption:""})')
 const adaptive=Buffer.from(await (await go('buildProject()')).arrayBuffer())
 assert(adaptive.includes(Buffer.from('vision.py')))
 assert(adaptive.includes(Buffer.from('"rollback": true')))
 go("selectTraining('character')")
 assert(!el('atEnabled').checked)
 go("selectTraining('style')")
 assert(el('atEnabled').checked)
 el('atEnabled').click()
 go('projectItems.delete(refs[2])')
 go("selectTraining('character')")
 assert.equal(el('trigger').value,'')
 await assert.rejects(go('buildProject()'))
 el('trigger').value='person_y';el('train_rank').value=24
 go('projectItems.set(refs[2],{role:"train",caption:"green coat"})')
 const second=Buffer.from(await (await go('buildProject()')).arrayBuffer())
 assert(second.includes(Buffer.from('person_y, green coat')))
 assert(!second.includes(Buffer.from('my_style, blue eyes')))
 assert(!second.includes(Buffer.from('holdout/00002.png')))
 assert(second.includes(Buffer.from('"target": "character"')))
 if(process.env.STUDIO_TEST_CHARACTER)fs.writeFileSync(process.env.STUDIO_TEST_CHARACTER,second)
 go("selectTraining('style')")
 assert.equal(el('trigger').value,'my_style');assert.equal(el('train_rank').value,'16')
 assert.equal(go('projectItems.get(refs[1]).role'),'holdout')
 assert(!go('projectItems.has(refs[2])'))
 console.log('Independent training sets, four-way comparison and sweeps passed')
 if(process.env.STUDIO_TEST_EXPORT)fs.writeFileSync(process.env.STUDIO_TEST_EXPORT,packed)
 w.URL.createObjectURL=()=> "blob:test";w.URL.revokeObjectURL=()=>{}
 go('refs=[];sourceMap.clear();refreshRefs()')
 w.File=File;w.TextDecoder=TextDecoder
 const net=w.fetch
 w.fetch=async(url,opts)=>{
  const d=JSON.parse(opts.body)
  if(!['gallerySource','galleryPage'].includes(d.action))return net(url,opts)
  const id=d.action==='gallerySource'?Number(new URL(d.url).pathname.split('/')[2]):0
  if(id)assert.equal(d.apiKey,'fake-key-private')
  else assert(!('apiKey' in d))
  return {ok:true,headers:{get:()=> 'application/json'},json:async()=>id?{site:'nhentai',id,title:'Fixture',count:8,tags:['artist:'+(id===3?'new':'first')],pages:Array.from({length:8},(_,i)=>({number:i+1,handle:String(i+1)}))}:{extension:'jpg',content:'YWJj'}}
 }
 el('projectTitle').value='Fixture collection'
 el('galleryKey').value='fake-key-private'
 el('sourceLinks').value='https://nhentai.net/g/1/\nhttps://nhentai.net/g/2/'
 await el('joinSource').onclick()
 assert.equal(go('refs.length'),8,el('sourceMsg').textContent)
 assert.equal(go('sourceMap.size'),2)
 assert.equal(go('refs[3].pageIdentity'),'nhentai-1-8')
 assert.equal(el('projectTitle').value,'Fixture collection')
 go('projectItems.set(refs[0],{role:"train",caption:"caption sample"})')
 w.archive=await go('styleZip()')
 const bytes=Buffer.from(await w.archive.arrayBuffer())
 assert(!bytes.includes(Buffer.from('fake-key-private')))
 assert(!go('JSON.stringify(snapshot())').includes('fake-key-private'))
 await assert.rejects(go('openStyle(window.archive)'),/empty|separate/)
 go('refs=[];sourceMap.clear();refreshRefs()')
 await go('openStyle(window.archive)')
 await el('joinSource').onclick()
 assert.equal(go('refs.length'),8)
 assert.equal(go('projectItems.get(refs[0]).caption'),'caption sample')
 el('sourceLinks').value='https://nhentai.net/g/3/'
 await el('joinSource').onclick()
 assert.equal(go('refs.length'),12)
 assert.equal(go('sourceMap.size'),3)
 assert.equal(el('projectTitle').value,'Fixture collection')
 el('artistFilter').value='new';el('artistFilter').onchange()
 assert.equal(go('groupRefs().length'),4);assert.equal(go('profiles[0].count'),4)
 el('artistFilter').value='';el('artistFilter').onchange()
 assert.equal(go('profiles[0].count'),12)
 el('forgetKey').click()
 assert.equal(el('galleryKey').value,'')
 const actions=[]
 w.fetch=async(url,opts)=>{
  const d=JSON.parse(opts.body); actions.push(d.action)
  assert(!d.apiKey)
  const response={gallerySource:{site:'E-Hentai',id:55,title:'Test',count:21,pages:[],tags:[]},galleryIndex:{numbers:d.index?[21]:Array.from({length:20},(_,i)=>i+1)},galleryPreview:{extension:'jpg',content:'YWJj'}}
  return {ok:true,headers:{get:()=> 'application/json'},json:async()=>response[d.action]}
 }
 el('sourceLinks').value='https://e-hentai.org/g/55/abcdef1234/'
 await el('joinSource').onclick()
 assert.deepEqual(actions,['gallerySource','galleryIndex','galleryIndex','pageEnqueue'])
 el('onlineGallery').value='E-Hentai-55';el('onlineGallery').onchange()
 assert.equal(el('onlinePage').options.length,21)
 el('onlinePage').value='21';await el('onlineShow').onclick()
 assert.equal(el('onlineUse').disabled,false,el('onlineNotice').textContent)
 await el('onlineUse').onclick();await el('onlineUse').onclick()
 assert.equal(go('refs.length'),13,el('onlineNotice').textContent)
 assert.equal(go('refs[12].pageIdentity'),'E-Hentai-55-21')
 assert.equal(el('reference').selectedIndex,12)
 el('reference').selectedIndex=0;el('assignScene').click()
 el('reference').selectedIndex=1;el('assignPerson').click()
 go('scans.set(refs[0],{full:{purple_eyes:.99,blush:.9,beach:.9,sunset:.7,upper_body:.8}});scans.set(refs[1],{full:{black_hair:.91,brown_eyes:.82,indoors:.96}})')
 const previous=el('scene').value
 await el('makeDraft').onclick()
 assert.equal(el('editMix').hidden,false,el('mixStatus').textContent)
 assert.equal(el('mixPerson').value,'black_hair, brown_eyes')
 assert.equal(el('mixScene').value,'blush, beach')
 assert.equal(el('mixFrame').value,'upper_body')
 assert.equal(el('mixLight').value,'sunset')
 assert.equal(el('scene').value,previous)
 el('applyMix').click()
 assert.equal(el('scene').value,'black_hair, brown_eyes, blush, beach')
 el('undo').click();assert.equal(el('scene').value,previous)
 el('resetMix').click()
 go('for(const r of refs)if(!scans.has(r))scans.set(r,{full:{blue_eyes:.9}})')
 await el('startPrep').onclick()
 assert.equal(go('projectItems.get(refs[0]).caption'),'caption sample')
 assert.equal(go('projectItems.get(refs[0]).role'),'train')
 assert.equal(go('projectItems.get(refs[12]).role'),'skip')
 assert.equal(go('projectItems.get(refs[12]).caption'),'blue eyes')
 await el('startPrep').onclick()
 assert(el('prepInfo').textContent.includes('No images without captions'))
 console.log('Overnight captions, preservation, role and resume passed')
 {
  const sample=go('compareVisual({Face:[.5]},{Face:{values:[.5]},Eyes:{values:[.4]}},{Face:90,Eyes:100})')
  assert.equal(sample.points,100);assert.equal(sample.coverage,47)
  assert.equal(go('compareVisual({},{Eyes:{values:[1]}},{Eyes:100}).points'),null)
  const view=go('compareVisual({Eyes:[.2],View:[1,1]},{Eyes:{values:[.8],views:{1:{values:[.2],n:3}}}},{Eyes:100})')
  assert.equal(view.points,100);assert.equal(view.coverage,65)
  assert.equal(go('labelView({View:[1,1]},{eyeView:5}).View[0]'),5)
  assert(go('compareVisual({Eyes:[.2],View:[1,1]},{Eyes:{values:[.8],views:{1:{values:[.2],n:2}}}},{Eyes:100})').points<100)
  const report=(count,enabled=true)=>go(`(()=>{
   const sample={View:[5,1],Eyes:[.5],Face:[.4],Lids:[.23,null,null,null,null,null,null,.02,null,.4],Contour:[.6]}
   const profile={Eyes:{values:[.5],views:{5:{n:${count},values:[.5]}}},Face:{values:[.4]},
    Lids:{n:10,values:[.3],views:{5:{n:${count},values:[.2,null,null,null,null,null,null,.05,null,null]}}},
    Contour:{n:8,values:[.65]}}
   const comparison=compareVisual(sample,profile,{Eyes:100,Face:90},${enabled})
   showFaceReport(sample,comparison.details,'test.webp')
  })()`)
  report(3)
  assert(!el('faceReport').hidden)
  const panels=el('faceRows').querySelectorAll('table')
  assert.equal(panels.length,2)
  assert.match(panels[0].caption.textContent,/Wink · 3 samples/)
  assert.deepEqual(Array.from(panels[0].rows[1].cells,c=>c.textContent),['Upper lid ink','23.0','20.0','+3.0'])
  assert.equal(panels[0].rows[2].cells[3].textContent,'-3.0')
  assert(!panels[0].textContent.includes('Highlight height'))
  assert.match(panels[1].caption.textContent,/Pooled · 8 samples/)
  for(const [n,enabled] of [[2,true],[3,false]]){
   report(n,enabled)
   assert.match(el('faceRows').textContent,/Pooled · 10 samples/)
  }
  go('profileScore({Eyes:[.5]},{Eyes:{values:[.5]}})')
  assert(el('faceReport').hidden)
  assert.equal(el('faceRows').textContent,'')
  el('reference').selectedIndex=12
  el('captionReview').open=true
  go('showProject()')
  assert.match(el('captionList').textContent,/Recurring/)
  el('trainCaption').value='solo, blue eyes, red eyes, short hair, long hair'
  el('trainCaption').oninput()
  assert.match(el('captionList').textContent,/Conflict/)
  const start=requests.length
  await el('captionList').querySelector('[aria-label="Remove red_eyes"]').onclick()
  assert(!el('trainCaption').value.includes('red eyes'))
  await el('captionList').querySelector('[aria-label="Approve short_hair"]').onclick()
  assert(go("projectItems.get(refs[12]).approved.includes('short_hair')"))
  assert.equal(go('projectItems.get(refs[12]).role'),'skip')
  assert(!requests.slice(start).some(r=>r.action==='reviewUpload'))
  el('trainCaption').value='blue eyes';el('trainCaption').oninput()
  el('nextFlag').click();assert.notEqual(el('reference').selectedIndex,12)
  el('captionReview').open=false
  console.log('Visual Profile 2, matched views, missing evidence and caption decisions passed')
 }
 el('reference').selectedIndex=12
 el('pickVisual').click()
 assert.equal(el('tiles').children.length,1)
 el('backPage').click()
 assert.equal(el('tiles').children.length,12)
 el('filterImages').value='E-Hentai-55';el('filterImages').oninput()
 assert.equal(el('tiles').children.length,1)
 el('tiles').firstChild.click()
 assert.equal(el('reference').selectedIndex,12)
 console.log('Thumbnail pagination, search and selection passed')
 console.log('Two-image roles, draft review, apply and undo passed')
 console.log('Gallery scan, selection, preview and duplicate checks passed')
 w.fetch=net
 go('refs=[];sourceMap.clear();refreshRefs()')
 go('refs=[{name:"example",file:{},f:{},boxes:{}}];refreshRefs();scans.set(refs[0],{full:{purple_eyes:.7,blue_hair:.95,smile:.25}});renderScan()')
 go('corrections.set(refs[0],{purple_eyes:.7,blue_hair:.95,smile:.51});renderScan(true)')
 assert(go('imagePrompts().text.scene').includes('smile'))
 el('useLearning').checked=false;go('renderScan()')
 assert(!go('imagePrompts().text.scene').includes('smile'))
 el('useLearning').checked=true;go('corrections.delete(refs[0]);renderScan()')
 go('corrections.set(refs[0],{light_brown_hair:.8,alternate_hairstyle:.7,from_above:.4,candlelight:.3,anime_coloring:.2});renderScan(true)')
 assert(el('tagSubject').value.includes('light_brown_hair'))
 assert(el('tagSubject').value.includes('alternate_hairstyle'))
 assert.equal(el('tagFraming').value,'from_above')
 assert.equal(el('tagLighting').value,'')
 assert.equal(el('tagStyle').value,'')
 assert(el('fieldSuggestions').textContent.includes('candlelight · 0.30 calibrated'))
 const oldSubject=el('tagSubject').value
 el('fieldSuggestions').querySelector('button').click()
 assert.equal(el('tagLighting').value,'candlelight')
 el('tagStyleFloor').value=35;el('tagStyleFloor').dispatchEvent(new w.Event('input'))
 assert(!el('fieldSuggestions').textContent.includes('anime_coloring'))
 assert.equal(el('tagLighting').value,'candlelight')
 assert.equal(el('tagSubject').value,oldSubject)
 el('tagStyleFloor').value=15
 el('useLearning').checked=false;go('renderScan()')
 assert(!el('fieldSuggestions').textContent.includes('candlelight'))
 assert.equal(go('visualSuggestions({f:{0:[.3,.01,.01,.1,.1,.1,.6,.1]},boxes:{1:[0,0,.4,.5]}}).length'),4)
 el('useLearning').checked=true;go('corrections.delete(refs[0]);renderScan()')
 console.log('Learned confidence, draft grouping, individual thresholds and visual hints passed')
 {
  const before=go('snapshot()')
  go("uploadReviews.set(selectedRef(),{digest:'visual',votes:{moonlight:-1},memory:[{tag:'anime_coloring',examples:2,similarity:.83}]}); corrections.set(selectedRef(),{blue_hair:.91,moonlight:.33,sunlight:.22}); selectedRef().detected={faceBox:[.1,.1,.6,.6]};renderScan(true)")
  await el('fillLook').onclick()
  assert.equal(el('tagFraming').value,'close-up')
  assert.equal(el('tagLighting').value,'sunlight')
  assert.equal(el('tagStyle').value,'anime_coloring')
  assert(el('lookNote').textContent.includes('2 similar examples'))
  el('tagStyle').value='user edit'
  await el('fillLook').onclick()
  assert.equal(el('tagStyle').value,'user edit')
  el('tagLighting').value=''
  await el('useLook').onclick()
  assert.equal(el('framing').value,'close-up')
  assert.equal(el('frame').value,'Custom')
  assert.equal(el('style').value,'user edit')
  for(const k of ['negative','scene','lighting','light'])assert.equal(el(k).value,before[k])
  el('undo').click()
  assert.equal(el('style').value,before.style)
  await el('teachLook').onclick()
  assert(el('visualVotes').checked)
  assert(!el('voteList').textContent.includes('blue_hair'))
  assert(el('voteList').textContent.includes('sunlight'))
  el('visualVotes').checked=false;el('tagReview').open=false
  el('promptMode').value='Danbooru tags'
  assert.equal(go('measuredText({visualFeatures:{warmth:.3,contrast:.2}},"tagStyle")'),'')
  el('promptMode').value='Free text'
  assert.equal(go('measuredText({visualFeatures:{warmth:.3,contrast:.2}},"tagStyle")'),'warm palette')
  el('promptMode').value=before.promptMode
  go('uploadReviews.delete(selectedRef()); corrections.delete(selectedRef()); delete selectedRef().detected; renderScan(true)')
 }
 {
  assert(el('compareLooks').checked)
  const start=requests.length
  go(`danComparisons.set(selectedRef(),{examples:12,groups:{
    Lighting:{neighbors:4,options:[{tag:'sunlight',posts:[21,22,23],similarity:.82,suggest:true}]},
    Rendering:{neighbors:5,options:[{tag:'lineart',posts:[24],similarity:.6,suggest:false}]}
  }});renderScan(true)`)
  assert(!el('danEvidence').hidden)
  assert(el('danRows').textContent.includes('3 of 4 matches'))
  assert(el('danRows').textContent.includes('#21, #22, #23'))
  await el('fillLook').onclick()
  assert.equal(el('tagLighting').value,'sunlight')
  assert.equal(el('tagStyle').value,'')
  el('danRows').querySelectorAll('button')[1].click()
  assert.equal(el('tagStyle').value,'lineart')
  assert(!requests.slice(start).some(d=>d.action==='reviewUpload'))
  go("uploadReviews.set(selectedRef(),{votes:{sunlight:-1}});renderScan()")
  assert(!el('danRows').textContent.includes('sunlight'))
  el('compareLooks').checked=false
  go('renderScan()')
  assert(el('danEvidence').hidden)
  el('compareLooks').checked=true
  go('uploadReviews.delete(selectedRef());danComparisons.delete(selectedRef());previewTags(true);renderScan()')
 }
 const initialOpinionDraft=el('tagSubject').value
 el("tagFraming").value="from_above";el("characterTags").value="";el("tagLighting").value=""
 go("secondOpinions.set(selectedRef(),{general_tags:['moonlight','from above','from_above'],character_tags:['test_name'],copyright_tags:[]});showOpinion()")
 assert(!el('promptCompare').hidden)
 assert.equal(el('promptChoices').querySelectorAll('button').length,2)
 el('promptChoices').querySelector('button').click()
 assert(el('tagLighting').value.includes('moonlight'))
 assert.equal(el('promptChoices').querySelectorAll('button').length,1)
 el('includeNames').checked=true
 el('promptChoices').querySelector('button').click()
 assert(!el('includeNames').checked)
 assert.equal(el('characterTags').value,'test_name')
 assert.equal(el('tagSubject').value,initialOpinionDraft)
 el('characterTags').value=''
 go('secondOpinions.delete(selectedRef());showOpinion();renderScan()')
 console.log('Image2Prompt suggestions, grouping, duplicate suppression and name review passed')
 {
  const prior=go('snapshot()'),prevFetch=w.fetch
  w.fetch=async(url,opts)=>{const d=JSON.parse(opts.body);requests.push(d);return {ok:true,headers:{get:()=> 'application/json'},json:async()=>({count:d.vote?1:0})}}
  el('tagReview').open=true
  go('uploadReviews.set(selectedRef(),{digest:"sample",votes:{}});renderReviews()')
  for(const [label,vote] of [['Correct',1],['Incorrect',-1],['Undo',0]]){
   await el('voteList').querySelector('[aria-label="'+label+' blue_hair"]').onclick()
   assert.equal(requests.filter(r=>r.action==='reviewUpload').at(-1).vote,vote)
   assert.equal(go('uploadReviews.get(selectedRef()).votes.blue_hair||0'),vote)
  }
  el('missingTag').value='blue_e';el('missingTag').oninput()
  assert([...el('missingChoices').children].some(o=>o.value==='blue_eyes'))
  el('missingTag').value='morning haze'
  await el('learnMissing').onclick()
  assert(requests.some(d=>d.action==='reviewUpload'&&d.missing&&d.tag==='morning_haze'&&d.vote===1))
  assert(el('voteList').textContent.includes('Added manually'))
  el('voteList').querySelector('button').click()
  assert(el('tagSubject').value.includes('morning_haze'))
  await el('voteList').querySelector('[aria-label="Undo morning_haze"]').onclick()
  assert(!go('uploadReviews.get(selectedRef()).votes.morning_haze'))
  go("uploadReviews.get(selectedRef()).memory=[{tag:'cloudy_day',examples:2,similarity:.88}];renderReviews()")
  assert(el('memoryHints').textContent.includes('88% similarity'))
  await el('memoryHints').querySelector('button').onclick()
  assert.equal(go('uploadReviews.get(selectedRef()).votes.cloudy_day'),1)
  console.log('Missing tags, autocomplete, manual draft, visual memory review and undo passed')
  el('tagReview').open=false;w.fetch=prevFetch
  assert(!el('autoGenerateTags').checked)
  el('tagSubject').value='test_scene';el('tagLighting').value='sunlight';el('tagStyle').value=''
  go('transferScan(selectedRef(),generateSignature())')
  assert.equal(el('scene').value,prior.scene)
  el('autoGenerateTags').checked=true
  go('transferScan(selectedRef(),"outdated")')
  assert.equal(el('scene').value,prior.scene)
  go('transferScan(selectedRef(),generateSignature())')
  assert.equal(el('scene').value,'test_scene')
  assert.equal(el('lighting').value,'sunlight')
  assert.equal(el('style').value,prior.style)
  assert.equal(el('negative').value,prior.negative)
  el('undo').click()
  assert.equal(el('scene').value,prior.scene)
  el('autoGenerateTags').checked=false;go('previewTags(true)')
  console.log('Upload review, automatic transfer, change guards, empty fields and undo passed')
 }
 assert(!el('truth').disabled)
 el('truth').value=JSON.stringify({tag_string_general:'blue_hair',tag_string_meta:'watercolor_(medium) traditional_media highres'})
 el('compareTruth').click()
 assert(go('refs[0].answer.includes("watercolor_(medium)")&&refs[0].answer.includes("traditional_media")&&!refs[0].answer.includes("highres")'))
 el('truth').value=JSON.stringify({tag_string_general:'blue_hair smile unsupported_label'})
 el('compareTruth').click();assert(el('comparison').textContent.includes('F1 50.0%'))
 el('cut').value=20;el('cut').dispatchEvent(new w.Event('input'));assert(el('comparison').textContent.includes('F1 80.0%'))
 el('selectShown').click();el('applyChosen').click();assert(el('scene').value.includes('purple_eyes'))
 go('refs.push({name:"example2",file:{},f:{},boxes:{}});scans.set(refs[1],{full:{purple_eyes:.9}});$("scanView").selectedIndex=2;renderScan()')
 assert(el('predictions').textContent.includes('purple_eyes · 2/2'))
 assert(el('truth').disabled)
 assert(el('reliability').textContent.includes('labeled image'))
 el('highOnly').click();assert.equal(el('cut').value,'85')
 el('normalCut').click();assert.equal(el('cut').value,'35')
 w.fetch=async(url,opts)=>{const d=JSON.parse(opts.body);requests.push(d);return {ok:true,headers:{get:()=> 'application/json'},json:async()=>({truth:['sky'],post:1,raw:{sky:.34},scores:{sky:.38},count:0})}}
 const paste=new w.Event('paste',{cancelable:true});paste.clipboardData={getData:()=> 'https://danbooru.donmai.us/posts/1'}
 const beforePaste=requests.length
 el('postMode').selectedIndex=1;el('postUrl').dispatchEvent(paste);await tick()
 const singleChecks=requests.slice(beforePaste).filter(d=>d.action==='postCheck')
 assert.equal(singleChecks.length,1);assert.equal(singleChecks[0].learn,false)
 assert(el('postReport').textContent.includes('Changed decisions (1)'))
 assert(el('postStatus').textContent.includes('Test only'))
 el('scanView').selectedIndex=0
 go('refs[0].characterScores={full:{sample_name:.91,uncertain:.47}};renderScan()')
 assert.equal(el('nameChoices').children.length,2)
 assert(!go("libraryMatch(refs[0],0,'sample_name')"))
 el('nameChoices').lastChild.click()
 assert.equal(el('nameChoices').firstChild.textContent,'Show again')
 el('nameChoices').firstChild.click()
 el('nameChoices').firstChild.click()
 assert(!el('includeNames').checked)
 assert(go("libraryMatch(refs[0],0,'sample_name, purple_eyes, -green_hair')"))
 el('collection').value='Face studies';el('collection').oninput()
 assert(go("libraryMatch(refs[0],0,'face studies')"))
 go("refs[0].fingerprint={bits:'1'.repeat(64),grey:'8'.repeat(64),hash:'a'};refs[1].fingerprint={bits:'0'+'1'.repeat(63),grey:'8'.repeat(64),hash:'b'}")
 assert.equal(go('Array.from(pairsFor(refs)).length'),1)
 go("styleItems.set(refs[0],{role:'train',caption:'coat'});characterItems.set(refs[1],{role:'holdout',caption:''})")
 assert(go("datasetReport(refs).issues.some(r=>r.text.includes('overlap'))"))
 go("refs[0].pairChoices={[pairKey(...refs)]:'Unrelated'}")
 assert(!go("datasetReport(refs).issues.some(r=>r.text.includes('overlap'))"))
 go("refs[1].fingerprint.hash='a'")
 assert(go("datasetReport(refs).issues.some(r=>r.text.includes('overlap'))"))
 assert.equal(go("classifyPart('brown hair')"),'identity')
 el('part_eyes').value='purple eyes';el('policy_eyes').value='Lock'
 el('policy_expression').value='Vary';el('pool_expression').value='smile | frown | wink'
 el('editorParts').click()
 const variants=go('modulePlans()')
 assert(variants.length>=3)
 assert(variants.every(p=>p.positive.includes('purple eyes')&&p.seed===variants[0].seed))
 assert.equal(JSON.stringify(variants),go('JSON.stringify(modulePlans())'))
 assert.deepEqual(Array.from(go("regionBoxes({detected:{faceBox:[.25,.25,.75,.75]}},'face')[0]")),[.25,.25,.5,.5])
 assert.equal(go("regionBoxes({detected:{boxes:[[.1,.2,.3,.4],[.5,.2,.6,.4]]}},'eyes').length"),2)
 assert.equal(go("regionBoxes({boxes:{2:[.5,.5,.1,.1]},detected:{boxes:[[0,0,1,1]]}},'eyes')[0][2]"),.1)
 console.log('Character review, collection search, similarity, split warnings, locks and face/eye regions passed')
 const empty={runs:[],paused:[],better:[],worse:[],events:[],saved:0,lifetime:0}
 w.dashboardExample=empty
 go('renderLearning(dashboardExample)')
 assert(el('learnHistory').hidden)
 w.dashboardExample={...empty,saved:242,lifetime:244,
  runs:[{mode:'learn',n:42,stamp:1,original:[1124,1598,1861],adjusted:[1181,1724,1861]}],
  better:[['blue_hair',3,1]],worse:[['<img>',1,3]],paused:[['sky',1,0,9]],events:[[1,'sky','Paused',0,9]]}
 go('renderLearning(dashboardExample)')
 assert.match(el('learnHealth').textContent,/up 0.90/)
 assert.match(el('learnRanks').textContent,/blue hair · \+2/)
 assert.equal(el('learnRanks').querySelector('img'),null)
 assert.match(el('learnPaused').textContent,/sky/)
 assert.equal(el('learnGraph').querySelectorAll('i').length,2)
 assert.match(el('learnCompare').textContent,/65.9%/)
 console.log('Learning dashboard, health, history and paused tags passed')
 {
  const old=w.fetch,seen=[],answers=[]
  let started=false
  w.fetch=async(url,opts)=>{
   const d=JSON.parse(opts.body)
   if(d.action!=='quickReview')return old(url,opts)
   seen.push(d)
   if(d.op==='start')started=true
   if(d.op==='answer')answers.push(d.vote)
   if(d.op==='undo')answers.pop()
   const data=d.op==='image'?{image:'data:image/png;base64,AA==',face:'data:image/png;base64,AA=='}:
    !started?{}:{session:'qa',group:'Face and eyes',total:2,index:answers.length,
      tag:answers.length?'eyelashes':'blue_eyes',
      last:answers.length?{vote:answers.at(-1),tag:'blue_eyes',listed:false,score:.44}:null,
      report:answers.length===2?{images:5,counts:[[1,3,3],[2,3,3]]}:null}
   return {ok:true,headers:{get:()=> 'application/json'},json:async()=>data}
  }
  const dial=el('qrDialog'),key=(key,extra={})=>dial.dispatchEvent(new w.KeyboardEvent('keydown',{key,...extra}))
  await el('qrStart').onclick()
  assert.match(el('qrQuestion').textContent,/blue eyes/)
  assert.equal(el('qrLast').textContent,'')
  assert.equal(el('qrFace').hidden,false)
  assert(seen.some(d=>d.op==='image'&&d.next))
  key('ArrowLeft');key('ArrowRight');await tick()
  assert.deepEqual(answers,[-1])
  assert.match(el('qrQuestion').textContent,/eyelashes/)
  assert.match(el('qrLast').textContent,/44%/)
  key('Escape');assert(!dial.open)
  await el('qrResume').onclick()
  key('z',{ctrlKey:true});await tick()
  assert.deepEqual(answers,[])
  assert.match(el('qrQuestion').textContent,/blue eyes/)
  key('ArrowDown');await tick();key('ArrowRight');await tick()
  assert.deepEqual(answers,[0,1])
  assert.match(el('qrNotice').textContent,/After.*66.7%/)
  await el('qrUndo').onclick();assert.equal(answers.length,1)
  el('qrPause').click()
  w.fetch=old
  console.log('Quick Review, preload, advance, pause, resume, keyboard votes, results and undo passed')
 }
 const origGapNet=w.fetch
 let gapRequest
 w.fetch=async(url,opts)=>{
  const d=JSON.parse(opts.body)
  if(!['gapPlan','gapStart','gapPolicy'].includes(d.action))return origGapNet(url,opts)
  gapRequest=d
  const data=d.action==='gapPlan'?{rounds:2,targets:[{tag:'candlelight',group:'Lighting',page:1,positives:0,tests:3,misses:2}]}:{}
  return {ok:true,headers:{get:()=> 'application/json'},json:async()=>data}
 }
 go('renderBatch({})')
 assert(el('autoGaps').checked)
 el('autoGaps').checked=false
 await el('autoGaps').onchange()
 assert.equal(gapRequest.action,'gapPolicy')
 assert.equal(gapRequest.enabled,false)
 assert.equal(go("groupTag('spot_color')"),'Rendering')
 assert.equal(go("groupTag('chibi')"),'Rendering')
 el('gapRounds').value='2'
 await el('gapRefresh').onclick()
 assert.match(el('gapTargets').textContent,/candlelight.*2\/3/)
 assert.match(el('gapBudget').textContent,/40 posts/)
 assert(!el('gapRun').disabled)
 await el('gapRun').onclick()
 assert.equal(gapRequest.action,'gapStart')
 assert.equal(gapRequest.group,'Lighting + rendering')
 assert.equal(gapRequest.rounds,2)
 assert(!('links' in gapRequest))
 w.fetch=origGapNet
 await tick()
 console.log('Gap planner, budget and link-free start passed')
 const charFetch=w.fetch
 w.fetch=async(url,opts)=>{
  const d=JSON.parse(opts.body)
  const fixture={
   characterFind:[{name:'hero_(series)',count:50}],
   batchArchive:{preferred:'character'},batchArchives:{archives:[],lessons:4},
   characterManifest:[{post:1,role:'train',look:'A',caption:'hood'},{post:2,role:'holdout',look:'A',caption:'coat'}],
   characterFile:{content:'YWJj',ext:'png'}
  }
  if(!fixture[d.action])return charFetch(url,opts)
  return {ok:true,headers:{get:()=> 'application/json'},json:async()=>fixture[d.action]}
 }
 go("preferenceLoaded=false;renderBatch({preferred:'learn'})")
 assert.equal(el('batchMode').value,'learn')
 el('batchLinks').value='https://danbooru.donmai.us/posts?tags=hero_%28series%29'
 el('batchMode').value='character';el('batchMode').onchange()
 assert.equal(el('studyCharacter').value,'hero_(series)')
 assert(!el('characterOptions').hidden)
 el('studyCharacter').value='her';await el('findCharacter').onclick()
 el('characterHits').firstChild.click()
 assert.equal(el('studyCharacter').value,'hero_(series)')
 await el('archiveScan').onclick()
 assert.equal(el('batchMode').value,'character')
 assert.equal(el('studyCharacter').value,'')
 go("renderProfiles([{name:'hero',train:6,held:2,faces:4,ready:['A'],traits:['hood'],counts:{A:[6,2]},tested:2,hits:1,lookHits:1,wrong:0}])")
 assert.match(el('profileResults').textContent,/1 of 2/)
 go("refs=[];active=false;selectTraining('character');$('trigger').value='';selectTraining('style');$('limitMode').selectedIndex=0")
 w.File=File
 await go('prepareCharacter()')
 assert.equal(go('refs.length'),2,el('profileProgress').textContent)
 assert.equal(go('trainingTarget'),'character')
 assert.equal(el('trigger').value,'char_hero')
 const charZip=Buffer.from(await (await go('buildProject()')).arrayBuffer())
 assert(charZip.includes(Buffer.from('char_hero, hood')))
 assert(charZip.includes(Buffer.from('holdout/00002.png')))
 await go('prepareCharacter()')
 assert.equal(go('refs.length'),2)
 go("refs[0].characterScores={full:{}};refs[0].localMatches=[{score:.88,name:'hero',look:'A'}];$('scanView').selectedIndex=0;$('nameCut').value='80';renderNames()")
 assert.match(el('nameChoices').textContent,/Local · hero/)
 w.fetch=charFetch
 console.log('Character lookup, archive preference, local recognition and LoRA dataset import passed')
 // All workspaces share live controls. Simulate responses arriving off-tab.
 const tabs=[...w.document.querySelectorAll('#workspaceTabs button')]
 assert.deepEqual(tabs.map(t=>t.textContent),['Generate','References','Tagger','Learning','LoRA','Manga','Review'])
 const current=()=>w.document.querySelector('[role=tab][aria-selected=true]')
 const selectTab=i=>{
  tabs[i].click()
  assert.equal(current(),tabs[i])
  const visible=w.document.querySelectorAll('[role=tabpanel]:not([hidden])')
  assert.equal(visible.length,1)
  assert.equal(visible[0].id,tabs[i].getAttribute('aria-controls'))
  assert(!visible[0].closest('[hidden]'))
 }
 selectTab(0)
 w.scrollTo(0,355)
 const editor=el('scene'),prompt=editor.value
 const reference=go('selectedRef()')
 const tabFetch=w.fetch,tabRequests=[]
 let releaseScan
 const scanGate=new Promise(done=>{releaseScan=done})
 let batchChecks=0,finishJobs=false
 w.fetch=async(url,opts)=>{
  const d=JSON.parse(opts.body)
  const ok=data=>({ok:true,headers:{get:()=> 'application/json'},json:async()=>data})
  tabRequests.push(d.action)
  if(d.action==='learningDashboard')return ok(empty)
  if(d.action==='batchState'){
   batchChecks++
   return ok({active:!finishJobs,queue:{sources:[{site:'dan',start:1,tags:'sky'}],index:0,page:0,pages:1,mode:'test',scanned:1,checked:batchChecks,duplicates:0,skipped:0,learned:0,held:0,top:[],metrics:{},recent:[],issues:[],finished:finishJobs}})
  }
  if(d.action==='batchArchives')return ok({archives:[],lessons:0})
  if(d.action==='state')return ok({busy:!finishJobs,items:[],msg:'Background job'})
  if(d.action==='optMeasure')return ok({faceBox:[.1,.1,.6,.59]})
  if(d.action==='calibrated'){await scanGate;return ok({raw:{sky:.93},scores:{sky:.96}})}
  return tabFetch(url,opts)
 }
 selectTab(2)
 assert.equal(reference,go('selectedRef()'))
 const scanTask=go('scan(0)');await tick()
 assert(go('scanning'),el('scanMsg').textContent)
 selectTab(5)
 el('mgAction').value='Wait at the station';el('mgAction').oninput()
 releaseScan();await scanTask
 assert.equal(current(),tabs[5]);assert.equal(go('scans.get(selectedRef()).full.sky'),.93)
 selectTab(3)
 while(go('batchBusy||polling'))await tick()
 await go('batchAction("batchState")')
 while(go('polling'))await tick()
 await go('poll()')
 go('tabActivity()')
 assert(tabs[3].hasAttribute('data-working')&&tabs[0].hasAttribute('data-working'))
 for(const i of [4,1,2,5,0])selectTab(i)
 assert.equal(w.scrollY,355)
 assert.equal(editor,el('scene'));assert.equal(editor.value,prompt)
 assert.equal(el('mgAction').value,'Wait at the station')
 assert.equal(reference,go('selectedRef()'))
 assert(go('active && batchWorking'))
 finishJobs=true
 tabs[0].dispatchEvent(new w.KeyboardEvent('keydown',{key:'ArrowLeft'}))
 assert.equal(current(),tabs[6])
 tabs[6].dispatchEvent(new w.KeyboardEvent('keydown',{key:'Home'}))
 assert.equal(current(),tabs[0])
 go('stepWorkspace(1)')
 assert.equal(current(),tabs[1])
 await go('poll()')
 await new Promise(resolve=>setTimeout(resolve,2650))
 assert(batchChecks>=2)
 assert.equal(el('batchStatus').textContent,'Scan complete')
 assert.equal(current(),tabs[1])
 assert(!go('active || batchWorking || scanning'))
 assert(!tabRequests.some(op=>['run','pause','stop','batchStart','batchPause','batchResume','batchClear'].includes(op)))
 el('autoGenerateTags').checked=true
 const prevNegative=el('negative').value
 el('cut').value=35;el('tagFilter').value=''
 await go('scan(0)')
 assert.equal(el('scene').value,'sky')
 assert.equal(el('negative').value,prevNegative)
 assert.equal(current(),tabs[1])
 assert(el('scanMsg').textContent.includes('Sent to Generate'))
 el('scene').value='keep during batch'
 await go('scan(2)')
 assert.equal(el('scene').value,'keep during batch')
 el('autoGenerateTags').checked=false
 w.fetch=tabFetch
 console.log('Auto-import runs only on single full-image scans and preserves tab focus')
 console.log('Tab navigation, retained drafts, delayed scan, render and background batch polling passed')
 {
  const before=go('snapshot()'),id=go('workspaceID')
  go("workspaceID='a'.repeat(32);artistData={owner:workspaceID,images:10,scans:1,counts:{lineart:7,anime_coloring:6,sketch:2,eyelashes:8,candlelight:9,monochrome:5,sky:10}}")
  el('scene').value='landscape';el('lighting').value='daylight';el('style').value='lineart';el('negative').value='monochrome'
  el('promptMode').value='Danbooru tags';el('tagFormat').value='Underscores'
  const plain=go('base().positive')
  el('artistStudyUse').click()
  assert.equal(go('base().positive'),plain+', anime_coloring')
  assert.equal(el('style').value,'lineart')
  assert(el('artistApplied').textContent.includes('60%'))
  el('artistEyes').checked=el('artistLight').checked=true
  assert(go('base().positive').includes('eyelashes'))
  assert(!go('base().positive').includes('candlelight'))
  el('lighting').value=''
  assert(go('base().positive').includes('candlelight'))
  el('mode').selectedIndex=7
  assert(go('plans().every(p=>p.positive.includes("anime_coloring"))'))
  go("workspaceID='b'.repeat(32)")
  assert(!go('base().positive').includes('anime_coloring'))
  go("workspaceID='a'.repeat(32)")
  el('artistAuto').click()
  assert(!go('base().positive').includes('anime_coloring'))
  w.artistBefore=before;w.artistOwner=id
  go('workspaceID=window.artistOwner;resetArtist();apply(window.artistBefore)')
  console.log('Project artist opt-in, prompt filters, light priority, LoRA comparison and owner isolation passed')
 }
 {
  const original=go('snapshot()')
  el('density').value='Simple';el('density').onchange()
  el('hideManga').click()
  assert(el('mangaSwitch').hidden)
  go("switchWorkspace('lora');stepWorkspace(1)")
  assert.equal(current(),tabs[6])
  el('hideManga').click()
  el('density').value='Expert';el('density').onchange()
  assert(el('sampling').open)
  el('density').value='Advanced';el('density').onchange()
  el('guideNext').click();assert(el('guideHeading').textContent.includes('Artwork'))
  el('guidePrev').click()
  el('mode').selectedIndex=0;el('style').value='special test style';el('finalPreview').open=true
  go('update()')
  assert(el('finalText').textContent.includes(go('base().positive')))
  el('include_style').click()
  assert(!go('base().positive').includes('special test style'))
  assert.equal(el('style').value,'special test style')
  el('restoreInfluences').click()
  assert(go('base().positive').includes('special test style'))
  el('finalPreview').open=false
  assert(go("profileScore({Eyes:[0.3]},{Eyes:{values:[0.3]}})").startsWith('100 / 100'))
  w.restoreView=original;go("apply(window.restoreView);switchWorkspace('generate')")
  console.log('Workspace modes, Review shortcuts, visual scores, final prompts and training guide passed')
 }
 // Exercise the actual desktop project serializer without touching a user library.
 const persistence=fs.readFileSync('projects.js','utf8').split('async function showLibrary')[0]
 const report=await go(persistence+`
 ;(async()=>{
  const writes=[]
  localRequest=async (route,text)=>{if(route.startsWith('put/'))return true;writes.push(JSON.parse(text));return writes.length}
  committed=captureProject().text;readyProject=true
  for(const tab of spaceTabs){
   tab.click()
   await persistProject()
  }
  const untouched=writes.length
  switchWorkspace('lora')
  $('autoGenerateTags').checked=true
  $('trigger').value='changed_for_test'
  await persistProject()
  switchWorkspace('generate')
  await persistProject()
  const saved=writes.at(-1)
  $('autoGenerateTags').checked=false
  localRequest=async route=>route.startsWith('read/')?saved:route.startsWith('get/')?new Blob(['fixture']):1
  await readProject('b'.repeat(32),1)
  return [untouched,writes.length,currentSpace,val('trigger'),$('autoGenerateTags').checked]
 })()`)
 assert.deepEqual(Array.from(report),[0,1,'lora','changed_for_test',true])
 console.log('Tab-only switches preserve project revisions and saved edits restore their tab')
 await tick();assert.deepEqual(errors,[]);console.log('Blind check, cutoff, selection and frequency passed')
})().catch(e=>{console.error(e);process.exitCode=1}).finally(()=>w.close())
