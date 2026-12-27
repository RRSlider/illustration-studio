"""Run inside an exported Studio project using the target sd-scripts environment."""

from pathlib import Path
import argparse, json, subprocess, sys, datetime, importlib.util

ROOT = Path(__file__).resolve().parent


def settings(root):
    cfg = json.loads((root / "training.json").read_text(encoding="utf8"))
    if cfg.get("target","style") not in ("style", "character"):
        raise ValueError("Unknown training target")
    if cfg["family"] not in ("SDXL", "SD 1.5") or cfg["precision"] not in (
        "fp16",
        "bf16",
    ):
        raise ValueError("Unknown model family or precision")
    for k, lo, hi in [
        ("size", 256, 2048),
        ("batch", 1, 64),
        ("steps", 1, 1000000),
        ("rank", 1, 512),
        ("alpha", 1, 512),
        ("seed", 0, 2147483647),
        ("save", 1, 1000000),
    ]:
        if type(cfg[k]) is not int or not lo <= cfg[k] <= hi:
            raise ValueError("Check " + k)
    if cfg["size"] % 64:
        raise ValueError("Resolution must be divisible by 64")
    if type(cfg["rate"]) not in (int, float) or not 0 < cfg["rate"] <= 0.1:
        raise ValueError("Check learning rate")
    return cfg


def dataset(root):
    import hashlib

    seen = set()
    count = 0
    for split in ["train", "holdout"]:
        for image in sorted((root / split).glob("*")):
            if image.suffix.lower() not in (".png", ".jpg", ".jpeg", ".webp"):
                continue
            if image.is_symlink() or not image.stat().st_size:
                raise ValueError("Invalid file " + image.name)
            with image.open("rb") as f:
                h = hashlib.sha256()
                for b in iter(lambda: f.read(1048576), b""):
                    h.update(b)
            if h.digest() in seen:
                raise ValueError("Duplicate image " + image.name)
            seen.add(h.digest())
            if split == "train":
                if not image.with_suffix(".txt").read_text(encoding="utf8").strip():
                    raise ValueError("Missing caption " + image.name)
                count += 1
    if not count:
        raise ValueError("Add training images first.")
    print(f"{count} training images and {len(seen)-count} held out.")
    return count


def command(c, trainer, checkpoint, run):
    target = "sdxl_train_network.py" if c["family"] == "SDXL" else "train_network.py"
    script = trainer / target
    if not script.is_file():
        raise ValueError(f"Cannot find {target} in sd-scripts.")
    if not checkpoint.is_file() or checkpoint.suffix.lower() != ".safetensors":
        raise ValueError("Choose a local .safetensors base checkpoint.")
    args = [
        sys.executable,
        "-m",
        "accelerate.commands.launch",
        "--num_processes",
        "1",
        "--num_machines",
        "1",
        "--num_cpu_threads_per_process",
        "1",
        "--mixed_precision",
        c["precision"],
        str(script),
        "--pretrained_model_name_or_path",
        str(checkpoint),
        "--dataset_config",
        str(run / "dataset.toml"),
        "--output_dir",
        str(run),
        "--output_name",
        "studio_" + c["target"] if "target" in c else "studio_lora",
        "--save_model_as",
        "safetensors",
        "--network_module",
        "networks.lora",
        "--network_dim",
        str(c["rank"]),
        "--network_alpha",
        str(c["alpha"]),
        "--learning_rate",
        str(c["rate"]),
        "--max_train_steps",
        str(c["steps"]),
        "--save_every_n_steps",
        str(c["save"]),
        "--seed",
        str(c["seed"]),
        "--mixed_precision",
        c["precision"],
        "--optimizer_type",
        "AdamW",
        "--network_train_unet_only",
        "--gradient_checkpointing",
        "--sdpa",
        "--cache_latents",
    ]
    if c["family"] == "SDXL":
        args += ["--no_half_vae", "--cache_text_encoder_outputs"]
    return args


def config_text(c, root):
    return (
        "[[datasets]]\nresolution = "
        + str(c["size"])
        + "\nbatch_size = "
        + str(c["batch"])
        + "\nenable_bucket = true\nbucket_reso_steps = 64\n[[datasets.subsets]]\nimage_dir = "
        + json.dumps((root / "train").as_posix(), ensure_ascii=False)
        + '\ncaption_extension = ".txt"\nnum_repeats = 1\n'
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sd-scripts", type=Path)
    parser.add_argument("--checkpoint", type=Path)
    parser.add_argument(
        "--start",
        action="store_true",
        help="Begin training after checks. Without this flag only validate.",
    )
    a = parser.parse_args()
    c = settings(ROOT)
    print("Training target", c.get("target", "legacy LoRA"))
    print("Trigger", c.get("trigger") or "(none)")
    dataset(ROOT)
    if not (a.sd_scripts and a.checkpoint):
        if a.start or a.sd_scripts or a.checkpoint:
            parser.error("Supply both --sd-scripts and --checkpoint.")
        print("Project structure verified. No GPU needed for this check.")
        return
    trainer = a.sd_scripts.expanduser().resolve()
    run = ROOT / "runs" / datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    args = command(c, trainer, a.checkpoint.expanduser().resolve(), run)
    if importlib.util.find_spec("accelerate") is None:
        raise ValueError(
            "Activate the sd-scripts Python environment with accelerate installed."
        )
    import torch

    if not torch.cuda.is_available():
        raise ValueError(
            "This launcher requires CUDA-capable PyTorch and a supported GPU."
        )
    if c["precision"] == "bf16" and not torch.cuda.is_bf16_supported():
        raise ValueError("Choose fp16 on this GPU.")
    print("Device", torch.cuda.get_device_name(0))
    print("Confirm the checkpoint family matches", c["family"])
    print(json.dumps(args, indent=2))
    if not a.start:
        print("Checks passed. GPU memory fit is untested. Add --start to train.")
        return
    run.mkdir(parents=True, exist_ok=False)
    (run / "dataset.toml").write_text(config_text(c, ROOT), encoding="utf8")
    (run / "training.json").write_text(json.dumps(c, indent=2), encoding="utf8")
    subprocess.run(args, cwd=trainer, check=True)


if __name__ == "__main__":
    try:
        main()
    except (
        ValueError,
        KeyError,
        OSError,
        ImportError,
        subprocess.CalledProcessError,
    ) as e:
        raise SystemExit(str(e))
