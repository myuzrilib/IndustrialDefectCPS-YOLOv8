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
