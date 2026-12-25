"""Measure the dispatch delay of the host loop on the host laptop, without the conveyor.

This runs a copy of the main loop of final.py against a replayed camera: frames
recorded by the cell are shown at the times a workpiece would reach the trigger
zone, and a background frame (the same image with its highlights clipped) is shown
otherwise. The trigger, inference, frame save, CSV write, display and command
scheduling are those of final.py; the serial write is replaced by recording the
time at which the command would have been sent.

Two modes are measured on the same arrival schedule:
  loop    - commands are dispatched by the main loop, as in final.py
  thread  - commands are dispatched by a separate thread that wakes every 2 ms

Usage (from IndustrialDefectCPS/inference):
    python dispatch_bench.py --frames <folder of trigger frames> [--units 60]

Writes dispatch_results.csv, loop_periods.csv and dispatch_summary.json next to
this script. Two OpenCV windows are shown while it runs, as in final.py.
"""
import argparse
import csv
import json
import os
import platform
import random
import statistics
import tempfile
import threading
import time
from collections import deque

import cv2
import numpy as np
from ultralytics import YOLO

HERE = os.path.dirname(os.path.abspath(__file__))

# --- constants copied from final.py ---------------------------------------------
TRIGGER_BOX_WIDTH = 600
BRIGHTNESS_THRESHOLD = 100
MIN_GLARE_AREA = 500
COOLDOWN_TIME = 2.0
CONVEYOR_SPEED = 0.0467
OFFSET_METERS = 0.30
DISTANCES = {"Optimal Quality": 0.50, "Moderate Defect": 1.00, "Unprocessed": 1.50,
             "Severe Defect": 2.00, "Critical Anomaly": 2.00}
CLASS_TRANSLATION = {"cok iyi": "Optimal Quality", "cok kotu": "Critical Anomaly",
                     "iyi cig": "Unprocessed", "yari iyi": "Moderate Defect",
                     "curuk": "Severe Defect", "kusur": None}
STATION = {"Optimal Quality": "S1", "Moderate Defect": "S2", "Unprocessed": "S3",
           "Severe Defect": "S4", "Critical Anomaly": "S4"}


def pct(xs, p):
    xs = sorted(xs)
    if not xs:
        return None
    k = (len(xs) - 1) * p / 100
    f = int(k)
    return xs[f] + (xs[min(f + 1, len(xs) - 1)] - xs[f]) * (k - f)


def summary(xs):
    if not xs:
        return {"n": 0}
    return {"n": len(xs), "mean_ms": 1000 * statistics.mean(xs), "median_ms": 1000 * statistics.median(xs),
            "p95_ms": 1000 * pct(xs, 95), "p99_ms": 1000 * pct(xs, 99), "max_ms": 1000 * max(xs)}


class ReplayCamera:
    """Delivers frames at a fixed rate; a trigger frame while a workpiece is in the zone."""

    def __init__(self, triggers, background, arrivals, fps, glare_s):
        self.triggers, self.background, self.arrivals = triggers, background, arrivals
        self.period, self.glare_s = 1.0 / fps, glare_s
        self.t_start = time.time()
        self.next_tick = self.t_start

    def read(self):
        now = time.time()
        if now < self.next_tick:
            time.sleep(self.next_tick - now)        # a real camera blocks until the next frame
        self.next_tick = max(self.next_tick + self.period, time.time())
        t = time.time() - self.t_start
        for k, a in enumerate(self.arrivals):
            if a <= t < a + self.glare_s:
                return True, self.triggers[k % len(self.triggers)].copy()
        return True, self.background.copy()


def run(mode, model, triggers, background, arrivals, fps, glare_s, out_dir, show):
    task_queue, lock = deque(), threading.Lock()
    dispatched, windows, loop_periods = [], [], []
    stop = threading.Event()

    def dispatch_due(now):
        with lock:
            due = [t for t in task_queue if now >= t["trigger_time"]]
            for t in due:
                task_queue.remove(t)
        for t in due:
            dispatched.append(dict(t, dispatched=now))

    def dispatcher():
        while not stop.is_set():
            dispatch_due(time.time())
            time.sleep(0.002)

    if mode == "thread":
        th = threading.Thread(target=dispatcher, daemon=True)
        th.start()

    cam = ReplayCamera(triggers, background, arrivals, fps, glare_s)
    last_trigger = 0.0
    csv_path = os.path.join(out_dir, f"log_{mode}.csv")
    t_end = cam.t_start + arrivals[-1] + DISTANCES["Severe Defect"] / CONVEYOR_SPEED + 3.0
    prev = time.time()
    while True:
        ret, frame = cam.read()
        if not ret:
            break
        height, width, _ = frame.shape
        current_time = time.time()
        inferred = False
        cx = width // 2
        x1, x2 = cx - TRIGGER_BOX_WIDTH // 2, cx + TRIGGER_BOX_WIDTH // 2
        cv2.rectangle(frame, (x1, 0), (x2, height), (255, 0, 0), 2)
        cv2.putText(frame, "TRIGGER ZONE", (x1, 50), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 0, 0), 2)
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        _, thresh = cv2.threshold(gray, BRIGHTNESS_THRESHOLD, 255, cv2.THRESH_BINARY)
        if show:
            cv2.imshow("DEBUG VIEW", cv2.resize(thresh, (300, 200)))
        contours, _ = cv2.findContours(thresh, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        glare = False
        if contours:
            mc = max(contours, key=cv2.contourArea)
            if cv2.contourArea(mc) > MIN_GLARE_AREA:
                M = cv2.moments(mc)
                if M["m00"] != 0:
                    gx = int(M["m10"] / M["m00"])
                    cv2.circle(frame, (gx, int(M["m01"] / M["m00"])), 15, (0, 0, 255), -1)
                    glare = x1 < gx < x2
        if (current_time - last_trigger) < COOLDOWN_TIME:
            cv2.putText(frame, "WAIT", (50, height - 50), cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 255), 2)
        elif glare:
            t_inf0 = time.time()
            results = model.predict(frame, conf=0.5, verbose=False)
            cls, best = None, 0.0
            if results[0].boxes:
                for box in results[0].boxes:
                    raw = model.names[int(box.cls[0])]
                    label = CLASS_TRANSLATION.get(raw, raw)
                    if label is None or label not in DISTANCES:
                        continue
                    conf = float(box.conf[0])
                    if label in ("Moderate Defect", "Severe Defect", "Unprocessed"):
                        cls = label
                        break
                    if conf > best:
                        best, cls = conf, label
            if cls:
                last_trigger = current_time
                cv2.imwrite(os.path.join(out_dir, f"frame_{mode}.jpg"), frame)
                with open(csv_path, "a", newline="", encoding="utf-8") as f:
                    csv.writer(f).writerow([time.strftime("%Y-%m-%d %H:%M:%S"), cls, 0, "ZXXXX", "A"])
                    f.flush()
                    os.fsync(f.fileno())
                wait = max(DISTANCES[cls] - OFFSET_METERS, 0) / CONVEYOR_SPEED
                with lock:
                    task_queue.append({"t0": current_time, "trigger_time": current_time + wait,
                                       "cls": cls, "station": STATION[cls]})
            windows.append((t_inf0, time.time()))
            inferred = True
        if mode == "loop":
            dispatch_due(time.time())
        if show:
            cv2.imshow("Sistem Sorting Tesis", frame)
            cv2.waitKey(1)
        now = time.time()
        if not inferred:
            loop_periods.append(now - prev)
        prev = now
        if now > t_end:
            break
    stop.set()
    if mode == "thread":
        th.join()
    return dispatched, windows, loop_periods


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--weights", default=os.path.join(HERE, "..", "train", "yolov8n_2025-12-22", "best.pt"))
    ap.add_argument("--frames", required=True)
    ap.add_argument("--units", type=int, default=60)
    ap.add_argument("--fps", type=float, default=30.0)
    ap.add_argument("--glare", type=float, default=0.4, help="seconds a workpiece stays in the trigger zone")
    ap.add_argument("--no-display", action="store_true")
    ap.add_argument("--seed", type=int, default=1)
    a = ap.parse_args()

    files = sorted(os.path.join(a.frames, f) for f in os.listdir(a.frames) if f.lower().endswith((".jpg", ".png")))
    triggers = [cv2.imread(f) for f in files]
    background = np.minimum(triggers[0], 90).astype(np.uint8)
    rng = random.Random(a.seed)
    arrivals, t = [], 3.0
    for _ in range(a.units):
        arrivals.append(t)
        t += rng.uniform(5.0, 7.0)

    model = YOLO(a.weights)
    model.predict(triggers[0], conf=0.5, verbose=False)           # warm-up, untimed
    out_dir = tempfile.mkdtemp()
    if not a.no_display:
        cv2.namedWindow("Sistem Sorting Tesis", cv2.WINDOW_NORMAL)
        cv2.resizeWindow("Sistem Sorting Tesis", 1536, 864)

    open(os.path.join(HERE, "loop_periods.csv"), "w").write("mode,period_ms\n")
    rows, res = [], {"date": time.strftime("%Y-%m-%d %H:%M:%S"), "os": platform.platform(),
                     "python": platform.python_version(), "units_per_mode": a.units, "camera_fps": a.fps,
                     "glare_s": a.glare, "display": not a.no_display, "frames": len(files)}
    for mode in ("loop", "thread"):
        d, w, lp = run(mode, model, triggers, background, arrivals, a.fps, a.glare, out_dir, not a.no_display)
        delays, inside = [], []
        for x in d:
            delay = x["dispatched"] - x["trigger_time"]
            during = any(s <= x["trigger_time"] < e for s, e in w)
            delays.append(delay)
            if during:
                inside.append(delay)
            rows.append([mode, x["cls"], x["station"], f"{x['t0']:.4f}", f"{x['trigger_time']:.4f}",
                         f"{x['dispatched']:.4f}", f"{delay * 1000:.2f}", int(during)])
        inf = [e - s for s, e in w]
        res[mode] = {"commands": len(d), "triggers": len(w),
                     "releases_inside_inference": len(inside),
                     "dispatch_delay": summary(delays),
                     "dispatch_delay_inside_inference": summary(inside),
                     "inference_duration": summary(inf),
                     "loop_period_without_inference": summary(lp)}
        with open(os.path.join(HERE, "loop_periods.csv"), "a") as f:
            for p in lp:
                f.write(f"{mode},{p * 1000:.2f}\n")
    cv2.destroyAllWindows()
    with open(os.path.join(HERE, "dispatch_results.csv"), "w", newline="") as f:
        wr = csv.writer(f)
        wr.writerow(["mode", "class", "station", "t0", "scheduled", "dispatched", "delay_ms", "release_inside_inference"])
        wr.writerows(rows)
    with open(os.path.join(HERE, "dispatch_summary.json"), "w") as f:
        json.dump(res, f, indent=2)
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
