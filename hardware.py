"""Device-local performance policy. Never edits prompts or sampler settings."""
import hashlib
import json
import os
import platform
import tempfile
import threading
import time
from pathlib import Path
from statistics import median

root = Path.home() / ".local/share/illustration-studio-dev/performance"
mutex = threading.RLock()
suspended = threading.Event()
priority = "scans"
last_cpu = None


def utilization():
    global last_cpu
    try:
        if os.name == "nt":
            import ctypes
            idle, kernel, user = [ctypes.c_ulonglong() for _ in range(3)]
            if not ctypes.windll.kernel32.GetSystemTimes(*map(ctypes.byref,(idle,kernel,user))):
                return None
            total, free = kernel.value + user.value, idle.value
        else:
            ticks = list(map(int,Path("/proc/stat").read_text().splitlines()[0].split()[1:9]))
            total, free = sum(ticks), sum(ticks[3:5])
        with mutex:
            old, last_cpu = last_cpu, (total,free)
        if old and total > old[0]:
            return max(0,min(100,round(100*(1-(free-old[1])/(total-old[0])))))
    except (OSError, ValueError, IndexError, AttributeError):
        pass
    return None

# Minimum available system MiB, maximum ONNX threads, pause temperature.
profiles = {
    "Eco": (1024, 1, 78),
    "Conservative": (1024, 2, 85),
    "Balanced": (1536, 4, 87),
    "Performance": (2048, 6, 89),
    "Workstation": (4096, 8, 90),
}
defaults = dict(mode="Auto", reserve=1024, threads=2, temperature=85,
                learn=True, plugged=False)


def read(name, fallback):
    try:
        return json.loads((root / name).read_text(encoding="utf8"))
    except (OSError, ValueError):
        return fallback


def save(name, data):
    root.mkdir(parents=True, mode=0o700, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=root, delete=False, mode="w", encoding="utf8") as f:
        json.dump(data, f)
    os.replace(f.name, root / name)


def sensors():
    info = dict(total=None, free=None, battery=None, hot=None)
    if os.name == "nt":
        import ctypes as c
        # MEMORYSTATUSEX starts with two DWORDs followed by seven DWORDLONGs.
        mem = (c.c_uint64 * 8)()
        mem[0] = c.sizeof(mem)
        kernel = c.windll.kernel32
        if kernel.GlobalMemoryStatusEx(mem):
            info.update(total=mem[1] >> 20, free=mem[2] >> 20)
        power = c.create_string_buffer(12)
        if kernel.GetSystemPowerStatus(power) and power.raw[0] in (0, 1):
            info["battery"] = power.raw[0] == 0
    elif platform.system() == "Linux":
        try:
            rows = dict(line.split(":", 1) for line in Path("/proc/meminfo").read_text().splitlines())
            info.update(total=int(rows["MemTotal"].split()[0]) // 1024,
                        free=int(rows["MemAvailable"].split()[0]) // 1024)
        except (OSError, KeyError, ValueError):
            pass
        for path in Path("/sys/class/power_supply").glob("BAT*/status"):
            try:
                info["battery"] = bool(info["battery"] or path.read_text().strip() == "Discharging")
            except OSError:
                pass
        for path in Path("/sys/class/thermal").glob("thermal_zone*/type"):
            try:
                if path.read_text().strip() in ("x86_pkg_temp", "cpu-thermal", "cpu_thermal"):
                    temp = int(path.with_name("temp").read_text()) / 1000
                    info["hot"] = max(info["hot"] or 0, temp)
            except (OSError, ValueError):
                pass
    return info


def recommend(info):
    ram = info["total"] or 0
    if info["battery"]:
        return "Eco"
    if ram < 12000 or info["backend"] in ("cpu", "offline"):
        return "Conservative"
    if ram >= 32000 and info["vram"] >= 16000:
        return "Workstation"
    if ram >= 16000 and info["vram"] >= 8000:
        return "Performance"
    return "Balanced"


def policy(config, info):
    mode = config["mode"]
    if mode == "Auto":
        mode = recommend(info)
    reserve, threads, temp = profiles.get(mode, (config["reserve"], config["threads"], config["temperature"]))
    return dict(name=mode, reserve=reserve, threads=min(threads, os.cpu_count() or 1), temperature=temp)


def configure(d):
    if d.get("mode") not in (*profiles, "Auto", "Custom"):
        raise ValueError("Choose a hardware profile.")
    for k, low, high in (("reserve", 512, 65536), ("threads", 1, 16), ("temperature", 60, 90)):
        if type(d.get(k)) is not int or not low <= d[k] <= high:
            raise ValueError("Check the custom " + k + " setting.")
    if any(type(d.get(k)) is not bool for k in ("learn", "plugged")):
        raise ValueError("Check the performance switches.")
    save("settings.json", {k: d[k] for k in defaults})


def current():
    info = sensors()
    info.update(read("device.json", dict(backend="offline", vram=0)))
    config = read("settings.json", defaults)
    return info, config, policy(config, info)


def hold(info, config, limits):
    if suspended.is_set():
        return "Paused in Tasks"
    if config["plugged"] and info["battery"]:
        return "Reconnect power"
    if info["free"] is not None and info["free"] < limits["reserve"]:
        return f"Low RAM · {info['free']} MiB available · need {limits['reserve']} MiB"
    if info["hot"] is not None and info["hot"] >= limits["temperature"]:
        return f"Cooling down · {info['hot']:.0f} °C"
    return ""


def measure():
    try:
        from PIL import Image
        import vision
        image = Image.effect_noise((960, 640), 50).convert("RGB")
        vision.features(image)
        times = []
        for _ in range(20):
            start = time.perf_counter()
            vision.features(image)
            times.append((time.perf_counter() - start) * 1000)
        return round(median(times), 2)
    except ImportError:
        return None


def sample(h):
    """Read only simple single-image jobs. Reject cached, failed and complex graphs."""
    try:
        status = h["status"]
        if status["status_str"] != "success":
            return
        messages = dict(status["messages"])
        seconds = (messages["execution_success"]["timestamp"] - messages["execution_start"]["timestamp"]) / 1000
        graph = h["prompt"][2]
        def one(kind):
            node, = [n for n in graph.values() if n["class_type"] == kind]
            return node["inputs"]
        sampler = one("KSampler")
        latent = one("EmptyLatentImage")
        model = one("CheckpointLoaderSimple")["ckpt_name"]
        if latent["batch_size"] != 1 or not 0.5 <= seconds <= 14400:
            return
        if any(graph[str(i)]["class_type"] == "KSampler"
               for i in messages.get("execution_cached", {}).get("nodes", [])):
            return
        w, hgt, steps = latent["width"], latent["height"], sampler["steps"]
        if not all(type(x) is int and x > 0 for x in (w, hgt, steps)):
            return
        return dict(model=model, width=w, height=hgt, steps=steps,
                    sampler=sampler["sampler_name"], seconds=round(seconds, 2))
    except (KeyError, TypeError, ValueError, IndexError, AttributeError):
        return


def record(key, job, result):
    row = sample(result)
    if not row or not key:
        return
    with mutex:
        name = key + ".json"
        data = read(name, {})
        data[job] = row
        save(name, dict(list(data.items())[-128:]))


def benchmark(api, force=False):
    try:
        device = api("system_stats")["devices"][0]
        backend = str(device["type"]).lower()
        vram = 0 if backend == "cpu" else int(device.get("vram_total", 0)) >> 20
        label = str(device["name"])
    except (ValueError, KeyError, IndexError, TypeError, OSError):
        backend, label, vram = "offline", "ComfyUI offline", 0
    info = sensors()
    cpu = platform.processor() or platform.machine()
    try:
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            if line.startswith("model name"):
                cpu = line.split(":", 1)[1].strip()
                break
    except OSError:
        pass
    key = hashlib.sha256(str((cpu, info["total"], label, vram)).encode()).hexdigest()[:20]
    with mutex:
        save("device.json", dict(cpu=cpu, backend=backend, device=label, vram=vram, key=key))
        stamp = key + "-test.json"
        test = read(stamp, {})
        if force or not test:
            test = dict(ms=measure(), tested=int(time.time()))
            if backend != "offline":
                try:
                    history = api("history?max_items=32")
                    # ComfyUI history is chronological. Persist no prompts or outputs.
                    for job, result in list(history.items())[-32:]:
                        record(key, job, result)
                except (OSError, ValueError, AttributeError):
                    test["historyUnavailable"] = True
            save(stamp, test)
    return report()


def report():
    info, config, limits = current()
    key = info.get("key")
    rows = list(read(key + ".json", {}).values()) if key else []
    test = read(key + "-test.json", {}) if key else {}
    return dict(info=info, config=config, limits=limits, recommended=recommend(info),
                wait=hold(info, config, limits), samples=rows, **test)
