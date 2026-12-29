# Illustration Studio

This checkout is the experimental **Illustration Studio Dev** build. It uses separate app shortcuts, projects, optimization history, tagger data, model caches and output folders. ComfyUI and its queue are shared. The downloads below are for the published version.


A desktop workspace for reference images, local tagging, ComfyUI generation, side-by-side comparisons and manga layouts. Prepare and validate a LoRA dataset here, then train with a separate GPU environment. Overnight optimization compares prompt and sampling changes. It leaves model weights untouched.

**Development branch**

### Visual Profile 2.0

Open Generate → Artist study → Visual Profile 2.0. Study references again to upgrade earlier measurements. The same file replaces its measurements without adding a second sample. When three similar views are available, the comparison uses that group for eyes and face. Toggle view matching for a whole-profile comparison. A single detected eye can mean a wink, side view or occlusion. Set the expression under References and on the latest result to compare known winks or closed eyes. Mark missed regions manually.

The model estimates eyelid shape, dark and bright areas, cheek color, fine texture and face taper. These are image statistics. Missing regions reduce weighted coverage, and small or single eye detections carry less weight. Compare like views at similar coverage. No model weights change.

### Intelligent caption review

In LoRA, draft captions or enter one, then open Intelligent caption review. Use Next flagged image to check low scores, possible conflicts, duplicates and tags recurring in at least 80% of three or more non-holdout captions. Clear Flagged only to see unscored and high-scoring tags. Edit text to correct a tag. Editing the caption resets its approvals. Approve and Remove affect this target only by default. Train and Holdout assignments stay unchanged.

Enable teaching only for actual image facts. With it on, Approve and Remove also vote present or absent for the image in this computer’s tagger. Recheck clears a vote. Use the Tagger for missing tags or to undo a removed tag’s vote. Feedback can affect other projects. If a review expires, reanalyze the full image.

[Download Preview 2](https://github.com/RRSlider/illustration-studio/releases/download/v0.1.0-preview.2/Illustration-Studio-Desktop-preview.2.zip) · [Release notes and checksums](https://github.com/RRSlider/illustration-studio/releases/tag/v0.1.0-preview.2) · [Restore a release](#restore-a-release)

The desktop window has been tested on Linux. Windows x64 dependencies resolved for Python 3.12. Windows installation and launch still need a native test. GPU training and live dual-LoRA rendering remain unverified.

![Illustration Studio on first launch](docs/workspace.png)

## Backups and recovery

**Projects → Versions and storage** keeps two recent saves by default. Select up to 50 and pin named restore points outside this limit. Restore an older version as a copy. Cleanup releases unlinked image data older than a day for reuse by the database.

Desktop **File → Back up project** saves a private ZIP containing retained versions, referenced assets, named restore points and current Artist study findings. **File → Restore backup** imports a trusted backup under a fresh ID. A failed import rolls back. Model files, credentials, live jobs, device-wide lessons and separate optimization records stay on the original machine. Select or install the required models after transfer. Style and chapter ZIPs continue to work separately.

## Workspace tabs

Use the seven tabs across the top to move around the same project. A dot marks ongoing work. Changing tabs keeps the current drafts, selections, scroll positions and running jobs in place. Keep Studio open while it works. Switching tabs does not launch another render or give multiple jobs separate access to the GPU.

| Tab | What you can do |
| --- | --- |
| Generate | Edit prompts, choose a model, review a batch and browse results |
| References | Manage local images and galleries, compare results and build a two-image prompt |
| Tagger | Analyze an image or crop, draft tags and review gallery matches |
| Learning | Run batch scans, review learned corrections and manage character profiles |
| LoRA | Mix style and character weights or prepare a training dataset |
| Manga | Design pages and generate individual panels |
| Review | Compare faces, swipe, optimize prompts and open the Quality Lab |

Use **Simple** to collapse experiment controls, **Advanced** for the regular layout, or **Expert** to expand sampling, hardware and library controls. **Tools → Hide Manga tab** removes it from keyboard cycling. Existing shortcuts keep their numbers.

- **Project dashboard** summarizes your library, active model, learning settings and latest comparison. Scope labels distinguish project settings, individual experiments and lessons shared on the computer.
- **Generate → Final prompts** shows the exact planned text per seed. Mute individual fields or triggers without editing them. Turning off a trigger leaves the LoRA loaded. Turn off a mixer slot separately to remove its effect. The leader control reverts optimizer edits while the loaded text is unchanged.
- **Tasks** shows local queues, CPU and memory readings and available GPU memory where reported. A render estimate uses the last image speed. Pause queues takes effect between items. Gallery and learning priority applies after renders. File operations and external training have separate controls. Time budgets continue during a pause.
- **LoRA → Guided setup** walks through the dataset, hardware, training and evaluation. **File → Install LoRA** copies a trusted safetensors file into an existing ComfyUI models/loras directory. Choose a different filename if it already exists.

References, Tagger and LoRA share one selected image. Expand **Selected reference** on smaller screens. **Use in editor** takes an image prompt back to Generate. The desktop app opens a saved project on the tab used at its last content save. Changing tabs alone does not use a recovery revision.

In the desktop app, press **Ctrl+1** through **Ctrl+7** to jump to a tab or **Ctrl+Tab** and **Ctrl+Shift+Tab** to cycle. With the tab strip focused, use **Left**, **Right**, **Home** or **End**. Choose **Ctrl+N** for a separate workspace.

## Learning Dashboard

Open **Tools → Learning Dashboard**. Choose **Open batch learning** and run a Danbooru search with **Check and learn**. About one in five new images is reserved for evaluation. **Test only** saves no Danbooru lessons. Its independent checks can activate or roll back gallery adjustments. Single-post checks update the saved lesson count. The chart uses completed Danbooru batch passes only.

- Compare original and adjusted F1 within the same pass at the 35% cutoff. A higher score means better agreement with the supplied labels. Different artists and incomplete labels can change the results. Tag rankings count correct decisions gained or lost during the latest pass.
- At the end of a learning pass, Studio retests the final corrections on the held-out images. With at least 20 examples and 8 changed decisions for a tag, at least 90% wrong pauses that correction. New scans use the original score for that tag. A later qualifying pass with at least 90% right restores it. Open **Automatic rollback** for the decision log. Reanalyze previously scanned references to see new scores.
- The local database keeps the last 60 comparisons and active pauses across queue clears. The Danbooru rollback buffer clears at the end of a pass. A separate gallery audit keeps up to 500 recent test or held-out fingerprints with tag scores and label flags on this device. No images are added to the dashboard. Lifetime lessons start with the saved count at upgrade and include future saves even if you later forget a post. Earlier archives have no per-tag history.

## Gallery watchlist

In **Tagger → Gallery watchlist**, add required title words, an optional exact phrase and comma-separated exclusions. Each saved search checks the first 1–20 public E-Hentai result pages every 1–168 hours. Initial matches form a silent baseline. New gallery IDs trigger a badge. Updates to the same ID do not count. Only matches inside the chosen depth and visible to the public search are discoverable. Search words go to E-Hentai. Exclusions and saved titles stay local.

Choose **Match all gallery pages**, **Notify only**, **Artist study** or **Caption drafts**. The last two queue previews of newly discovered galleries when Dev is open and the batch queue is empty. Export and clear a finished batch to allow the next one. Use **View matches → Use in batch** to scan existing galleries manually. Watchlist page matches follow the gallery learning setting below.

Checks resume on launch. On Linux, optionally run `sh enable-title-watch-linux.sh` after installing Dev for title checks while signed in with Studio closed. The user timer polls for due watches every five minutes. Stop it with `systemctl --user disable --now illustration-dev-titles.timer`. Pause individual watches inside the app.

## Page matches

Open **Tagger → Page matches**. Paste a public E-Hentai gallery link or use **Pick from watchlist → View matches → Match pages**. New watches default to matching all accessible preview pages on new gallery IDs. The initial baseline stays unqueued. A notify-only watch can be switched to page matching without resetting that baseline. Background title checks can find galleries while the app is closed. Image analysis needs Dev running. The queue resumes on launch, yields to active batch work and checks memory, temperature and power between pages. Pause or remove individual jobs here.

E-Hentai batch scans also match the pages they analyze. Gallery links added to a project queue whole-gallery matching by default. Uncheck the import option for index-only browsing. Site access limits can interrupt a job. Unavailable individual pages may be skipped.

Each mapped gallery tag needs independent pixel evidence. Supported visual namespaces and aliases map to the local tagger vocabulary. Artist, character, language and unsupported labels stay separate. Scores use saved Danbooru corrections at scan time. A score of 65% suggests a match and 35% begins the review range. The model cannot attribute a tag to a particular person. A missing score means the model did not report it above the 5% floor.

Search comma-separated terms to require every tag on a page. In All pages, a text search selects suggested or confirmed matches. Use Needs review to find uncertain tags. Confirm, reject, swipe or reset a page decision. The override survives rescanning identical content. Reviews stay local to each page unless you enable gallery learning. Export filtered pages to JSON for full scores, decisions and unsupported labels.

### Learn from galleries

Open **Tagger → Page matches → Learn from galleries**. The choice applies across projects, including previously matched pages and new watchlist matches.

- **Off** is the default. It removes all gallery adjustments while keeping page decisions.
- **Reviewed only** applies small adjustments for your confirmations and rejections. Reset removes the decision. Removing a gallery also removes its contribution.
- **Reviewed + automatic** also considers supported gallery labels with at least 95% raw model score on three distinct images. Each automatic vote has one tenth of a review's weight, capped at 1.5 votes per tag. Repeated copies count once. Explicit decisions on an image take priority.

Use **Learning → Test only** or **Check and learn** on new Danbooru batches. Automatic votes wait for 20 independent checks including five scores for the tag. Manual reviews can affect scores before these checks. Studio excludes identical gallery training fingerprints and Danbooru lessons from the audit. It compares the same images with and without each gallery adjustment. More mistakes at 35% or higher mean squared error with at least five scores disables the adjustment. New evidence can restore it. Review the status here or in the Learning Dashboard. Danbooru labels can be incomplete, so the audit cannot guarantee improvements on other artwork.

Updated scores appear on future full-image scans and newly analyzed pages. Saved matches show their last scan. The Danbooru benchmark stays separate. No model weights are changed.

The local page library retains titles, gallery links, image fingerprints and match records across batch clears. Remove a gallery from Page matches to forget it. Only the last 48 thumbnails are cached in memory. Load preview retrieves the remote page again and checks its fingerprint.

## Character Learning

1. Open **Tools → Learning Dashboard → Character profiles → Start a character study**. Archive a completed batch first if the queue is occupied. Type part of a name and choose **Find matching character tags** to look it up on Danbooru.
2. Select the exact character. Leave Source links blank to search solo posts across ratings, or supply a filtered Danbooru search containing that tag, or individual post links. Use a filtered search and an appearance group name for a distinct outfit. Group names label the examples you supply and do not filter the search. Scan specific looks first because repeated posts and identical files are skipped.
3. Choose the page count and **Start scan**. Studio requires the exact character tag and a solo label. If an outfit also has its own character tag, include that tag in the search and use it as the exact appearance group name to allow that second tag. It stores local features, captions, post IDs and fingerprints. About one in five images stays out of the profile. Three training examples in one appearance group enable suggestions. Aim for varied poses, backgrounds and artists. Add more examples with the same name to extend the profile.
4. Open **Character profiles** to review counts, common traits and held-out matches. Scores compare normalized tag predictions and color distributions against the average for each appearance group. When available, the desktop detectors add face, eye color and face-crop tag features. The closest group represents each identity. Held-out results count the top match at 0.70 or above, with other learned characters as competitors. A small test or one character gives limited evidence. This updates local profiles independently of general tag corrections and leaves the base models unchanged.
5. Try an unrelated local file with **Analyze reference → Possible characters**. Move the score cutoff to 0.70 for comparison with the dashboard. Review the suggestions and confirm a name before including it in prompts. Reanalyze after adding examples or forgetting a profile.
6. For a LoRA, open a separate project and choose **Character profiles → Prepare a character LoRA dataset**. Select an appearance and import limit. **Import for LoRA** retrieves the images again, checks their fingerprints and adds the matched images with draft captions, roles and a suggested trigger. Repeating the import skips existing entries. **Review and export** opens the character training editor. Check rights, captions, duplicates and the split before exporting the private training ZIP. Model training requires a separate compatible trainer.

Profiles remain on this PC when a queue is cleared or archived. **Forget profile** removes the stored examples and local matcher for that name. Existing archives and project references remain independent.

## Batch learning in Dev

Use **Find a Danbooru artist** under **Learning → Batch learning**. Typing two or more characters sends the name to Danbooru. Suggestions use artist tags, with post counts and general-rated thumbnails where available. A missing thumbnail does not prevent selection. Use the arrow keys and Enter or click a result. The selected artist link is added without starting a scan. The scan covers accessible posts across ratings. For a narrower search, paste a filtered search link instead.

**Archive completed scan and start fresh** keeps the previous predictions locally for JSON download. It leaves lessons intact and remembers the last scan action across restarts. The lesson counter shows how many saved corrections are available in Dev. Test only saves no corrections. Check and learn persists each accepted lesson locally between launches. The scanner skips deleted posts and missing public images, and can use a public sample if the original is missing or too large. Tiny thumbnails are for the picker only.

Open **Learning → Batch learning**. Run Setup Tagger once if the model is missing. Paste up to 50 public links, one per line. Try **Test only** with two pages. Each link starts on its own page and scans up to 100 pages per pass. Results can move when sites receive new posts. Watch repeats your chosen range every six hours while open. Pause and resume are available between items. On restart, reopen the panel and resume manually.

- Danbooru searches, artist profiles and individual posts support testing or learning. Check and learn reserves roughly 20% of new images by fingerprint and scores those against supported general tags. The comparison uses the current corrections at each step, so it is an online estimate. Previously learned images are excluded.
- Rule34.xxx searches and posts use the [official API](https://api.rule34.xxx/) with your user ID and API key. Enter them in Rule34.xxx access each time you start or resume. Site tags are compared by exact overlap only.
- Public E-Hentai gallery links use accessible preview images, one index at a time. Gallery tags are never treated as image labels. Site access restrictions, bandwidth limits and unsupported files may interrupt a scan.

In **Learning → Batch learning → Search E-Hentai by gallery title**, search once with optional phrase and exclusion filters. **Scan all pages** opens Page matches. **Add to batch** fills Source links. New gallery batches scan from the first image through the end unless you clear **Scan all E-Hentai pages**. Existing saved limits stay in effect. The search depth limits title results only.

### Use Artist study in future generations

In Desktop Studio, open **Learning → Batch learning → Artist study**. Enable **Automatically use Artist study** to include findings in new Generate prompts for this project. Each completed pass saves visual tag counts to the project that started the scan. Archiving leaves those counts in place. To link an older or unassigned scan, choose **Archived predictions → Use in this project**. Importing the same archive twice counts it once. New linked scans deduplicate exact image bytes across passes. Older studies may have only aggregate counts or source IDs. Their overlaps cannot always be identified.

For optional visual study, enable **Measure visual style** before scanning or choose **Generate → Artist study → Visual profile → Study references**. The latter uses the filtered reference set. Missing face and eye detections are reported through the sample counts. Hair uses a marked region or an estimate above the face. Measurements of color, edges, proportions and shading are approximate. Sliders weight comparisons and rank free-text cues. Lighting starts at zero. Measured cues need at least two samples and a free slot after recurring tags. **Compare latest result** records a score and compares previous results with matching settings and profile. Prompt differences can affect scores. These are descriptive measurements, not proof of training gains.

Open **Generate → Artist study** to see additions, change frequency and tag limits, or switch it off. The default adds up to four rendering tags found on at least two images and 30% of studied images. Percentages describe frequency. Exact tags already present in positive or negative prompts are skipped. Eye details are optional. Lighting is optional and only fills an empty lighting field. Review the actual prompt before generation. Manual prompt fields, queued jobs, Quality Lab tests and LoRA weights stay unchanged.

New projects and copies start without findings. Unassigned watchlist scans stay separate. Forgetting findings clears the project's counts, including for previous revisions. Saved archives remain available. A running study can add findings again after its next pass.

Artist study counts recurring predictions. To reuse an E-Hentai style, pick representative pages under Gallery links, choose **Use as reference**, then **Analyze all references** in the tagger. In **Across analyzed images**, select recurring rendering tags. Choose **Append selected tags to → Style** and **Append selected**. Repeat separately for lighting. Save the prompt for later generations. Prepare captions and Save predictions export a JSON review list with source IDs, link numbers, draft captions and confidence scores. No images or model weights are exported. Scores use a fixed 35% cutoff. Dev shares one queue across projects. Its local tagger database stores links, IDs, fingerprints, predictions and progress until you clear the queue. Learned corrections stay separate. Use one Dev instance per scan.

## Automatic desktop updates

Installed Dev shortcuts check the public RRSlider/illustration-studio development branch on startup and every six hours when idle. This trusts code pushed to that branch. The updater verifies a fixed list of runtime files against the commit tree and runs an offscreen startup check before staging a new build. Close and reopen to use it. No update interrupts an active window. Use **Updates** to pause, check manually or return to the previous build at next launch. Preview 2, models, Python dependencies and projects are outside this updater. Changes requiring new dependencies or a new launcher may require rerunning the installer. Source checkouts do not auto-update.

## Hardware & performance

Open **Canvas → Hardware & performance**. On first use for each device, Studio times 20 basic feature extractions on a synthetic image after warming up. It reads the active ComfyUI device and up to 32 recent local jobs. Re-run the benchmark after changing backend options. It never submits an image. Without Pillow and NumPy the image timing is unavailable.

**Auto** selects Eco on battery or Conservative for CPU rendering and low-memory systems. Other tiers use available hardware capacity. **Custom** sets a minimum available RAM threshold, CPU temperature limit and tagger thread cap. Save changes on this PC. The active profile checks available readings before each submission, waits for recovery, and leaves in-flight jobs alone. Windows reports power and memory. Linux can also report CPU temperature. Missing sensors are skipped. This cannot guarantee a model will fit. Overnight study safeguards still apply. ComfyUI owns rendering threads, offloading and GPU use.

Timing history stores up to 128 successful single-image jobs per device in the Dev performance directory. It includes job IDs, model, sampler, dimensions, steps and duration. No prompts or images enter that history. Estimates use median time per step for the same model, sampler and dimensions. Earlier jobs may have used different backend settings. Turn off timing updates to freeze the sample set between benchmarks. The tested size and step count are optional and can be undone.

The desktop project library separately checkpoints regular batch plans, including prompts. After a stop or interruption, reopen the project to review or dismiss unsubmitted plans. Check ComfyUI for the last attempted image. Studio excludes it from automatic recovery to avoid duplicate renders. Overnight studies use their existing Resume control.

## Desktop setup

Extract the whole archive. Use 64-bit Python 3.12 with pip and venv. Setup needs internet to install Qt and the local detection tools. See [detector details](#optimize-overnight) for the model sources.

| System | Run once in the extracted folder | Then open |
| --- | --- | --- |
| Windows x64 | Double-click **Install Desktop Windows.bat** | **Illustration Studio Dev** in Start |
| Linux x64 | Run `sh install-desktop-linux.sh` | **Illustration Studio Dev** in Applications |

For image tagging, run **Setup Tagger.bat** on Windows or `sh setup-tagger-linux.sh` on Linux once. Start with **References → Add images** and **Tools → Image tagger**. For generation, start ComfyUI on this machine on port 8188, install a compatible checkpoint and click **Refresh models**. Use **Quick tour** to walk through a task.

## Desktop projects and recovery

Open **Projects** or press Ctrl+O. Name the project and choose **Save now**. Ctrl+S saves without opening the library. Editing starts local autosave. Look for the saved time, especially after a large import. **Save a copy** switches to an independent project. To open a different saved project while editing, use Projects and choose Open. Studio keeps your current work in its window.

- The workspace includes reference originals, crop boxes, analysis, captions, training settings, prompts, model names, results, favorites, notes, the active manga chapter and its panel images. New desktop results go to the requesting project. The render queue, tag calibration and optimization history are shared locally. The project remembers the selected experiment by ID. Model weights, remote gallery page caches, API keys and running jobs are excluded.
- Studio checks for changes about 1.3 seconds after interaction and again every 12 seconds for background edits. Closing normally requests one last save. After a crash, use **Recover** on the last complete revision. **Open or interrupted** may mean another window is still using the project. Close it first. **Previous as copy** opens the preceding revision separately. A stale window cannot replace a newer revision. Use Save a copy if edits conflict.
- Work since the last successful save can be lost. Large collections require extra local disk space. Each image and the separate project metadata record have a 64 MiB limit each. If saving fails, leave the window open, fix the issue and retry. No render or training run is restarted by recovery.
- The local library is under `~/.local/share/illustration-studio-dev/projects` in your home directory on either OS. It contains private, unencrypted originals. Close Studio before backing up that directory. Keep backups separate from the public code. Delete removes all versions of that project from the library. Original files and separate engine outputs remain. SQLite may retain free space for reuse. For portable exports use the style project, preset, chapter and individual result downloads.

## Review references and results

Choose **Quick tour → Review references and results** to find the five controls. Nothing starts a render until you approve the batch.

1. **Tools → Image tagger → Possible characters.** Run Analyze reference, or draw a face box and choose Analyze marked region. Each view shows up to three local predictions from 2,751 character labels. Set a separate cutoff or dismiss all guesses. The starting threshold of 0.80 is a filter, not an accuracy claim. Confirm one identity for the reference, then opt in with Include these names to use it in prompt text. Recognition is limited to the installed model’s vocabulary. Multi-character scenes may require separate face crops. Rescan older projects to obtain scores.
2. **References → Organize references and check duplicates.** Assign a collection to the selected image. Search thumbnails by collection, caption, confirmed identity or full-image tags. Try `portrait, blue_eyes, -smile`. Saved searches appear as search field suggestions in desktop projects. Review similar images compares file hashes and small grayscale patterns locally. Swipe right for Same image, left for Unrelated, or choose Alternate to preserve a useful variation. Previous revises a decision. Review up to 200 pairs per pass. Similarity can miss crops and misclassify similar compositions. No files are deleted or moved.
3. **Design the shot → Prompt builder.** Load editor text or the current image draft. Check the automatic categories, then lock the details that should stay fixed. Choose Vary for any other row and separate alternatives with a vertical bar. Variation seed controls text choices. Image seed stays fixed. Preview up to 16 distinct prompts, use the first in the editor or review the batch. Locks apply inside the builder and do not guarantee pixel consistency.
4. **Tools → Prepare LoRA → Dataset health.** Check both targets before exporting. Review cross-target holdouts, repeated images, missing captions, dominant tags and limited expression or angle evidence. The optional detector checks the largest face and available eyes per image. Use a numbered link to inspect a reference. Rerun after edits. Findings are advisory. Untagged images can make coverage look sparse.
5. **Results → Compare faces.** Choose a reference and filter by seed. Compare up to four results. Detect faces and eyes locally, or draw boxes in References. Manual boxes take precedence. Switch the shared view and zoom together. Differences show result minus reference on scaled visual measurements. These are not identity scores. Rate identity, style and expression independently. Save ratings exports a private JSON file including filenames. Desktop projects retain ratings per reference.

Keep the GPU and tagger idle when running optional face detection. Desktop autosave stores review data locally. Browser sessions require manual exports. A style ZIP carries per-reference annotations, not the full desktop workspace.

## Train separately and mix at generation time

1. In **Tools → Prepare LoRA**, choose **Art style**. Assign examples with diverse characters and settings that share the rendering style. Caption what varies and reserve some unseen examples as holdouts. Give the style its own trigger and export the style training ZIP.
2. Switch **Training target** to **Character**. The same library now has an independent set of assignments and captions. Choose one identity in different poses, expressions, outfits and, where possible, different art styles. Use a separate trigger. Export the character training ZIP.
3. Extract the ZIPs to different directories. Follow **Run LoRA training on a GPU machine** once per export. Use the same compatible base checkpoint for both. Each export launches an independent sd-scripts run. The distinction comes from your training images, captions and triggers. If the character always appears in one visual style, the character LoRA may also learn that style.
4. Find the trained files under each project's runs directory. Copy the chosen studio_style and studio_character weights into ComfyUI/models/loras. Give them distinctive filenames before adding more pairs. Click **Refresh models**, then **Tools → LoRA mixer**. Select either file or both. Existing single-LoRA presets use the style slot.
5. Enter trigger words in the mixer. Leave them out of the main prompt so toggling a slot can remove the corresponding trigger. Studio applies the style first, then the character, to the same checkpoint. Each has its own model strength and CLIP strength. The bundled training launcher trains the U-Net only, so its files have no text-encoder changes to scale. Other LoRAs can include CLIP weights.
6. Use **Set up four-way comparison → Review batch** for four same-seed images. Compare the checkpoint alone, style, character and combined results. Use the separate strength sweeps to vary one model weight while keeping the other fixed. Return to **Single image** for ordinary use. Save a preset to reuse a mix.

The desktop project and style archive retain both training setups. The weights stay in ComfyUI. Keep holdouts out of both training sets for a fair evaluation of the combined result. Studio checks filenames and duplicate selections. Verify checkpoint compatibility yourself.

## Adaptive LoRA Training

Open **LoRA → Prepare a LoRA project → Adaptive LoRA Training**. Enable it separately for style or character. Use at least two distinct holdouts with visible eyes. In export order the last holdouts are reserved for a single final evaluation with different seeds. Earlier holdouts guide selection. Use several examples per split when possible. Exported adaptive runs use automatic detection. Manual box overrides are available in the desktop Quality Lab.

Try Quick before a long run. Balanced allows 10 rounds or 8 hours, stops after three rounds without a one-point gain and keeps the best three eligible files. Set several prompts to cover different scenes. The runner uses the same prompts and seeds across candidates. It changes one setting group at a time, starting from the best recipe by default. Permitted changes include extra detected crops, filtering similar compositions and deduplicating or reversing caption tags. Changes apply to temporary training copies only. Each retry starts from the original base checkpoint.

Extract the private ZIP on a CUDA machine with sd-scripts and ComfyUI. Start ComfyUI locally with an empty queue and choose a checkpoint inside models/checkpoints. Install Pillow, numpy and onnxruntime in the trainer environment. Follow the GPU guide for the check and start commands. The check downloads verified detectors. The runner requests model unloading between rounds and temporarily stages each candidate under models/loras. Keep the queue dedicated to this run. A preview already submitted may finish after the time limit.

Open **report.json** from the adaptive run folder in the same Studio panel. Only the highest-scoring eligible files are kept across rounds. Check the final score before relying on the winner. A failed final check never triggers retuning. Resume repeats an interrupted round from scratch with unchanged inputs. A completed run stays closed. Turn off resume to start fresh.

## LoRA Quality Lab

Open **LoRA → LoRA Quality Lab** to compare saved steps from a training run. Choose the training target in **Prepare a LoRA project**. Assign several original images to **Hold out** before training. Aim for three or more distinct, sharp faces with visible eyes. Keep the training files assigned as well so Studio can check for suspiciously similar layouts.

- **Render installed LoRAs** uses weights installed in ComfyUI/models/loras. Refresh, select files from one run and optionally include the base model. Select the training base in Generate. The lab uses the active target's mixer strengths and runs each candidate alone. Trigger priority is lab override, training trigger, then mixer trigger. The base control gets the same prompt text. Two prompts with two seeds and three LoRAs plus the base make 16 images. Include a novel scene to check consistency across prompts.
- **Compare existing sample images** works without installed LoRAs. Name each checkpoint and select equally sized groups of PNG, JPEG or WebP files. Match the prompt, seed, resolution, sampler and strengths for corresponding files before importing. Name the files in matching order, for example 01.png and 02.png in each folder. Studio cannot verify how they were generated.

Studio builds regional profiles from the usable holdouts. It compares contrast, saturation, color, edge density, detail, highlights, proportions and a coarse layout of light and dark areas. It estimates upper eyelid darkness, highlight coverage, central shading, relative eye size and spacing. It measures detected eyes separately and gives the weaker eye extra influence. Default weights are 55% eyes, 35% face and 10% full frame. The largest detected face is used unless a manual region is available. Use References to correct a region and **Rescore** to reuse the samples with current weights and holdouts.

Scores are heuristics on a 0–100 scale. The rank combines 80% mean and 20% lowest sample score. Missing regions score zero. A candidate needs at least 75% usable samples. Possible copies and frequent repeated layouts exclude it from the recommendation. Similar layouts can be coincidental. Studio needs two eligible candidates and at least one point of separation. Small sets and inconsistent wins produce a tentative pick. Inspect the eye crops, review the score for each prompt and check identity, anatomy and prompt adherence yourself.

The desktop project keeps the latest comparison and results. **Export report** saves JSON with filenames, scores and available generation settings, including prompts. **Load pick in mixer** selects only the winning installed LoRA, leaving files untouched. Undo settings restores the prior mix. The lab never starts training or deletes checkpoints.

## Reuse prompts

Choose **Tools → Save prompts** for a JSON file with subject, framing, lighting, style, negative text and style variants. **Tools → Open prompts** loads those fields. Framing and lighting become Custom. Model, sampler, dimensions and seed stay unchanged. Use Undo settings to revert. Presets include generation settings too.

1. Add an image in References and select it. Open **Tools → Image tagger** and choose **Analyze reference**.
2. Expand **Prompts from this image**. Choose tags individually or use all visible predictions. Review and edit the four positive fields. Changing the selection refreshes the draft.
3. **Save image prompts** saves just the four positive fields. **Use in editor** applies them immediately. Both preserve the editor's negative prompt when loaded. Empty positive fields replace existing text.
4. Optional character and series names can be entered manually or loaded via **Import Image2Prompt JSON** from [damoncao's structured output](https://huggingface.co/damoncao/Anime_Image2Prompt). Studio reads general_tags, character_tags and copyright_tags arrays locally. Enable **Include these names** to use them. Importing a JSON file requires no additional model.

**Teach from this image** is available after **Analyze reference**. Search for a scored tag, including predictions below the display cutoff. Mark **Correct** or **Incorrect**. Use **Reviewed only** to find previous decisions and **Undo** to remove one. Reanalyze after reopening a project to retrieve reviews. Studio stores a fingerprint of the normalized preview, tag and vote in the local learning database. Repeating a vote on that preview replaces the original. Unreviewed tags remain neutral.

**Add missing tag** accepts one label at a time. Start typing for local Danbooru autocomplete or enter your own tag. **+ Draft** adds it to the current prompt. Confirmations and rejections save a small visual description made from predicted tags, colors and their approximate positions. Undoing the last vote for an image deletes that description. Existing reviews from earlier versions need a fresh review to create a visual example.

With learned corrections on, analyze another full image and expand **Teach from this image**. Similar examples can suggest missing labels, including custom ones. Confirm or reject them to refine the memory. Similarity is a comparison with reviewed examples, not a calibrated probability. The tagger can confuse similar compositions and colors. Suggestions require review and never enter Generate automatically.

Votes gently adjust scores for that tag across projects on future full-image Tagger scans with **Apply learned corrections** enabled. The adjustment is bounded and respects paused tags. A vote may leave a tag on the same side of the cutoff. Reviews leave the current draft, Danbooru benchmark, model weights and LoRAs unchanged.

**Send draft to Generate after Analyze reference** starts off and is saved with desktop projects. Only a completed single full-image scan can transfer its draft. Nonempty fields overwrite their counterparts. Blank fields and the negative prompt keep their previous values. You stay on your current tab. Generate edits made during analysis cancel the transfer. Use **Undo settings** in Generate to revert. Crops, bulk scans, review clicks and Image2Prompt suggestions never auto-transfer.

For a second opinion, expand **Image2Prompt** in the Tagger tab. **Install** downloads [Anime_Image2Prompt](https://huggingface.co/damoncao/Anime_Image2Prompt) (Apache 2.0, revision 640f50c0, 4.43 GB plus dependencies). Studio checks each downloaded file against a pinned SHA-256. It reuses a compatible local ComfyUI CPU environment or installs a separate CPU runtime. To use an existing PyTorch and Transformers environment with CUDA, set STUDIO_IMAGE2PROMPT_PYTHON to its Python executable before launch.

Choose **Analyze with Image2Prompt** on one reference. The image stays local. Allow several minutes and close other heavy workloads on low-memory PCs. CPU inference can use quantized weights. Results may differ from the original model. Tap individual suggestions to append them to the current draft or save the JSON. Review character and series guesses carefully. These predictions have no confidence scores and do not update Test & Learn or train a LoRA.

For a full-image scan, expand **More framing, lighting and rendering suggestions** in the prompt draft. Each field has its own minimum score for extra suggestions, initially 15%. Review low scores before tapping to append. These controls leave the main cutoff and subject alone. The list uses the same learned corrections as the subject when enabled. Run **Analyze reference** again after new lessons. Marked face size, contrast, color and dark pixel hints are separate estimates and do not use learned corrections. Unsupported concepts may still require manual wording.

In Danbooru mode, filter Suggestions by General, Characters, or Series & franchises. The offline list supplies names and spelling. Likeness depends on the generation checkpoint and any compatible LoRA. Character suggestions have their own review step. Series names require confirmation from another source.

## Optional browser launchers

These scripts open the web interface in your browser. Skip them if you installed the desktop app.

| Task | Windows | Linux, from the extracted folder |
| --- | --- | --- |
| Install optional tagger once | Setup Tagger.bat | `sh setup-tagger-linux.sh` |
| Open the tagger | Start Tagger Windows.bat | `sh start-tagger-linux.sh` |
| Open the full workspace | Start Windows.bat | `sh start-linux.sh` |

Use only one launcher at a time. Both open the same local app. Leave the terminal running and use Ctrl+C to stop it. If a browser does not open, use the private local URL printed in the terminal. Studio checks for local ComfyUI, which is only required for generation. See [the full guide](START%20HERE.md) for workflows, prompt autocomplete and reference scoring.

## Try your own art

1. Add a PNG, JPEG or WebP in References. Open Tagger and choose Analyze reference. You can also mark an eye or face and analyze the crop separately.
2. Start with High scores, then use Standard to see less certain details. Read tags as suggestions. Click the ones to keep and copy them or append them to a prompt field. Lighting and setting have their own groups.
3. To evaluate unseen images, prepare complete general tag lists before seeing predictions. In Blind check paste each list after scanning the corresponding image. Use underscores within tags. The local label report groups predictions by score and shows the fraction in your lists. Local answers stay in memory and never teach the model.

### Lighting, rendering and Danbooru metadata

The local WD tagger runs a second pass on a centered detail after trimming white borders. It combines evidence from both scales for selected lighting and rendering tags. Contrast, edges, color, warm shadows and rim brightness can strengthen a related model prediction. The second pass adds CPU work. Character and subject tags keep their full-frame scores. Thin borders, white backgrounds, off-center details and missing tags can affect results.

Post checks, imported Danbooru JSON and automatic scans accept supported visual metadata such as `watercolor_(medium)` and `traditional_media`. Single post reports and batch exports separate visual metadata from other metadata. Resolution, moderation and file attributes are for reference only. The tagger never receives the source labels as input.

## Automatic gap learning

In **Learning → Find learning gaps**, select a focus and a round budget. The default balances lighting and rendering in four searches. Each search reads up to 20 public general-rated Danbooru posts. The preview is local. **Start automatic learning** sends only the selected tag searches and normal post requests. No account, prompt, local image or project name is needed. Finish and archive any prior scan first.

The planner ranks a curated set of supported visual tags. It prioritizes fewer than 20 usable positive lessons, high miss rates on held-out labels at a 0.35 cutoff and paused corrections. It rotates previous searches and remembers the next page for each tag. Existing saved votes inform coverage. Per-tag held-out miss counts start with this version. The results reflect the examples sampled and do not measure overall accuracy.

Every round uses Check and learn, with roughly one in five images reserved by fingerprint for evaluation. Studio recalculates the next searches automatically and stops at your round limit. Use the usual batch controls to pause, resume or archive. The report separates total checks from usable positive examples. Labels that the model scores below 0.05 cannot contribute a correction. Alternate targeted scans with diverse test-only scans to check for regressions.

## Check a Danbooru link

Select Test only for evaluation or Check and learn for a new example. **Pasting starts the request immediately.** Only public HTTPS danbooru.donmai.us/posts/ links with an accessible original JPEG, PNG or WebP are supported. The original must be a still image within 25 MB and 40 megapixels. No login cookies are used. Respect access limits and image rights.

The tagger receives pixels only. Studio compares its output to general tags, separately listing unsupported labels. The report uses original scores and corrections learned before the current check. Duplicate post IDs and byte-identical files are excluded from their own scores and counted once. Forget this post reverses its saved lesson. Recompressed copies and near-duplicates may still overlap.

Learning is experimental. A labeled candidate contributes 1 minus its raw score. An unlisted candidate contributes minus 0.35 times the score because labels can be incomplete. Per tag, the sum divided by (4 + 0.2 × number of observations) shifts the log odds, normally bounded to ±0.8. For lighting and rendering, Studio can admit a weaker band down to 0.08 if the initial correction is positive and at least four labeled examples and 65% agreement support that band. Paused tags receive no correction. The standard evaluation cutoff stays at 0.35. These are heuristic choices. Predictions below 0.05 are unavailable. Corrections cannot introduce new vocabulary, update model weights or train a LoRA. New full-image scans use the current profile. Cached scans keep the corrections from scan time. Use Analyze reference to rescan. Crop scores stay raw.

Use separate examples for learning and testing. A high score is not a calibrated probability. Compare precision, recall and F1 across new images with a fixed cutoff before deciding whether corrections help. Post labels reflect individual contributors and may omit visible features.

## Data and dependencies

- Local images are analyzed through a loopback server. No image is sent to a remote inference service. A pasted link contacts Danbooru and its CDN. Setup contacts Python package hosting and Hugging Face.
- The optional setup installs Pillow, NumPy and ONNX Runtime in a private environment. It fetches a pinned 379 MB [WD ViT v3 model and label list](https://huggingface.co/SmilingWolf/wd-vit-tagger-v3/tree/7f6b584d0bd3f55c4531f14ba3d4761b2bccdc0f) and checks SHA-256 digests. The upstream model is marked Apache-2.0. The autocomplete vocabulary comes from [TagComplete](https://github.com/DominikDoom/a1111-sd-webui-tagcomplete), see [its notice](Tag-license.txt). The model supports 8,106 general labels. Autocomplete has 30,782 general, 40,931 character and 9,478 series tags. Some tags include mature language.
- The model cache is under `~/.cache/illustration-studio-dev/wd-vit-v3`. Local corrections are in `~/.local/share/illustration-studio-dev/wd-vit-v3.sqlite` under your home folder. Each lesson stores post ID, image fingerprint and per-tag corrections. To reset all lessons, close the app and move that database to a backup location. Do not share the database, private local URL, or exports with personal filenames.
- Generation needs a separately installed ComfyUI and compatible checkpoint. Studio ships no checkpoints or personal references.

## Developer checks

Run `python -m unittest discover -s tests -v` in this directory. For UI tests use Node 22 or newer, `npm install --ignore-scripts --no-save jsdom@26.1.0`, then `node tests/ui.cjs`. Tests use temporary databases and simulated inputs. No models or external posts are required. The [GitHub Actions template](ci/checks.yml.example) targets Windows and Linux. It is inactive in this preview. Test the actual model setup on each platform before a stable release.

## Handhelds and LoRA projects

Choose **Handheld** for a single-column workspace and larger controls. Studio enables this layout automatically for short screens with a coarse pointer. Use the same Windows or Linux scripts on a handheld. The optional CPU tagger reuses its model for consecutive images and releases memory after 30 idle seconds or before a render in the same server.

**LoRA → Prepare a LoRA project** packages images you assign explicitly. Select a source, review its caption, then use **Train & next** or **Hold out & next**. Trigger words are optional. Set the target checkpoint family, rank, alpha, precision, size, batch, steps, save frequency and learning rate. The defaults are examples. The target export button downloads a private ZIP containing original files and metadata. In the browser, save captions with the style project. Keep the export separate from any public source code. Split large projects before the 4 GiB ZIP limit.

Extract that project and run `python train_project.py` to check the file layout, caption presence and byte-identical duplicates. The check does not decode the artwork or verify its quality. Review the images yourself. The holdout folder is excluded from training.

On the GPU machine, install [sd-scripts](https://github.com/kohya-ss/sd-scripts/tree/88ff6b5391e89822d0463df8769591273d0d28b1) in its own environment. Follow README.txt in the export. The included single-GPU launcher targets SDXL and SD 1.5 U-Net LoRA training, gradient checkpointing, SDPA and latent caching. The project supplies no checkpoint, trainer or GPU runtime. The preflight checks the trainer path, checkpoint extension, Accelerate, PyTorch device availability and requested BF16 support. It cannot ensure the checkpoint architecture or memory fit. Training is opt-in via `--start`. Actual training has not yet been verified on GPU hardware.

Copy a trained .safetensors LoRA into the appropriate ComfyUI models/loras directory. Refresh models, open LoRA mixer and VAE, and select the LoRA with its compatible checkpoint. Compare held-out examples at several weights with the same seed and prompt.

## Style projects

Name the active style in References. Use **Save style project** to keep a private .studio.zip with source titles, image files including metadata, marked regions, tag scores, labels, assignments and captions. Save a separate preset for generation settings. **New project** opens an empty reference workspace in another window or tab. Browser tabs share the server queue, generated gallery and local tag calibration. To resume an existing project, choose **Open style project** in an empty workspace. Add more entries to that same project and save again. Opening or adding a source never trains model weights.

Under Gallery links and API key, paste one gallery link per line and choose Add to active project. The Studio reads [E-Hentai gallery metadata](https://ehwiki.org/wiki/API) and scans public gallery listings for page links. **Browse online** shows the indexed count for each gallery. Pick a page, choose **Preview page**, then **Use as reference**. Previous and Next also load previews. Only selected images are added. Stop import keeps already indexed pages. Re-add the link to refresh the list after reopening a project. Page links and previews are session-only. If a listing changes, access is restricted, or an image host is unreachable, use **Attach local images** under that entry. No account cookies are used. For [nhentai](https://nhentai.net/api/v2/docs), enter an account API key in the masked field or set NHENTAI_API_KEY locally before launch. The field goes to the loopback server for gallery lookup. Studio sends it to nhentai.net for metadata only, leaves it out of exports and clears it when you leave the page. Clear key removes the field value. Unset any environment key separately. No API key belongs in a shared file or bug report. Metadata-only mode avoids page requests. Sampled pages are fetched from the image server and measured locally. Repeating an import skips pages already linked by ID. Full authenticated import awaits live verification.

The artist filter restricts reference statistics and aggregate tag frequencies to linked images, without changing the underlying project. A gallery's labels never become per-image answers. Use authorized artwork and review each training selection. Imported files and metadata are private. Do not publish private archives with the application.

## Manga Studio

![Chapter layout and panel controls](docs/manga.png)

Use the **Manga** tab, **Start Manga Windows.bat** or `sh start-manga-linux.sh`. A chapter stays separate from style ZIPs. Save both if needed. The chapter archive includes original artwork, lettering, page controls, character descriptions and model names. Use the same style project, generation preset and compatible checkpoint or trained LoRA to continue on another machine. Visual reference scores do not condition generation.

Choose story pages, 4-koma or a splash. Genre controls the suggested shot sequence and initial layout. Switching layouts preserves unused panels in the editable archive. The book's reading direction orders panels and spreads. Put one character per line under Cast and continuity, using a name, a vertical bar and a description. Select characters on each panel. Add action, import artwork or review a ComfyUI job. A prompt and seed cannot guarantee character identity. Use a finished result or local image if a job was interrupted. Page rendering runs sequentially, and only starts after confirmation.

Choose a text layer, type its content and drag it into position on the page. Save chapter keeps editable artwork and text. Spread preview shows page one alone followed by pairs. On desktop, Save proof PDF in Spread preview creates a review copy. Export pages produces numbered PNGs with guides hidden. The A5 and B5 options are trim-size proofs. The inset guide represents 5 mm. No bleed, spine, imposition, CMYK conversion or physical size metadata is supplied. Check actual print requirements before submission.

### Build a prompt from two images

Open **Start here** and choose **Combine two images**. Add two references, assign the first as scene and the second as character, then build the draft. The optional local tagger uses the confidence cutoff from the analyzer. Review the four fields before applying. Style and negative prompt stay unchanged. **Undo settings** reverts the last edit. Drafts describe traits in words. They do not guarantee a particular identity or pose.

Studio checks the first 8 MiB of a scene PNG for uncompressed parameters or a simple ComfyUI KSampler positive text node. Supported text is shown separately for comparison. Other formats and unsupported workflows rely on inferred tags. Embedded text is never run or applied automatically.

### Overnight captions

Choose **Start here → Prepare captions overnight**. Keep the local server running and the machine awake. The queue processes only unassigned original files with blank captions. Pause after an image and save a style project to resume across sessions. Indexed pages are excluded until added as references. The queue never assigns training roles or starts GPU work.

## Optimize overnight

Open **Optimize** after choosing your checkpoint, canvas, seed and prompts. Select a reference source. For a quick start the Studio analyzes up to 12 evenly spaced original images in the active comparison set. For more control draw a Face and a single Eye box on each reference and choose marked regions. Previously saved experiment targets are available across launches. Locally installed private measurement profiles are excluded from the distribution.

The desktop installers download pinned [DeepGHS face](https://huggingface.co/deepghs/anime_face_detection) and [eye](https://huggingface.co/deepghs/anime_eye_detection) detectors. Review their respective MIT and OpenRAIL terms. Detection is local. The largest detected face is used. Profiles, small faces, heavily stylized expressions and occlusion can cause false detections or missed eyes. The score measures contrast, color, light and dark areas and edge detail. It is a heuristic, not a style match percentage.

Review the prompt and budget. Each round renders the leader and a single variation on two seeds. Choices add or remove one of the proposed phrases or move CFG within 1.51 of its starting value. At most three additions are combined. Both results need two detected eyes for automatic promotion. The candidate must exceed the mean gain threshold without losing more than that margin on either seed. No improvement is guaranteed. Results and settings persist, and model weights stay unchanged.

### Adaptive Prompt Optimization

1. Run Setup Tagger once. Enter plain comma-separated general tags such as `solo, purple_eyes, smile, full_body`. Open **Optimize**, choose a reference source and select **Adaptive Prompt Optimization**. The original variation and CFG mode remains available.
2. List priority tags already in your prompt for triple weight. Lock tags you want scored without edits. Add unwanted features such as `glasses` to watch alongside your negative prompt. Check the scored tags in the plan before starting. Unknown tags, character names, LoRA triggers and already weighted phrases stay unchanged.
3. Start with one batch. Studio tags two baseline images locally. A wanted tag below 35% on both seeds, or an unwanted tag at or above 35% on both, can trigger a test. Studio prefers untried adjustments and higher priority misses. One tag gains 0.05, 0.10 or 0.15 up to 1.50. The candidate uses both baseline seeds. Only promoted edits carry forward.
4. Open **Before and after** for matched images, positive and negative prompts, confidence changes and separate scores. The default combines 35% tag agreement with 65% reference similarity. Within similarity, eyes receive 55%, face 35% and frame 10%. Agreement averages wanted confidence and one minus unwanted confidence with priority weighting. The tagger can miss small or obscured features. Scores are estimates.
5. Use **Load leader into editor** to try the winner or **Restore original prompt** to recover your starting fields. Neither changes the running experiment. For overnight runs, set batch and time limits. Three consecutive batches without promotion stop the run by default. Set this to zero to disable plateau stopping. If no repeatable adjustment remains, Studio stops after the two baselines.

Calibration is frozen at experiment creation. Generated predictions never become verified lessons. Adaptive runs require the local tagger for every image and can take longer than classic experiments.

**Swipe review** supports the arrow keys and touch. Right keeps, left passes, Down skips, Backspace undoes. A pass vetoes candidate promotion when swipe influence is enabled. Other votes on the same recipe supply a smaller preference signal. Only experiment votes affect optimization. Review the last round before resuming to revise its decision. Earlier rounds remain in the history. **Load leader into editor** loads its prompt and CFG for a regular generation.

After either swipe, tap any number of optional reasons below the buttons or keep swiping immediately. They refer to the numbered image you just reviewed. Tap again to deselect. Undo restores the previous vote and reasons. Switching direction clears the previous reasons.

**Project memory** is on by default for new desktop experiments. Keep the same project open and enable **Share swipe reasons across experiments in this project**. Each new batch considers explicit reasons on all eligible study images belonging to that project, including older results with a recorded project ID. Each reason uses the average change in similarity across liked examples. Repeated passes increase emphasis up to three times per reason. A plain vote still only rates its own experiment. Copied projects have separate IDs. No personal history is published.

Turn sharing off before starting a study to isolate it from project memory in both directions. Isolated studies use the last 32 images to favor recent preferences. Resume retains the study’s original settings. A batch already in progress keeps its feedback snapshot.

**Keep** tells Studio what to preserve. For example, swipe right and tap **Eyes** if you like the eyes even when the lighting could improve. In isolated mode Studio uses up to three recent examples per reason among the last 32 images of this study. On each matching seed, a candidate that loses similarity to liked features can lose up to the configured Swipe points. This is a preference, not a lock. The batch history shows the deduction. Zero Swipe points disables both kinds of feedback.

New studies compare regional color, contrast and edge measurements for faces, eyes and style, face position and size for composition, and highlights, shadows and contrast for lighting. Older results use stored scores where measurements are unavailable. **Matched tags** preserves detected requested tags in adaptive studies. Anatomy and character accuracy rely on matching tags or available face measurements. Classic studies can retain related prompt accents. Reasons without supporting measurements or accents have no extra effect.

**Optimize** shows the next batch’s focus. When Swipe points is above zero, eligible pass reasons favor relevant variations and eligible adaptive tag edits. Each batch freezes its focus so both seeds get the same scoring rules. Available measurements can receive up to 25% extra emphasis. Face and Eyes use detected regions, Composition uses the overall frame, Art style uses reference similarity and Missing tags uses requested tag confidence. Anatomy, Character accuracy and Lighting rely on matching words and available appearance tags. These are indirect signals. A reason cannot invent a new prompt variation, override a locked tag or train model weights. Ordinary gallery votes stay local to review.

Pause and Stop work between renders. A job already in progress can finish beyond the cutoff. Resume uses the original editor settings and a fresh time and batch budget, including any partially completed batch. The optimizer never restarts automatically after an interrupted session. Check the ComfyUI queue before resuming. Keep power connected and automatic sleep disabled if your platform ignores the wake request. Linux checks battery, available memory and recognized thermal sensors. Windows checks battery. Both check free space on the history drive. The Studio must remain open.

Prompts, settings, scores and votes are stored locally under ~/.local/share/illustration-studio-dev/optimization. Keep the original ComfyUI output files for swipe review across launches. Moving them or switching ComfyUI backends can break old image links. No credentials, reference images or studies are included in the distributed application.

**References** opens the thumbnail picker from the selected filename. Search by number, name or linked gallery title. Twelve previews load at a time. Measurements without original files have no previews.

For the training walkthrough use **Start here → Launch GPU training**. Export the project and run the checks on the target machine. GPU training requires a separate compatible sd-scripts installation.

## License

Illustration Studio code is released under the [MIT License](LICENSE). The bundled TagComplete vocabulary retains its [upstream notice](Tag-license.txt). External models, dependencies, training tools and artwork remain subject to their respective terms.

## Restore a release

Use the tagged release ZIP for a known version. The development branch may contain unfinished changes.

1. Finish any active jobs. Export anything open and close Studio. Back up the entire `~/.local/share/illustration-studio` folder in your home directory before changing versions. Keep it private. A source-code tag does not include your projects or installed models.
2. Download the [Preview 2 ZIP and checksum](https://github.com/RRSlider/illustration-studio/releases/tag/v0.1.0-preview.2). Verify the SHA-256 digest with `sha256sum` on Linux or `Get-FileHash` on Windows.
3. Extract to a fresh folder. Run the desktop installer for your OS and launch Studio. If a newer build changed your data format, use a separate copy of the matching backup. Avoid overwriting your only copy.

For a separate source checkout, run `git clone --branch v0.1.0-preview.2 https://github.com/RRSlider/illustration-studio.git studio-preview-2`. This leaves any existing working copy untouched.

## Development checks

Edit the sources in `ui/` and the Python runtime. Run `python ui/build.py` to regenerate the self-contained `index.html` used by previous desktop updaters. Commit the sources and rebuilt file together. With the desktop dependencies and jsdom 26 installed, `python ci/check.py` runs bundle verification, Python tests, interface tests and an isolated Qt startup check. The workflow template in `ci/checks.yml.example` targets Windows and Linux on development.

### Quick Review

Open **Learning → Quick Review** and pick a category and batch size. Studio ranks saved Danbooru lessons by disagreements and uncertainty, then varies the tags and shows one question per image. It can offer fewer questions if there are few matching lessons. Previews can include all ratings in the scanned sources. Studio requests those public posts again and checks each image against its saved digest. It keeps a small preview cache in memory. No personal reference is sent.

Use **← No**, **↓ Unsure**, or **→ Yes** to save and advance. **Esc** pauses. **Ctrl+Z** or **Undo** returns to the previous question, including after completion until you start another batch. Retry or skip unavailable images. A skip leaves the question eligible for a future batch. Unsure retires the image and tag pair without changing scores.

Yes and No add a bounded adjustment per tag to learned full-image scans. Paused tags stay paused. The original tagger, Danbooru labels and existing personal reviews stay intact. Results compare the current scoring with and without this batch's votes on the same held-out tag candidates. Small samples and missing source labels can make these numbers noisy.
