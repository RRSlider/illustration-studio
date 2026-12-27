# Desktop edition

This checkout is the experimental **Illustration Studio Dev** build. It uses separate app shortcuts, projects, optimization history, tagger data, model caches and output folders. ComfyUI and its queue are shared. The downloads below are for the published version.


**Optimize** runs persistent comparisons. **Swipe review** records preferences. **References** opens the searchable image picker, tagger and training tools. **Tools** opens gallery links, the two-image prompt builder, image tagger, LoRA preparation, GPU guide, display preferences and presets. Use **Start here** for step-by-step guides.

After extracting the ZIP, run the installer once with 64-bit Python 3.12 and internet access. Setup installs PySide6 into an isolated environment. Setup also installs NumPy, Pillow and ONNX Runtime and downloads two verified face and eye detection models. The normal app opens in a dedicated Qt window with no terminal or browser tab.

- Linux users can run `sh install-desktop-linux.sh` from the extracted folder, then launch **Illustration Studio Dev** from Applications.
- Windows users can run **Install Desktop Windows.bat**, then launch **Illustration Studio Dev** from Start. This installer has not been tested on Windows.

ComfyUI is separate. Start it on local port 8188 for generation. Use Refresh models if you start it after opening Studio. Tagger setup is separate too. The File menu opens another workspace, the tagger or Manga Studio. Each window has its own references and shares the running app’s generation queue.

Save existing browser work using **Save style project** and **Save preset** before closing that tab. Use **Open style project** in an empty desktop workspace and **Open preset** for the generation settings. Session data does not automatically migrate. The instructions below also cover the optional browser launchers.

## Desktop projects and recovery

Open **Projects** or press Ctrl+O. Name the project and choose **Save now**. Ctrl+S saves without opening the library. Editing starts local autosave. Look for the saved time, especially after a large import. **Save a copy** switches to an independent project. To open a different saved project while editing, use Projects and choose Open. Studio keeps your current work in its window.

- The workspace includes reference originals, crop boxes, analysis, captions, training settings, prompts, model names, results, favorites, notes, the active manga chapter and its panel images. New desktop results go to the requesting project. The render queue, tag calibration and optimization history are shared locally. The project remembers the selected experiment by ID. Model weights, remote gallery page caches, API keys and running jobs are excluded.
- Studio checks for changes about 1.3 seconds after interaction and again every 12 seconds for background edits. Closing normally requests one last save. After a crash, use **Recover** on the last complete revision. **Open or interrupted** may mean another window is still using the project. Close it first. **Previous as copy** opens the preceding revision separately. A stale window cannot replace a newer revision. Use Save a copy if edits conflict.
- Work since the last successful save can be lost. Large collections require extra local disk space. Each image and the separate project metadata record have a 64 MiB limit each. If saving fails, leave the window open, fix the issue and retry. No render or training run is restarted by recovery.
- The local library is under `~/.local/share/illustration-studio-dev/projects` in your home directory on either OS. It contains private, unencrypted originals. Close Studio before backing up that directory. Keep backups separate from the public code. Delete removes both revisions from the library. Original files and separate engine outputs remain. SQLite may retain free space for reuse. For portable exports use the style project, preset, chapter and individual result downloads.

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

## Reuse prompts

Choose **Tools → Save prompts** for a JSON file with subject, framing, lighting, style, negative text and style variants. **Tools → Open prompts** loads those fields. Framing and lighting become Custom. Model, sampler, dimensions and seed stay unchanged. Use Undo settings to revert. Presets include generation settings too.

1. Add an image in References and select it. Open **Tools → Image tagger** and choose **Analyze reference**.
2. Expand **Prompts from this image**. Choose tags individually or use all visible predictions. Review and edit the four positive fields. Changing the selection refreshes the draft.
3. **Save image prompts** saves just the four positive fields. **Use in editor** applies them immediately. Both preserve the editor's negative prompt when loaded. Empty positive fields replace existing text.
4. Optional character and series names can be entered manually or loaded via **Import Image2Prompt JSON** from [damoncao's structured output](https://huggingface.co/damoncao/Anime_Image2Prompt). Studio reads general_tags, character_tags and copyright_tags arrays locally. Enable **Include these names** to use them. No additional model is installed.

In Danbooru mode, filter Suggestions by General, Characters, or Series & franchises. The offline list supplies names and spelling. Likeness depends on the generation checkpoint and any compatible LoRA. Character suggestions have their own review step. Series names require confirmation from another source.

---

# Optional browser edition
A local companion for standard ComfyUI text-to-image workflows. This package contains the interface and launcher. Bring your own Python 3.10+, running ComfyUI and compatible checkpoint. The base app uses the Python standard library. Optional analysis needs a one-time setup. Pasting a post link contacts Danbooru.

## Start
1. Extract the whole ZIP. For generation, start ComfyUI on this computer and let any current job finish. For tagging alone, see README.md. The default local port is 8188.
2. On Windows, double-click **Start Windows.bat**. On macOS or Linux, run **Start Mac Linux.command** or run `python3 studio.py` in the extracted folder. On Windows the terminal alternative is `py -3 studio.py`. For a different local port append `--comfy-port 8000`, replacing 8000 with your port.
3. Keep the terminal open. If the browser stays closed, open the private loopback address printed there. Closing that tab leaves jobs running. Ctrl+C in the Studio terminal stops monitoring and any future submissions. ComfyUI may still finish the active job.
4. Choose a standard SDXL or SD 1.5 checkpoint with a working CLIP and VAE. Choose compatible optional LoRA and VAE files only. Custom model families that require their own nodes are outside this workflow. To use another model from disk, install it through ComfyUI, then refresh models.
5. Try **Single image** first. **Review batch** lists exactly what you are about to submit. **Start** sends the jobs. For an offline workflow in ComfyUI use **Save first workflow** while connected.

## Run a comparison
- Choose framing before editing dimensions or lock your canvas size in Advanced. Character-led landscape keeps a close subject on a wide canvas. Full body selects 640 × 960 and requests the entire figure. If feet are cut off, describe the ground and shoes and add cropped feet to the negative prompt. Set denoise to 1 for a normal text-to-image run.
- In **Style study**, change one feature per line. Keep the seed fixed. Include the baseline for a direct comparison. The combined option adds one extra test with all lines together.
- **Seed series** checks repeatability. CFG, step and LoRA sweeps use a comma-separated list. A LoRA sweep changes model strength while CLIP strength stays fixed.
- The portable launcher processes up to 16 jobs sequentially. Settings edited during a run affect the next batch. Pause, resume and stop work between jobs. Avoid simultaneous clients. The app stops on an occupied queue or API failure. Check ComfyUI before restarting. Time estimates extrapolate earlier runs and can be inaccurate.
- Keep the machine awake and powered. The portable app does not control system sleep or check temperature, swap or battery. Reduce dimensions on limited hardware. No job is launched on startup.

## Compare your own references
Add individual images or select a folder. Use PNG, JPEG or WebP. All supported images are accepted by default. Advanced controls let you set a session limit or stop between files. Photos over 40 megapixels are skipped. Repeated file detection compares filename, size and modification time. Browser memory and JSON import size still apply. The folder picker reads supported images in subfolders. Keep only relevant references. For an existing result, choose **Compare saved images** instead of rendering again.
1. Select a reference and result. Pick **Face**, **Eyes**, **Hair** or **Custom**. Draw a box over the same feature in each image. For eyes, use the same scale and include similar amounts of skin. Use **Show crops** to inspect. Return to full frames to redraw.
2. The full frame is always measured. For a given region, only marked references are counted. Mark that region on each candidate or set its weight to zero. Set visual-property weights to emphasize the qualities you care about. The current selection changes what you see. Scoring includes all active regions and all marked references.
3. In each region Studio measures eight properties at 192 × 192. It averages the weighted absolute distances from the reference medians, each divided by 0.035 plus its median absolute deviation. Points equal 100 divided by one plus that average. The final score averages region points by weight. Identical statistics can occur in very different drawings. Treat scores as a shortlist. Check expression, proportions, lashes, highlights, light direction and background separately.
4. Mark favorites, add notes and export CSV. Save reference measurements if you want to score again without keeping originals in the tab. Loading measurements adds entries. Clear the set first to avoid duplicates. These features do not train a model or feed reference images into generation.

## Keep and share
- Original PNGs with workflow metadata go to ComfyUI's output/IllustrationStudioDev directory unless its metadata feature is disabled. Drag a PNG into ComfyUI to restore the workflow. **Reuse** restores the exact positive prompt in one text box for editing.
- The server gallery lasts for this launcher session. Page refresh clears reference images, imported comparisons, favorites, notes and crops. Export CSV, presets and measurements before leaving. A preset stores settings, prompts and weights. Review any file before sharing it. The ZIP includes no private dashboard address, images, personal history or weights.
- Keep the local address private. The app binds only to 127.0.0.1. It expects a trusted local ComfyUI server. It does not expose remote access or install extensions. Use **Refresh models** if ComfyUI was unavailable at startup.

## Danbooru tags and lighting

In 01 choose Danbooru tags. Start a comma-separated tag with two characters. Match underscores or spaces. Click a suggestion or use the arrow keys and Enter. Tab takes the first or highlighted match. Escape dismisses the list. Use a new line for a separate style experiment. Format known tags updates exact matches across the prompt fields, leaving prose and weighted expressions intact. Use Undo settings to reverse it. Selecting a mode leaves existing text in place.

Suggest lighting uses local keyword rules. Click a suggestion to append it to Lighting. Remove conflicting existing lighting yourself. Save preset retains these options. Review the assembled prompt before rendering.

The bundled tag vocabulary comes from https://github.com/DominikDoom/a1111-sd-webui-tagcomplete/blob/main/tags/danbooru.csv (categories 0, 3 and 4, ordered by frequency). See Tag-license.txt. This is an offline snapshot, without artist or metadata categories. Typing never queries a remote service.

## Local image analyzer

Run Setup Tagger.command (macOS/Linux) or Setup Tagger.bat (Windows) once. On Linux you can also run python3 tagger.py setup. Setup needs internet, Python with venv and pip, and storage for a 379 MB model plus a private Python environment. It downloads the official WD ViT v3 model and labels from https://huggingface.co/SmilingWolf/wd-vit-tagger-v3 and verifies both files. The optional environment lives in ~/.cache/illustration-studio-dev/wd-vit-v3. No GPU, ComfyUI connection or account is needed for image tagging. Use one Studio at a time on low-memory machines.

Launch Studio, add original images in 04, then expand Danbooru image analyzer. Select one reference, a marked region, or all references. The browser sends a white-padded 448 × 448 preview without filename or metadata to the local Python server. Predictions stay in the tab unless you export. Batch analysis uses one CPU job at a time. Existing scores are reused until you remove the reference or close the tab. Exports include filenames. Do not share private filenames inadvertently.

The cutoff filters model scores, not calibrated probabilities. Scores below 0.05 are discarded. A crop can help inspect details but the model was trained on full images. Treat crop predictions as exploratory. Grouping uses keywords. Frequency describes the analyzed images, not the artist. Select the tags you want before copying or appending. Appending changes only the chosen field. Use Undo settings if needed.

Blind check accepts one post JSON with tag_string_general or whitespace-separated general tags. Predictions are generated before labels can be entered. Unsupported labels are excluded and listed. Precision measures how many predictions are listed, recall measures how many supported labels are recovered, and F1 balances both. For calibration, tune the threshold on one set of posts, then evaluate once on different posts with the cutoff fixed. Keep near-duplicates together. A post may be incompletely tagged or part of the model's original training data. This feature never updates weights or trains a LoRA.
