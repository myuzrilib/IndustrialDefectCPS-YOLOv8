"""Measure perception latency on the host laptop, the way final.py runs inference.

For each frame this times the same call that final.py makes after a trigger,
model.predict(frame, conf=0.5, verbose=False), and the frame save that follows
it (cv2.imwrite). Run it on the laptop that ran the cell, in the same Python
environment, plugged in, with other programs closed.

Usage (from IndustrialDefectCPS/inference):
    python bench_latency.py --frames <folder of 1920x1080 frames> [--n 200]

Writes latency_results.csv (one row per call) and latency_summary.json
(hardware, software versions and summary statistics) next to this script.
"""
import argparse
import json
import os
import platform
import statistics
import subprocess
import sys
import tempfile
import time

import cv2
import ultralytics
from ultralytics import YOLO

HERE = os.path.dirname(os.path.abspath(__file__))


def cpu_name():
    if platform.system() == "Windows":
        for cmd in (["powershell", "-NoProfile", "-Command", "(Get-CimInstance Win32_Processor).Name"],
                    ["wmic", "cpu", "get", "name"]):
            try:
                out = subprocess.run(cmd, capture_output=True, text=True, timeout=20).stdout
                lines = [l.strip() for l in out.splitlines() if l.strip() and l.strip() != "Name"]
                if lines:
                    return lines[0]
            except Exception:
                pass
    return platform.processor()


def device_model():
    if platform.system() != "Windows":
        return ""
    try:
        cmd = ["powershell", "-NoProfile", "-Command",
               "$c=Get-CimInstance Win32_ComputerSystem; \"$($c.Manufacturer) $($c.Model)\""]
        return subprocess.run(cmd, capture_output=True, text=True, timeout=20).stdout.strip()
    except Exception:
        return ""


def pct(xs, p):
    xs = sorted(xs)
    k = (len(xs) - 1) * p / 100
    f = int(k)
    return xs[f] + (xs[min(f + 1, len(xs) - 1)] - xs[f]) * (k - f)


def summary(xs):
    return {"n": len(xs), "mean_ms": statistics.mean(xs), "median_ms": statistics.median(xs),
            "p95_ms": pct(xs, 95), "p99_ms": pct(xs, 99), "max_ms": max(xs), "min_ms": min(xs)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--weights", default=os.path.join(HERE, "..", "train", "yolov8n_2025-12-22", "best.pt"))
    ap.add_argument("--frames", required=True, help="folder of camera frames (jpg/png)")
    ap.add_argument("--n", type=int, default=200, help="timed calls (frames are reused in turn)")
    ap.add_argument("--warmup", type=int, default=10, help="untimed calls before timing")
    a = ap.parse_args()

    files = sorted(os.path.join(a.frames, f) for f in os.listdir(a.frames)
                   if f.lower().endswith((".jpg", ".jpeg", ".png")))
    if not files:
        sys.exit("no images found in " + a.frames)
    frames = [cv2.imread(f) for f in files]
    sizes = sorted({f"{im.shape[1]}x{im.shape[0]}" for im in frames})

    t = time.perf_counter()
    model = YOLO(a.weights)
    load_ms = (time.perf_counter() - t) * 1000

    t = time.perf_counter()
    model.predict(frames[0], conf=0.5, verbose=False)
    first_ms = (time.perf_counter() - t) * 1000

    for i in range(a.warmup):
        model.predict(frames[i % len(frames)], conf=0.5, verbose=False)

    out_dir = tempfile.mkdtemp()
    rows, inf, sav, tot = [], [], [], []
    for i in range(a.n):
        fr = frames[i % len(frames)]
        t0 = time.perf_counter()
        model.predict(fr, conf=0.5, verbose=False)
        t1 = time.perf_counter()
        cv2.imwrite(os.path.join(out_dir, f"f{i % 10}.jpg"), fr)
        t2 = time.perf_counter()
        inf.append((t1 - t0) * 1000); sav.append((t2 - t1) * 1000); tot.append((t2 - t0) * 1000)
        rows.append((i, os.path.basename(files[i % len(files)]), inf[-1], sav[-1], tot[-1]))

    with open(os.path.join(HERE, "latency_results.csv"), "w") as f:
        f.write("call,frame,inference_ms,frame_save_ms,total_ms\n")
        for r in rows:
            f.write(f"{r[0]},{r[1]},{r[2]:.2f},{r[3]:.2f},{r[4]:.2f}\n")

    import torch
    res = {
        "date": time.strftime("%Y-%m-%d %H:%M:%S"),
        "device_model": device_model(), "cpu": cpu_name(), "logical_cpus": os.cpu_count(),
        "os": platform.platform(), "python": platform.python_version(),
        "torch": torch.__version__, "torch_threads": torch.get_num_threads(),
        "cuda_available": torch.cuda.is_available(), "ultralytics": ultralytics.__version__,
        "opencv": cv2.__version__, "weights": os.path.abspath(a.weights),
        "task": getattr(model, "task", ""), "frames": len(files), "frame_sizes": sizes,
        "model_load_ms": load_ms, "first_call_ms": first_ms, "warmup_calls": a.warmup,
        "inference": summary(inf), "frame_save": summary(sav), "inference_plus_save": summary(tot),
    }
    with open(os.path.join(HERE, "latency_summary.json"), "w") as f:
        json.dump(res, f, indent=2)
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
