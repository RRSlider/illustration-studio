apply(defaults,false);undo=null;selectTraining('style');refreshRefs();const initialModels=models().catch(e=>{if(!e.message.includes('Cannot reach ComfyUI'))note(e.message)});poll();scheduleRead(4000,poll)
const tours=[
 [
 ['pick','Choose an image','Run Setup Tagger once. Add a PNG, JPEG or WebP in References. Local files are analyzed on this computer without a Danbooru account.'],
 ['scanOne','Analyze the selected file','Choose Analyze reference for the entire image. For a closer look, select Eyes in Region, draw a box on the reference and use Analyze marked region.'],
 ['highOnly','Review suggestions','Start at 0.85, then try Standard to see more tags. A high score can still be wrong. Verify eye color, hair and expression yourself.'],
 ['scanTarget','Use the tags','Click only the tags you want. Copy them or pick a destination and choose Append selected. Keep lighting separate from style.']
 ],
 [
 ['postMode','Choose before you paste','Test only leaves your lessons alone. Check and learn stores a local correction after scoring.'],
 ['findArtist','Find an artist','Type two letters, then choose an artist by thumbnail and post count. Selecting a result adds its link. You decide when to start.'],
 ['batchLinks','Scan multiple pages','Search E-Hentai by title or add one public link per line. Clear Scan all E-Hentai pages to sample galleries. Choose Check and learn to keep lessons after closing Studio.'],
 ['postUrl','Paste one public post link','Pasting starts the check immediately. Studio requests a public original or sample from Danbooru. The prediction uses only the image.'],
 ['postReport','Compare the scores','Precision asks how many predictions match. Recall asks how many known labels were found. F1 balances both. The adjusted score excludes lessons from this same post.'],
 ['postMode','Test on a fresh example','Try Test only on another post. One result can be misleading. Corrections change future tag scores and leave generation weights untouched.']
 ],
 [
 ['pick','Prepare a fair test','Write down visible general tags before scanning. Use fresh images with no near-duplicates in your lessons. Keep your labels in a separate note.'],
 ['scanOne','Analyze the full image','Select the file and choose Analyze reference. A crop may leave out details in your list.'],
 ['truth','Check your labels','Paste the list in Blind check. Use underscores within tags and commas between them. Choose Compare tags. These answers stay in this project.'],
 ['reliability','Read the score ranges','Review how many predictions matched across labeled images. Add more examples before treating a score range as dependable.']
 ],
 [
 ['promptMode','Choose a writing mode','Choose Danbooru tags for autocomplete, or Free text to write naturally. Switching modes preserves your text.'],
 ['scene','Try a tag','Type purple_ey and use Tab to accept the first suggestion. Arrow keys and Enter select another match. Escape dismisses suggestions.'],
 ['suggestLight','Try lighting ideas','Enable Suggest lighting and describe the scene. Click a suggestion to add it to Lighting. Review existing lighting for conflicts.'],
 ['exportBtn','Save your setup','Save preset stores prompts and settings. Review the file for personal information before sharing.']
 ],
 [
 ['model','Connect ComfyUI','Start ComfyUI, refresh models and pick a checkpoint. The tagger works separately.'],
 ['seed','Control the comparison','Keep the checkpoint, seed, size and sampling fixed. Change one detail at a time.'],
 ['mode','Plan a style study','Choose Prompt comparison, enter one prompt addition per line and include a baseline. Review batch shows the planned jobs before you start.'],
 ['region','Compare matching regions','Add references, select a result and draw similar boxes on both images. Use the same scale for the eyes.'],
 ['facesFirst','Review both eyes','Emphasize faces gives extra weight to face and eye measurements. Check visible pupils, catchlights and lash shape yourself before choosing.']
 ]
]
tours.push([
 ['pick','Choose the training set','Add authorized originals. Images from the Danbooru link checker are never included automatically.'],
 ['trainTarget','Separate style and character','Choose one target. Each has its own captions and holdouts. Give each a distinct trigger and train separate exports on the same base.'],
 ['trainCaption','Review captions','Describe content that changes, such as hair color, expression and lighting. Add selected tags and fix mistakes. Train & next approves one image.'],
 ['keepHold','Keep examples aside','Hold out different images to judge the finished LoRA. Avoid near-duplicates of training examples.'],
 ['trainFamily','Prepare the GPU run','Choose the architecture of the target checkpoint. Use a small batch to start. Resolution and batch affect GPU memory.'],
 ['projectExport','Export privately','The project includes original images and a Python launcher. Run python train_project.py after extracting it to check your dataset. Actual training requires a separate trainer and a compatible GPU.']
])
$('tourTopic').add(new Option('Choose an online reference'))
$('tourTopic').add(new Option('Combine two images'))
tours.push([
 ['sourceLinks','Link a gallery','Use one supported URL per line. E-Hentai can index public pages. For nhentai, enter your key here in Studio.'],
 ['joinSource','Scan the index','Choose Add to active project. The page count grows as listings arrive. Stop import keeps the pages found so far.'],
 ['sourceMsg','Browse the pages','Choose a gallery and a page in Browse online above this message. Preview page loads the image. Use as reference adds it to the dropdown.'],
 ['pickVisual','Choose an image','This list contains imported images. A count of zero means you still need to select Use as reference or Add images.'],
 ['saveStyle','Keep your selections','Save style project includes selected originals. Save preset only saves generation settings. Finish the save dialog before closing.']
],[
 ['pickVisual','Select a scene','Choose the reference with the framing, setting and expression you want.'],
 ['assignScene','Assign the scene','Click Use selected reference as scene, then choose another image in Reference.'],
 ['assignPerson','Assign the character','Use a second image with a clear face and distinctive hair. This extracts visible traits and cannot guarantee identity.'],
 ['makeDraft','Review the draft','Build draft runs the local tagger. Read the appearance, setting, framing and lighting separately. Correct missing details before applying.'],
 ['scene','Check the result','Apply draft to editor changes the subject and any filled framing or lighting fields. Review batch shows the combined prompt before you start.']
])
$('tourTopic').add(new Option('Prepare captions overnight'))
tours.push([
 ['pick','Add reference files','Add a folder of originals or choose individual gallery images. Indexed pages alone are not part of the queue.'],
 ['cut','Check the cutoff','Try 35% for a first draft. Raise the cutoff for fewer tags. Run Setup Tagger once before this step.'],
 ['startPrep','Start or resume','Plug in and keep the computer awake. This drafts captions locally. Pause after an image and save the style project before closing.'],
 ['trainCaption','Review the captions','Remove incorrect tags. Use Train & next for accepted files. Keep examples aside with Hold out & next.'],
 ['projectExport','Transfer to the trainer','Save training project prepares a separate GPU job. It does not train weights on this computer.']
])
$('tourTopic').add(new Option('Optimize overnight'))
tours.push([['pickVisual','Select a target','Add several clear references or use a saved measurement profile.'],['optOpen','Choose Optimize','Choose Adaptive Prompt Optimization for tag feedback or try variations and CFG. Set time and batch limits. Choose Review overnight plan to confirm.'],['openCards','Review the results','Swipe right to keep and left to pass. Use Optimize and Swipe experiment to return to previous rounds.']])
$('tourTopic').add(new Option('Launch GPU training'))
tours.push([['projectExport','Export your reviewed dataset','Save a private training project, then extract the ZIP on the GPU machine.'],['trainPy','Identify the environment','Enter the Python executable in the training environment and all three paths on that machine.'],['buildCommand','Check before training','Prepare commands, run the dry check, then use the second command to train.']])
$('tourTopic').add(new Option('Mix character and style LoRAs'))
tours.push([
 ['refresh','Install the two files','Put the trained .safetensors files under ComfyUI/models/loras. Refresh models and choose a compatible checkpoint.'],
 ['lora','Art style','Select the rendering LoRA or None. Enter its trigger in the style trigger field.'],
 ['characterLora','Character','Choose the identity LoRA. Use its own trigger. Each slot has independent model and CLIP weights.'],
 ['compareMix','Compare the pair','Set up the four-way comparison to test the checkpoint alone, each file alone and both together. Keep trigger words out of the main prompt for this test.'],
 ['run','Review before rendering','Check the prompts and budget. For normal generation return Experiment to Single image and save the preset.']
])
$('tourTopic').add(new Option('Review references and results'))
tours.push([
 ['possibleNames','Confirm a character','Analyze a full image or marked face. Review names separately from visual tags. Confirm only a correct match.'],
 ['libraryTools','Organize the library','Assign a collection or compare likely duplicates. Use the thumbnail picker to search tags and captions.'],
 ['openParts','Vary the prompt','Lock identity and face details. Choose Vary for expression or lighting, then review the resolved prompts.'],
 ['datasetHealth','Check both training sets','Review holdout conflicts and frequent tags. Optional detection checks face and eye coverage.'],
 ['openCompare','Inspect the results','Filter by seed and compare up to four images against a reference. Use manual boxes or local detection, then rate the results.']
])
for(const [i,opt] of Array.from($('tourTopic').options).entries()){
 const b=document.createElement('button');b.textContent=opt.textContent
 b.onclick=()=>{$('tourTopic').selectedIndex=i;$('helpDesk').open=false;tourVisible(true)}
 $('goTours').append(b)
}
let tourStep=0,highlight=null
function showTour(){
 const group=tours[$('tourTopic').selectedIndex], [id,title,body]=group[tourStep]
 highlight?.classList.remove('tourTarget')
 highlight=$(id)
 showControl(highlight)
 for(let node=highlight.parentElement;node;node=node.parentElement)if(node.tagName==='DETAILS')node.open=true
 highlight.classList.add('tourTarget')
 $('tourTitle').textContent=(tourStep+1)+' / '+group.length+'   '+title+'.'
 $('tourCopy').textContent=body
 $('tourBack').disabled=tourStep===0
 $('tourNext').textContent=tourStep===group.length-1?'Finish':'Next'
 highlight.scrollIntoView?.({block:'center',inline:'nearest'})
}
function tourVisible(open){
 $('tourPanel').hidden=!open;$('tourOpen').setAttribute('aria-expanded',String(open))
 if(open){tourStep=0;showTour();$('tourTopic').focus({preventScroll:true})}
 else {highlight?.classList.remove('tourTarget');$('tourOpen').focus({preventScroll:true})}
}
$('tourOpen').onclick=()=>tourVisible($('tourPanel').hidden)
$('tourClose').onclick=()=>tourVisible(false)
$('tourShow').onclick=showTour
$('tourTopic').onchange=()=>{tourStep=0;showTour()}
$('tourBack').onclick=()=>{if(tourStep>0)tourStep--;showTour()}
$('tourNext').onclick=()=>{if(tourStep+1===tours[$('tourTopic').selectedIndex].length)tourVisible(false);else {tourStep++;showTour()}}
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&!$('tourPanel').hidden&&!document.querySelector('dialog[open]')&&e.target.tagName!=='TEXTAREA')tourVisible(false)})
