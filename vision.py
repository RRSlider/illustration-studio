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


if __name__ == "__main__":
    setup()
