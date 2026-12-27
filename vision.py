"""Local anime region measurements. No remote inference."""

from pathlib import Path
import io, hashlib, os

cache = Path.home() / ".cache/illustration-studio-dev/vision"
models = {
    "face": (
        "784dc4c0bb692351ddcdbe6131a050b17d3025d5",
        "1.4",
        "fd860b650a4377046842c3cd80d01b0b408bdfbdb4acee5759630f82c6ef04a9",
    ),
    "eye": (
        "ba69e3ee3b0b23e7c948994e182f06cd46e534f1",
        "1.0",
        "a96515cdf4ca0a4caf56778d93ba7fc28b4582727ff32645844cd89d39cdee29",
    ),
}


def setup():
    import urllib.request

    cache.mkdir(parents=True, exist_ok=True)
    for name, (commit, v, digest) in models.items():
        file = cache / (name + ".onnx")
        if file.exists() and hashlib.sha256(file.read_bytes()).hexdigest() == digest:
            continue
        url = f"https://huggingface.co/deepghs/anime_{name}_detection/resolve/{commit}/{name}_detect_v{v}_n/model.onnx"
        with urllib.request.urlopen(url, timeout=90) as r:
            data = r.read(20000000)
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError("Detector file did not verify")
        file.write_bytes(data)


class Detector:
    def __init__(self):
        import onnxruntime as ort

        opt = ort.SessionOptions()
        opt.intra_op_num_threads = 1
        opt.inter_op_num_threads = 1
        self.sessions = {}
        for name, (_, _, digest) in models.items():
            f = cache / (name + ".onnx")
            if not f.exists() or hashlib.sha256(f.read_bytes()).hexdigest() != digest:
                raise ValueError(
                    "Run desktop setup to install the face and eye detectors."
                )
            self.sessions[name] = ort.InferenceSession(
                str(f), opt, providers=["CPUExecutionProvider"]
            )

    def boxes(self, im, name):
        import numpy as np
        from PIL import ImageOps

        session = self.sessions[name]
        img = ImageOps.pad(im, (640, 640), color=(114, 114, 114))
        arr = np.asarray(img, dtype="f").transpose(2, 0, 1)[None] / 255
        a = session.run(None, {session.get_inputs()[0].name: arr})[0][0].T
        scale = 640 / max(im.size)
        dx, dy = [(640 - s * scale) / 2 for s in im.size]
        out = []
        for x, y, w, h, p in sorted(a[a[:, 4] > 0.32].tolist(), key=lambda r: -r[4]):
            l, t = max(0, round((x - w / 2 - dx) / scale)), max(
                0, round((y - h / 2 - dy) / scale)
            )
            r, b = min(im.width, round((x + w / 2 - dx) / scale)), min(
                im.height, round((y + h / 2 - dy) / scale)
            )
            if min(r - l, b - t) < 6:
                continue
            if any(
                max(0, min(r, R) - max(l, L)) * max(0, min(b, B) - max(t, T))
                > 0.48 * min((r - l) * (b - t), (R - L) * (B - T))
                for L, T, R, B in out
            ):
                continue
            out.append((l, t, r, b))
            if len(out) >= 8:
                break
        return out

    def measure(self, data):
        from PIL import Image, ImageOps

        with Image.open(io.BytesIO(data)) as f:
            if f.width * f.height > 40000000:
                raise ValueError("Image too large.")
            im = ImageOps.exif_transpose(f).convert("RGB")

        def norm(box):
            return [round(z / s, 5) for z, s in zip(box, im.size * 2)]

        res = {"frame": features(im), "eyes": [], "boxes": []}
        faces = self.boxes(im, "face")
        if not faces:
            return res
        box = max(faces, key=lambda b: (b[2] - b[0]) * (b[3] - b[1]))
        l, t, r, b = box
        face = im.crop(box)
        res.update(face=features(face), faceBox=norm(box))
        eyes = self.boxes(face, "eye")
        if not eyes:
            return res
        first = eyes[0]
        pair = [first] + [
            e
            for e in eyes[1:]
            if abs(e[0] + e[2] - first[0] - first[2]) > 0.32 * face.width
        ][:1]
        for x, y, X, Y in sorted(pair):
            res["eyes"].append(features(face.crop((x, y, X, Y))))
            res["boxes"].append(norm((l + x, t + y, l + X, t + Y)))
        return res


def features(im):
    import numpy as np

    a = np.asarray(im.resize((192, 192)), dtype="f") / 255
    y = 0.299 * a[:, :, 0] + 0.587 * a[:, :, 1] + 0.114 * a[:, :, 2]
    c = np.ptp(a, axis=2)
    e = np.hypot(*np.gradient(y))[1:-1, 1:-1]
    return [
        round(float(x), 5)
        for x in (
            y.std(),
            c.mean(),
            c.std(),
            (e > 0.12).mean(),
            (e < 0.012).mean(),
            (y > 0.92).mean(),
            (y < 0.18).mean(),
            np.quantile(e, 0.95),
        )
    ]



# Shared by the desktop Quality Lab and the exported GPU runner.
def region_vector(im, region, geometry=()):
    import numpy as np
    a = np.asarray(im.resize((96, 96)), dtype=float) / 255
    y = a @ [.299, .587, .114]
    grid = y.reshape(4,24,4,24).mean(axis=(1,3)) - y.mean()
    v = [*features(im), *a.mean(axis=(0,1)), np.log(im.width/im.height), *grid.flat]
    if region == "eyes":
        # Proxies for upper-lid ink, iris shading and catchlights, not segmentation.
        core = y[18:82, 22:74]
        chroma = np.ptp(a[18:82,22:74], axis=2)
        dy, dx = np.gradient(y)
        yy, xx = np.indices(y.shape)
        ink = np.maximum(.45-y, 0)
        mass = ink.sum()+1e-8
        v += [(y[:36]<.22).mean(), (y[60:]<.22).mean(), abs(dy[:44]).mean(),
              abs(dx).mean(), core.std(), core[:32].mean()-core[32:].mean(),
              chroma.mean(), chroma.std(), (core>.9).mean(), (core<.15).mean(),
              (ink*yy).sum()/mass/96, abs((ink*xx).sum()/mass/96-.5)]
    elif region == "face":
        v += [y[:32].std(), y[32:64].std(), y[64:].std(),
              y[:,20:76].mean()-y[:,:20].mean()/2-y[:,76:].mean()/2,
              (y[48:]<.23).mean(), abs(np.gradient(y)[0][48:]).mean(), *geometry]
    return [round(float(x), 6) if x is not None else None for x in v]


def inspect_art(detector, data, manual=None):
    from PIL import Image, ImageOps
    from math import isfinite
    with Image.open(io.BytesIO(data)) as src:
        if src.width*src.height > 40000000:
            raise ValueError("Image too large for comparison.")
        im = ImageOps.exif_transpose(src).convert("RGB")
    im.thumbnail((1280,1280))
    frame = detector.measure(data)
    def marked(key):
        box = (manual or {}).get(key)
        if not box:
            return None
        x,y,w,h = box
        if not all(isfinite(v) and 0 <= v <= 1 for v in box) or x+w>1.001 or y+h>1.001 or min(w,h)<=0:
            raise ValueError("Redraw this region inside the image.")
        return [x,y,x+w,y+h]
    def rect(box):
        return tuple(round(v*s) for v,s in zip(box, im.size*2))
    face = marked("face") or frame.get("faceBox")
    eyes = frame.get("boxes", [])
    if marked("face"):
        l,t,r,b = rect(face)
        if min(r-l,b-t)<8:
            raise ValueError("Mark a larger face.")
        found = detector.boxes(im.crop((l,t,r,b)), "eye")
        eyes = [[(x+l)/im.width,(y+t)/im.height,(X+l)/im.width,(Y+t)/im.height]
                for x,y,X,Y in sorted(found[:2])]
    if marked("eyes"):
        eyes = [marked("eyes")]
    eyes = [rect(box) for box in eyes]
    eyes = [box for box in eyes if min(box[2]-box[0],box[3]-box[1])>=6]
    result = dict(frame=[region_vector(im,"frame")],face=[],
                  eyes=[region_vector(im.crop(box),"eyes") for box in eyes])
    if face:
        l,t,r,b = rect(face)
        if min(r-l,b-t)>=8:
            geometry = [None]*6
            if eyes and not marked("eyes"):
                from statistics import mean
                geometry[:3] = [mean((X-x)/(r-l) for x,y,X,Y in eyes),
                                mean((Y-y)/(b-t) for x,y,X,Y in eyes),
                                mean(((Y+y)/2-t)/(b-t) for x,y,X,Y in eyes)]
                if len(eyes)==2:
                    x,y,X,Y = eyes[0]
                    u,v,U,V = eyes[1]
                    geometry[3:] = [abs(u+U-x-X)/2/(r-l),abs(v+V-y-Y)/2/(b-t),
                                    abs((X-x)-(U-u))/(r-l)]
            result["face"] = [region_vector(im.crop((l,t,r,b)), "face", geometry)]
    if marked("eyes"):
        frame["manualEyes"] = True
    frame["quality"] = result
    frame["boxes"] = [[z/s for z,s in zip(box,im.size*2)] for box in eyes]
    if face:
        frame["faceBox"] = face
    return frame


def quality_profile(samples):
    from statistics import median
    out = {}
    for key in ("eyes","face","frame"):
        rows = [v for s in samples for v in s[key]]
        out[key] = []
        for i, col in enumerate(zip(*rows)):
            vals = [v for v in col if v is not None]
            if not vals:
                out[key].append(None)
                continue
            center = median(vals)
            floor = .22 if i==11 else .035 if i<8 or i>=28 else .07 if i<11 else .085
            out[key].append((center, floor+median(abs(v-center) for v in vals)))
    return out


def quality_score(profile, sample, weights):
    from statistics import mean
    out = {}
    for key in ("eyes","face","frame"):
        values = []
        for vec in sample[key] if profile[key] else []:
            errors = [abs(x-p[0])/p[1] if p and x is not None else None
                      for x,p in zip(vec,profile[key])]
            def score(indices):
                return 100/(1+mean(errors[i] for i in indices if errors[i] is not None))
            line,color,detail = score([0,3,4,6]),score([1,2,8,9,10]),score([5,7])
            base = .28*line+.22*color+.2*detail+.2*score(range(12,28))+.1*score([11])
            if key!="frame":
                base = .65*base+.35*score(range(28,len(vec)))
            values.append(base)
        out[key] = round((mean(values)+min(values))/2,2) if values else 0
    out["visible"] = all(sample[k] or not w for k,w in zip(("eyes","face","frame"), weights))
    out["points"] = round(sum(out[k]*w for k,w in zip(("eyes","face","frame"),weights))/sum(weights),2)
    return out


if __name__ == "__main__":
    setup()


def _style_detail(image, measured):
    """Extra normalized descriptors for Artist study only. Preserve Quality Lab vectors."""
    import numpy as np
    from statistics import mean

    def pixels(box):
        rect = tuple(round(x*s) for x,s in zip(box,image.size*2))
        return np.asarray(image.crop(rect).resize((96,96)), dtype=float)/255

    detail = {}
    face = measured.get("faceBox")
    if face:
        rgb = pixels(face)
        gray = rgb @ [.299,.587,.114]
        # Estimate face taper from the outermost strong horizontal changes near the cheeks.
        dx = abs(np.gradient(gray,axis=1))
        def width(strip, dx=dx):
            left = dx[strip,:36].argmax(axis=1)
            right = dx[strip,60:].argmax(axis=1)+60
            return np.median(right-left)/96
        cheeks = np.concatenate([rgb[48:68,12:40],rgb[48:68,56:84]],axis=1)
        warmth = cheeks[:,:,0]-cheeks[:,:,1]
        dy,dx = np.gradient(cheeks @ [.299,.587,.114])
        hatch = ((abs(dx)>.025)&(abs(dy)>.01)&(abs(dx)<.18)).mean()
        detail["Contour"] = [width(slice(45,60)),width(slice(70,80)),
                             width(slice(83,92)),warmth.mean(),warmth.std(),hatch]
    rows = []
    for box in measured.get("boxes",[]):
        rgb = pixels(box)
        y = rgb @ [.299,.587,.114]
        # Follow the upper dark stroke. Remove tilt before comparing arches.
        ink = y[:52,8:88] < min(.42,np.quantile(y,.2)+.05)
        ok = ink.any(axis=0)
        if ok.sum()<10:
            continue
        x = np.flatnonzero(ok)
        lid = ink.argmax(axis=0)[ok]
        curve = lid - np.polyval(np.polyfit(x,lid,1),x)
        thick = ink[:,ok].sum(axis=0)/96
        core = y[20:82,20:76]
        light = core>.91
        cy,cx = np.where(light)
        rows.append([thick.mean(),thick.std(),curve.std()/96,
                     abs(thick[:8].mean()-thick[-8:].mean()),
                     (core<.18).mean(),np.ptp(rgb[20:82,20:76],axis=2).mean(),
                     core[:31].mean()-core[31:].mean(),light.mean(),
                     abs(cx.mean()/56-.5) if len(cx) else None,
                     cy.mean()/62 if len(cy) else None])
    if rows:
        detail["Lids"] = [mean(v for v in col if v is not None) if any(v is not None for v in col) else None for col in zip(*rows)]
    boxes = measured.get("boxes",[])
    if face and boxes:
        w,h = image.size
        aspect = [(b-t)*h/max(1,(r-l)*w) for l,t,r,b in boxes]
        # Single detections can mean occlusion, a side view or a wink.
        view = 1 if len(boxes)==1 else 2 if min(aspect)<.42 else 3
        if measured.get("manualEyes"):
            view = 4
        detail["View"] = [view, min(1,min((b-t)*h for l,t,r,b in boxes)/24)]
    return detail


def style_features(data, measured, hair=None):
    """Dimensionless descriptors. The band above the face is only a hair proxy."""
    from PIL import Image, ImageOps
    from statistics import mean
    import numpy as np

    with Image.open(io.BytesIO(data)) as src:
        im = ImageOps.exif_transpose(src).convert("RGB")
    detail = _style_detail(im, measured)
    im.thumbnail((768,768))
    rgb = np.asarray(im.resize((192,192)), dtype=float)/255
    y = rgb @ [.299,.587,.114]
    f = measured["quality"]["frame"][0]
    out = dict(Colors=[f[1],f[2],*f[8:11]], Rendering=[f[4],f[0],f[7]],
               Lighting=[y.mean(),f[5],f[6],y[:96].mean()-y[96:].mean()],
               Linework=[f[3],f[6],f[7],(y<.25).mean()/(1+10*f[3])],
               Composition=[*f[12:28]])
    box = measured.get("faceBox")
    if box and measured["quality"]["face"]:
        l,t,r,b = box
        v = measured["quality"]["face"][0]
        out["Face"] = [v[11],*v[28:34],*v[34:40]]
        out["Composition"].extend([(r+l)/2,(t+b)/2,r-l,b-t])
        if not hair:
            hair = [l,max(0,t-(b-t)*.42),r-l,min(t,(b-t)*.42)]
    if hair:
        x,z,w,h = hair
        rect = [round(max(0,min(a,1))*s) for a,s in zip([x,z,x+w,z+h],im.size*2)]
        if min(rect[2]-rect[0],rect[3]-rect[1])>=8:
            u = features(im.crop(rect))
            out["Hair"] = [u[i] for i in (0,3,4,5,7)]
    eyes = measured["quality"]["eyes"]
    if eyes:
        out["Eyes"] = [mean(col) for col in zip(*[v[28:]+[v[11]] for v in eyes])]
    return {k:[None if x is None else round(float(x),4) for x in row] for k,row in {**out, **detail}.items()}
