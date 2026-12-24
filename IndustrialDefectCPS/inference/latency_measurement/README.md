# Perception latency and dispatch delay on the host laptop

Measured on 24 December 2026 on the laptop that ran the cell (Acer Swift SF114-34, Intel
Pentium Silver N6000, Windows 10), with 12 frames recorded by the cell (1920 × 1080), for
both checkpoints in `../../train/`:

- `yolov8n/` — the YOLOv8n detector that ran in the demonstration runs. **These are the
  figures the paper uses.**
- `yolov8s-seg/` — the later YOLOv8s-seg checkpoint, which was not used in the runs. The
  paper uses it only as a heavier-model comparison.

Software at the time of measurement: Python 3.12.10, PyTorch 2.7.1 (CPU), Ultralytics
8.3.174, OpenCV 4.12.0. The versions used during the demonstration runs were not
recorded. Both measurements were made with ordinary background load.

## Perception latency (`../bench_latency.py`)

Each timed call is the call `final.py` makes after a trigger,
`model.predict(frame, conf=0.5, verbose=False)`, followed by `cv2.imwrite` of the frame.
200 calls were timed after loading the model and making 10 untimed calls.

| Inference + frame save | Median | 95th percentile | Maximum | First call after loading |
|---|---|---|---|---|
| YOLOv8n (used in the runs) | 0.31 s | 0.37 s | 0.55 s | 5.15 s |
| YOLOv8s-seg (later model) | 1.08 s | 1.96 s | 5.41 s | 4.95 s |

For YOLOv8n, inference alone took a median of 288 ms and the frame save 19 ms.

## Dispatch delay (`../dispatch_bench.py`)

A copy of the main loop of `final.py` replays the frames at the times workpieces would
reach the trigger zone (intervals uniform in 5–7 s, 30 frames per second, display on) and
records when each command would have been written to the serial port. Sixty workpieces
were run with dispatch in the main loop, as in `final.py`, and the same sixty with
dispatch in a separate thread that checks the queue every 2 ms.

| Dispatch delay | Median | 95th percentile | Maximum |
|---|---|---|---|
| YOLOv8n, main loop (as `final.py`) | 15 ms | 93 ms | 0.27 s |
| YOLOv8n, separate thread | 1.7 ms | 9.7 ms | 55 ms |
| YOLOv8s-seg, main loop | 17 ms | 0.33 s | 0.97 s |
| YOLOv8s-seg, separate thread | 1.4 ms | 18 ms | 61 ms |

With YOLOv8n, 3 of 60 releases in the main-loop run fell inside an inference and waited
0.09, 0.11 and 0.24 s; in the threaded run the 4 that did waited at most 7 ms. During the
threaded YOLOv8n run, background load lengthened some inferences to as much as 4.2 s
without affecting dispatch. With YOLOv8s-seg, 4 of 55 releases in the main-loop run fell
inside an inference and waited 0.30, 0.39, 0.77 and 0.97 s; in the threaded run the 7 that
did waited at most 2.8 ms. The loop period without inference had a median of 32–36 ms.

In each folder, `latency_summary.json` and `dispatch_summary.json` hold the summaries,
`latency_results.csv` one row per timed call, `dispatch_results.csv` one row per command
and `loop_periods.csv` the period of every loop iteration without inference.
