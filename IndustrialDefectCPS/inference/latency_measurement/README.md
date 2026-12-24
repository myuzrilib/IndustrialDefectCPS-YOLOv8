# Perception latency on the host laptop

Measured on 24 December 2026 with `../bench_latency.py`, on the laptop that ran the cell
(Acer Swift SF114-34, Intel Pentium Silver N6000, Windows 10), with the checkpoint in
`../../train/best.pt/` and 12 frames recorded by the cell (1920 × 1080).

Each timed call is the call `final.py` makes after a trigger,
`model.predict(frame, conf=0.5, verbose=False)`, followed by `cv2.imwrite` of the frame.
200 calls were timed after loading the model and making 10 untimed calls.

| | Median | 95th percentile | Maximum |
|---|---|---|---|
| Inference | 1.06 s | 1.94 s | 5.39 s |
| Inference + frame save | 1.08 s | 1.96 s | 5.41 s |

The first call after loading the model took 4.95 s.

Software at the time of measurement: Python 3.12.10, PyTorch 2.7.1 (CPU), Ultralytics
8.3.174, OpenCV 4.12.0. The versions used during the demonstration runs were not
recorded. The measurement was made with ordinary background load.

`latency_summary.json` holds the full summary and `latency_results.csv` one row per call.

## Dispatch delay

Measured the same day with `../dispatch_bench.py`, a copy of the main loop of `final.py`
that replays the frames at the times workpieces would reach the trigger zone (intervals
uniform in 5–7 s, 30 frames per second, display on) and records when each command would
have been written to the serial port. Sixty workpieces were run with dispatch in the main
loop, as in `final.py`, and the same sixty with dispatch in a separate thread that checks
the queue every 2 ms.

| | Median | 95th percentile | Maximum |
|---|---|---|---|
| Main loop (as `final.py`) | 17 ms | 0.33 s | 0.97 s |
| Separate thread | 1.4 ms | 18 ms | 61 ms |

In the main-loop run, 4 of 55 releases fell inside an inference and waited 0.30, 0.39,
0.77 and 0.97 s. In the threaded run, the 7 releases that fell inside an inference waited
at most 2.8 ms. The loop period without inference had a median of 34 ms.

`dispatch_summary.json` holds the summary, `dispatch_results.csv` one row per command and
`loop_periods.csv` the period of every loop iteration without inference.
