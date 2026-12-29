"""Portable local UI for a separately running ComfyUI. Python 3.10+."""

import argparse, json, os, secrets, threading, time, webbrowser, sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib import request, parse, error

import hardware, projects

desktop_mode = False
HERE = Path(__file__).resolve().parent
client = request.build_opener(request.ProxyHandler({}))
lock = threading.RLock()
state = dict(busy=False, paused=False, stop=False, msg="Ready", items=[], job=None)
token = "/" + secrets.token_hex(24) + "/"


def api(route, data=None, binary=False):
    req = request.Request(
        endpoint + route,
        None if data is None else json.dumps(data).encode(),
        {"Content-Type": "application/json"},
    )
    try:
        with client.open(req, timeout=30) as response:
            return response.read() if binary else json.load(response)
    except error.HTTPError as exc:
        raise ValueError(
            "ComfyUI rejected the request. Check the model, settings and ComfyUI console. HTTP "
            + str(exc.code)
        ) from exc
    except (OSError, ValueError) as exc:
        raise ValueError(
            "Cannot reach ComfyUI on the configured local port. Check its terminal and refresh models."
        ) from exc


def options():
    cache = {}

    def values(node, key):
        if node not in cache:
            cache[node] = api("object_info/" + node)
        specs = cache[node]
        if node not in specs:
            return []
        v = specs[node]["input"]["required"][key]
        return v[0] if isinstance(v[0], list) else v[1].get("options", [])

    return dict(
        model=values("CheckpointLoaderSimple", "ckpt_name"),
        sampler=values("KSampler", "sampler_name"),
        scheduler=values("KSampler", "scheduler"),
        lora=values("LoraLoader", "lora_name"),
        vae=values("VAELoader", "vae_name"),
    )


def validate(p, opts):
    for key in ("model", "sampler", "scheduler", "lora", "vae"):
        if key in ("lora", "vae") and p[key] == "":
            continue
        if p[key] not in opts[key]:
            raise ValueError("Choose an installed " + key + ".")
    character = p.get("characterLora", "")
    if character:
        if character not in opts["lora"]:
            raise ValueError("Choose an installed character LoRA.")
        if character == p["lora"]:
            raise ValueError("Choose different LoRAs or leave one slot empty.")
        for field in ("characterStrength", "characterClip"):
            value = p.get(field)
            if type(value) not in (int, float) or not -2 <= value <= 2:
                raise ValueError("Check " + field)
    for k, lo, hi, integer in [
        ("width", 256, 2048, 1),
        ("height", 256, 2048, 1),
        ("steps", 1, 100, 1),
        ("seed", 0, 2**53 - 1, 1),
        ("cfg", 0, 30, 0),
        ("denoise", 0.01, 1, 0),
        ("strength", -2, 2, 0),
        ("clip", -2, 2, 0),
    ]:
        x = p[k]
        if type(x) not in (int, float) or not lo <= x <= hi or integer and int(x) != x:
            raise ValueError("Check " + k)
    if p["width"] % 8 or p["height"] % 8:
        raise ValueError("Dimensions must be multiples of eight.")
    for key in ("positive", "negative", "label"):
        if not isinstance(p[key], str) or len(p[key]) > 8000:
            raise ValueError("Invalid text field.")
    if not p["positive"].strip():
        raise ValueError("Add a prompt.")


def build(p):
    graph = {}
    nodes = []
    links = []

    def add(i, kind, pos, inputs, widgets, outputs, values, size=(340, 130)):
        node = dict(
            id=i,
            type=kind,
            pos=pos,
            size=list(size),
            flags={},
            order=len(nodes),
            mode=0,
            inputs=[],
            outputs=[
                dict(name=t, type=t, slot_index=k, links=[])
                for k, t in enumerate(outputs)
            ],
            properties={"Node name for S&R": kind},
            widgets_values=widgets,
        )
        args = dict(values)
        for slot, (name, source, index) in enumerate(inputs):
            out = next(n for n in nodes if n["id"] == source)["outputs"][index]
            link = len(links) + 1
            links.append([link, source, index, i, slot, out["type"]])
            out["links"].append(link)
            node["inputs"].append(dict(name=name, type=out["type"], link=link))
            args[name] = [str(source), index]
        nodes.append(node)
        graph[str(i)] = dict(class_type=kind, inputs=args)

    add(
        1,
        "CheckpointLoaderSimple",
        [0, 0],
        [],
        [p["model"]],
        ["MODEL", "CLIP", "VAE"],
        dict(ckpt_name=p["model"]),
    )
    m = 1
    if p["lora"]:
        add(
            8,
            "LoraLoader",
            [0, 200],
            [("model", 1, 0), ("clip", 1, 1)],
            [p["lora"], p["strength"], p["clip"]],
            ["MODEL", "CLIP"],
            dict(
                lora_name=p["lora"],
                strength_model=p["strength"],
                strength_clip=p["clip"],
            ),
        )
        m = 8
    if p.get("characterLora"):
        add(
            10,
            "LoraLoader",
            [0, 400],
            [("model", m, 0), ("clip", m, 1)],
            [p["characterLora"], p["characterStrength"], p["characterClip"]],
            ["MODEL", "CLIP"],
            dict(
                lora_name=p["characterLora"],
                strength_model=p["characterStrength"],
                strength_clip=p["characterClip"],
            ),
        )
        m = 10
    v = (1, 2)
    if p["vae"]:
        add(9, "VAELoader", [0, 610], [], [p["vae"]], ["VAE"], dict(vae_name=p["vae"]))
        v = (9, 0)
    add(
        2,
        "EmptyLatentImage",
        [410, 540],
        [],
        [p["width"], p["height"], 1],
        ["LATENT"],
        dict(width=p["width"], height=p["height"], batch_size=1),
    )
    for i, k in enumerate(["positive", "negative"], 3):
        add(
            i,
            "CLIPTextEncode",
            [410, (i - 3) * 260],
            [("clip", m, 1)],
            [p[k]],
            ["CONDITIONING"],
            dict(text=p[k]),
            (400, 220),
        )
    add(
        5,
        "KSampler",
        [880, 80],
        [
            ("model", m, 0),
            ("positive", 3, 0),
            ("negative", 4, 0),
            ("latent_image", 2, 0),
        ],
        [
            p["seed"],
            "fixed",
            p["steps"],
            p["cfg"],
            p["sampler"],
            p["scheduler"],
            p["denoise"],
        ],
        ["LATENT"],
        dict(
            seed=p["seed"],
            steps=p["steps"],
            cfg=p["cfg"],
            sampler_name=p["sampler"],
            scheduler=p["scheduler"],
            denoise=p["denoise"],
        ),
        (330, 300),
    )
    add(6, "VAEDecode", [1280, 80], [("samples", 5, 0), ("vae", *v)], [], ["IMAGE"], {})
    prefix = "IllustrationStudioDev/Study"
    add(
        7,
        "SaveImage",
        [1680, 80],
        [("images", 6, 0)],
        [prefix],
        [],
        dict(filename_prefix=prefix),
        (400, 450),
    )
    flow = dict(
        last_node_id=max(n["id"] for n in nodes),
        last_link_id=len(links),
        nodes=nodes,
        links=links,
        groups=[],
        config={},
        extra={},
        version=0.4,
    )
    return dict(prompt=graph, extra_data=dict(extra_pnginfo=dict(workflow=flow)))


def worker(plans, managed=False, deadline=None):
    try:
        import tagger

        tagger.release()
        project = state.get("project") if desktop_mode and not managed else None
        for n, p in enumerate(plans, 1):
            with lock:
                state["msg"] = f"{n} / {len(plans)} · {p['label']}"
            while not state["stop"] and (not managed or time.time() < deadline):
                info, config, limits = hardware.current()
                reason = hardware.hold(info, config, limits)
                with lock:
                    state["waiting"] = reason
                if reason or state["paused"]:
                    time.sleep(1)
                    continue
                q = api("queue")
                if q["queue_running"] or q["queue_pending"]:
                    raise ValueError("ComfyUI is busy. Wait for its queue to clear.")
                if not state["paused"]:
                    break
            if state["stop"] or (managed and time.time() >= deadline):
                break
            if managed:
                if state["stop"] or time.time() >= deadline:
                    return
                import optimizer

                optimizer.guard()
            if project:
                # Never replay a possibly submitted job after a crash.
                projects.batch(project, plans[n:])
            start = time.time()
            job = api("prompt", build(p))["prompt_id"]
            with lock:
                state["job"] = job
            while True:
                time.sleep(3)
                h = api("history/" + parse.quote(job, safe="")).get(job)
                if h:
                    break
                if time.time() - start > 14400:
                    raise ValueError(
                        "Four-hour monitor timeout. Check ComfyUI before retrying."
                    )
            files = h.get("outputs", {}).get("7", {}).get("images", [])
            if not files or h.get("status", {}).get("status_str") == "error":
                raise ValueError("No image returned. Check the ComfyUI console.")
            f = files[0]
            if (
                f.get("type") != "output"
                or f.get("subfolder") != "IllustrationStudioDev"
                or "/" in f["filename"]
                or "\\" in f["filename"]
            ):
                raise ValueError("Unexpected output path. Check the ComfyUI gallery.")
            if config["learn"]:
                try:
                    hardware.record(info.get("key"), job, h)
                except OSError:
                    pass  # A full stats directory must not discard the result.
            with lock:
                state["items"].append(
                    dict(
                        id=secrets.token_hex(8),
                        settings=p,
                        project=state.get("project"),
                        file=f["filename"],
                        seconds=round(time.time() - start),
                    )
                )
                state["job"] = None
        if managed:
            return
        with lock:
            state["msg"] = (
                "Stopped after current image" if state["stop"] else "Complete"
            )
    except Exception as exc:
        if managed:
            raise
        with lock:
            state["msg"] = "Stopped · " + str(exc) + " Check the queue before retrying."
    finally:
        with lock:
            state["waiting"] = ""
            if not managed:
                state.update(busy=False, paused=False, stop=False, job=None)


inference = threading.Lock()


def action(d):
    a = d["action"]
    if a in ("promptStatus", "promptSetup", "promptAnalyze", "promptStop"):
        import tagger
        return tagger.prompt_action(sys.modules[__name__], d)
    if a in ("artistFind","artistPreview"):
        import postcheck
        return postcheck.artist_action(d)
    if a == "characterFind":
        import postcheck
        return postcheck.character_find(d["query"])
    if a in ("characterManifest", "characterFile"):
        import postcheck
        return postcheck.character_manifest(d) if a == "characterManifest" else postcheck.character_file(d)
    if a == "quickReview":
        import postcheck
        return postcheck.quick_action(d)
    if a == "learningDashboard":
        import batch
        return batch.dashboard()
    if a in ("batchArchive","batchArchives","characterForget","artistImport"):
        import batch
        return batch.action(sys.modules[__name__],d)
    if a == "pageScoreNew":
        import batch
        if not inference.acquire(False):
            raise ValueError("Studio is busy. Retry when the current scan finishes.")
        try:
            return batch.score_new_labels(d)
        finally:
            inference.release()
    if a in ("pageLabelQueue","pageLearning","pageState","pageEnqueue","pageJob","pageVote","pageList","pageExport","pagePreview"):
        import batch
        return batch.page_action(d)
    if a == "gallerySearch":
        import gallery_sources
        return gallery_sources.search_once(d)
    if a in ("watchMode","watchState","watchAdd","watchRemove","watchNow","watchRead","watchToggle","watchList"):
        import gallery_sources
        return gallery_sources.watch_action(d)
    if a in ("gapPolicy", "gapPlan", "gapStart", "batchStart", "batchState", "batchPause", "batchResume", "batchClear", "batchExport"):
        import batch
        return batch.action(sys.modules[__name__], d)
    if a == "taskState":
        import batch
        if type(d.get("suspended")) is bool:
            (hardware.suspended.set if d["suspended"] else hardware.suspended.clear)()
        if d.get("priority") in ("scans","galleries"):
            hardware.priority = d["priority"]
        info, cfg, limits = hardware.current()
        if info.get("backend") not in ("cpu","offline"):
            try:
                gpu = api("system_stats")["devices"][0]
                info["gpuFree"] = int(gpu["vram_free"]) >> 20
            except (OSError, KeyError, IndexError, ValueError, TypeError):
                pass
        pages = batch.page_action(dict(action="pageState"))
        return dict(cpu=hardware.utilization(), info=info, wait=hardware.hold(info,cfg,limits),
                    suspended=hardware.suspended.is_set(),priority=hardware.priority,
                    batch=batch.action(sys.modules[__name__],dict(action="batchState")),
                    pages=pages["jobs"], labels=pages["labels"])
    if a == "performance":
        return hardware.report()
    if a in ("benchmark", "configureHardware"):
        with hardware.mutex:
            if a == "benchmark":
                if d.get("force") and state["busy"]:
                    raise ValueError("Finish the current batch before benchmarking.")
                return hardware.benchmark(api, bool(d.get("force")))
            hardware.configure(d["config"])
        import tagger
        tagger.release()
        return hardware.report()
    if desktop_mode and a in ("unfinished", "discardBatch"):
        with lock:
            if state["busy"]:
                raise ValueError("Wait for the current batch to finish.")
            if a == "discardBatch":
                projects.batch(d["project"], [])
            return projects.batch(d["project"])
    if a in ("optState", "optVote", "optStart", "optResume", "optMeasure", "optPreview"):
        import optimizer

        return optimizer.action(sys.modules[__name__], d)
    if a in ("gallerySource", "galleryPage", "galleryPreview", "galleryIndex"):
        import gallery_sources

        return gallery_sources.action(d)
    if a == "reviewUpload":
        import postcheck
        return postcheck.review_upload(d)
    if a in ("analyze", "postCheck", "calibrated", "forgetPost"):
        import tagger

        if not inference.acquire(False):
            raise ValueError("Tagger is already busy.")
        try:
            with lock:
                if state["busy"]:
                    raise ValueError("Wait for this Studio render to finish.")
            import postcheck

            if a == "postCheck":
                return postcheck.run(d)
            if a == "forgetPost":
                return postcheck.forget(int(d["post"]))
            identify = bool(d.get("characters"))
            profiles = {}
            if identify and a == "calibrated":
                with postcheck.database() as db:
                    postcheck.profile_tables(db)
                    profiles = postcheck.models(db)
            prediction = tagger.analyze(d["pixels"], characters=identify,
                                        **({"profile": True} if profiles else {}))
            raw = prediction["raw"] if identify else prediction
            if a == "calibrated":
                with postcheck.database() as db:
                    return dict(
                        raw=raw,
                        visualFeatures=prediction.get("visualFeatures") if identify else None,
                        **postcheck.upload_scores(db, d["pixels"], raw,
                            compare=identify and d.get("compareLooks") is True,
                            measurements=prediction.get("visualFeatures") if identify else None,
                            source_digest=d.get("sourceDigest") if isinstance(d.get("sourceDigest"),str) else ""),
                        learned=postcheck.rank_profiles(
                            postcheck.descriptor(prediction["profile"]), profiles
                        ) if profiles else [],
                        characters=prediction["characters"] if identify else {},
                    )
            if identify:
                return prediction
            return raw
        finally:
            inference.release()
    if a == "options":
        return options()
    if a in ("run", "workflow"):
        plans = d["plans"]
        if not 1 <= len(plans) <= 16:
            raise ValueError("Choose 1 to 16 images.")
        opts = options()
        for p in plans:
            validate(p, opts)
        if a == "workflow":
            return build(plans[0])["extra_data"]["extra_pnginfo"]["workflow"]
    with lock:
        if a == "run":
            if state["busy"] or inference.locked():
                raise ValueError("Session already active.")
            if desktop_mode:
                pid = projects.key(d["project"])
                remaining = projects.batch(pid)
                if remaining and (not d.get("recover") or remaining != plans):
                    raise ValueError("Review or dismiss the unfinished batch in Hardware & performance first.")
                if d.get("recover") and not remaining:
                    raise ValueError("This batch was already cleared.")
                projects.batch(pid, plans)
            state.update(
                busy=True,
                paused=False,
                stop=False,
                msg="Preparing",
                project=d.get("project"),
            )
            threading.Thread(target=worker, args=(plans,), daemon=True).start()
        elif a == "pause" and state["busy"]:
            state["paused"] = not state["paused"]
        elif a == "stop" and state["busy"]:
            state.update(stop=True, paused=False)
        elif a != "state":
            raise ValueError("No active session.")
        # Full snapshots remain available to API clients. The browser only needs new items.
        if a == "state" and isinstance(d.get("after"), int):
            count = d["after"]
            if 0 <= count <= len(state["items"]) and (
                not count or d.get("last") == state["items"][count - 1]["id"]
            ):
                return {**state, "suspended":hardware.suspended.is_set(), "items": state["items"][count:], "after": count}
        return {**state, "items": list(state["items"])}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send(self, data, kind="application/json", code=200):
        if not isinstance(data, bytes):
            data = json.dumps(data).encode()
        self.send_response(code)
        for k, v in [
            ("Content-Type", kind),
            ("Content-Length", str(len(data))),
            ("Cache-Control", "no-store"),
            ("Referrer-Policy", "no-referrer"),
            ("X-Content-Type-Options", "nosniff"),
            (
                "Content-Security-Policy",
                "default-src 'self'; connect-src 'self' blob:; img-src 'self' blob: data:; script-src 'unsafe-inline'; style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'",
            ),
        ]:
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.headers.get("Host") != host:
            return self.send_error(403)
        if self.path == token:
            html = (HERE / "index.html").read_bytes()
            if desktop_mode:
                html = html.replace(
                    b'<html lang="en">', b'<html lang="en" data-desktop>', 1
                )
                html = html.replace(
                    b"/* DESKTOP_LIBRARY */", (HERE / "projects.js").read_bytes()
                )
            return self.send(html, "text/html; charset=utf-8")
        with lock:
            item = next(
                (i for i in state["items"] if self.path == token + i["id"] + ".png"),
                None,
            )
        if not item and self.path.startswith(token + "archive/"):
            import optimizer

            item = optimizer.archived(self.path.split("/")[-1])
        if not item:
            return self.send_error(404)
        try:
            self.send(
                api(
                    "view?"
                    + parse.urlencode(
                        dict(
                            filename=item["file"],
                            subfolder="IllustrationStudioDev",
                            type="output",
                        )
                    ),
                    binary=True,
                ),
                "image/png",
            )
        except ValueError:
            self.send_error(502)

    def do_POST(self):
        if (
            desktop_mode
            and self.path.startswith(token + "projects/")
            and self.headers.get("Host") == host
            and self.headers.get("Origin") == "http://" + host
            and self.headers.get("Content-Type") == "application/octet-stream"
        ):
            import projects

            try:
                n = int(self.headers["Content-Length"])
                if not 0 <= n <= projects.MAX:
                    raise ValueError("Project metadata or single image exceeds 64 MiB.")
                data = self.rfile.read(n)
                if len(data) != n:
                    raise ValueError("Incomplete transfer.")
                result = projects.dispatch(self.path[len(token + "projects/") :], data)
                return self.send(
                    result,
                    (
                        "application/octet-stream"
                        if isinstance(result, bytes)
                        else "application/json"
                    ),
                )
            except Exception as exc:
                return self.send(str(exc), code=400)
        if (
            self.path != token
            or self.headers.get("Origin") != "http://" + host
            or self.headers.get("Content-Type") != "application/json"
        ):
            return self.send_error(403)
        try:
            n = int(self.headers["Content-Length"])
            if not 1 <= n <= 1100000:
                raise ValueError("Request too large.")
            self.send(action(json.loads(self.rfile.read(n))))
        except Exception as exc:
            self.send(str(exc), code=400)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--comfy-port", type=int, default=8188)
    ap.add_argument("--no-browser", action="store_true")
    ap.add_argument(
        "--tagger", action="store_true", help="Open the image analyzer directly"
    )
    ap.add_argument("--manga", action="store_true", help="Open Manga Studio")
    args = ap.parse_args()
    if not 1 <= args.comfy_port <= 65535:
        ap.error("Invalid port")
    endpoint = f"http://127.0.0.1:{args.comfy_port}/api/"
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    host = "127.0.0.1:" + str(server.server_port)
    url = "http://" + host + token
    if args.manga:
        url += "#manga"
    elif args.tagger:
        url += "#analyzer"
    print("Keep this window open. Private local address", url, flush=True)
    if not args.no_browser:
        webbrowser.open(url)
    try:
        import gallery_sources
        threading.Thread(target=gallery_sources.watch_loop, args=(sys.modules[__name__], threading.Event()),daemon=True).start()
        server.serve_forever()
    except KeyboardInterrupt:
        server.server_close()
