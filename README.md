# Industrial Defect CPS — a low-cost cyber-physical sorting cell

A conveyor-paced quality-inspection cell that classifies each component with a YOLOv8n
detector on a passively cooled laptop CPU and deflects it into one of four bins with
servo-driven arms. The sensing, computing and actuation components cost about **US$510**
(itemised in the paper); the conveyor was existing laboratory equipment and is not included.

Everything needed to rebuild it is in this repository. The images are on Roboflow Universe
and Zenodo (see [Dataset](#dataset)).

| | |
|---|---|
| Perception | USB webcam in an enclosed chamber; YOLOv8n detector (Dec 2025), five quality grades used for sorting |
| Inference host | Acer Swift 1 (Pentium Silver N6000), passively cooled, CPU only. Inference plus frame save: median 0.31 s, 95th percentile 0.37 s ([measured](IndustrialDefectCPS/inference/latency_measurement/)). Release times are scheduled from the frame's acquisition timestamp, but the single-threaded loop can delay dispatch by up to one inference (at most 0.27 s measured) |
| Control | ESP32 over USB serial at 115,200 baud → PCA9685 16-channel PWM controller |
| Actuation | Four MG995 servos at 0.50, 1.00, 1.50 and 2.00 m from the camera, powered at 6.2 V from a separate adjustable supply |
| Belt speed | 0.0467 m/s (belt timed over 1 m) |
| Reporting | Streamlit dashboard reading the event log live |
| Accuracy | Test split: mAP@0.5 **96.4%** over the five grades (98.7% on the images that share no video with training); host class decision correct on 38 of 40 test images ([evaluation](IndustrialDefectCPS/train/eval_v7/)). No sorting success rate is claimed |

## Layout

```
hardware/                      printed brackets, drawings, parametric CAD source
simulation/                    Monte Carlo timing simulation (paper Section 4.3, Figs. 4–5)
IndustrialDefectCPS/
├── Edge PLC/plc_system/       ESP32 firmware
├── inference/                 host application and the event log
├── dashboard/                 Streamlit operator dashboard
├── train/                     both checkpoints and the training script of the later one
└── data/                      dataset configuration and the split of the run-time model's data
```

Each directory has its own README with what the files do and how to run them.

## How it works

**Perception.** A webcam images each component inside an enclosed chamber under
controlled illumination. The host runs the detector on the triggering frame and assigns a
quality grade.

**Actuation.** Each deflection station is two 3D-printed PLA brackets and one hand-formed
PVC blade. The fixed bracket carries the servo and clamps to the conveyor frame through a
slot that sets the servo height. The moving arm is keyed to the rectangular servo horn by
a pocket in the underside of its plate, so arm, blade and horn turn as one rigid body.

**Gated deflection.** The host delays serial dispatch by a commanded interval measured
from the detection frame, and the arm then stays open for 5,000 ms. A component is
deflected if it arrives anywhere inside that window rather than at one precise instant.
The schedule is open-loop: it depends on the belt-speed constant and the station
distances, and the paper's simulation (`simulation/`) shows how much error in each the
window tolerates — at the farthest station only about −4.5% to +2.5% of belt speed.

**Reporting.** The host writes one row per event to a CSV log. The dashboard reads that
file every five seconds and shows live counts, defect rate, class distribution, a
per-minute trend, and an alarm when defects arrive consecutively.

## Quick start

```bash
python -m venv venv && source venv/bin/activate
pip install opencv-python ultralytics pyserial numpy tqdm streamlit pandas plotly pydrive2

# terminal 1 — the sorting loop
cd IndustrialDefectCPS/inference && python final.py

# terminal 2 — the operator dashboard
cd IndustrialDefectCPS/dashboard && streamlit run dashboard.py
```

Set `SERIAL_PORT` and the camera index in `final.py` first; see
`IndustrialDefectCPS/README.md` for the full bring-up procedure.

## Dataset

Two versions of the annotated image set exist (details in
[`IndustrialDefectCPS/data/`](IndustrialDefectCPS/data/)):

- **Roboflow version 7 (22 Dec 2025)** — used to train the YOLOv8n detector that ran in the
  demonstration runs. 665 source images, split 491 / 110 / 64 before the training split was
  augmented threefold (1,647 images). Images:
  [Roboflow Universe](https://universe.roboflow.com/takemicchi/objek-kusur-tespiti-rnrqn/dataset/7);
  annotations and split: `IndustrialDefectCPS/data/roboflow_v7/`. A third of the validation
  and test images are frames of videos that also supplied training frames; evaluating
  without them gives the same or higher scores ([evaluation](IndustrialDefectCPS/train/eval_v7/)).
- **Later version (Zenodo)** — used for the YOLOv8s-seg checkpoint. 665 source images, split
  333 / 173 / 159 before augmentation: [10.5281/zenodo.19928743](https://doi.org/10.5281/zenodo.19928743)

The models grade five quality levels — `cok iyi`, `yari iyi`, `iyi cig`, `curuk`,
`cok kotu` — which map to four physical stations, two of them sharing the station at
2.00 m. A defect-region label (`kusur`) and, in version 7, a stray label `0` are ignored
for sorting.

## Model

Two checkpoints are in `IndustrialDefectCPS/train/`:

| Checkpoint | Used in the runs | Validation (stored in checkpoint) | Inference + save on the host |
|---|---|---|---|
| `yolov8n_2025-12-22/best.pt` — YOLOv8n detector, 50 epochs, 640 px | **yes** | box mAP@0.5 90.9%, mAP@0.5:0.95 81.3% | median 0.31 s |
| `best.pt/best.pt` — YOLOv8s-seg, 150 epochs, 640 px, May 2026 | no | box 93.3% / 88.7%, mask 93.4% / 86.6% | median 1.08 s |

The run-time model was identified from the frames the host saved, whose file names carry the
predicted class: the YOLOv8n checkpoint reproduces 17 of 17 recorded classes, the
YOLOv8s-seg checkpoint 2 of 17 (`train/runtime_model_check.csv`). Copy the YOLOv8n
checkpoint beside `final.py` as `best.pt` to reproduce the cell. The later model has not
been validated on the cell's camera.

## Licensing

| Path | Licence |
|---|---|
| `hardware/` | CERN-OHL-S v2 |
| everything else | MIT (see `LICENSE`) |
| image dataset (Roboflow Universe, Zenodo, `data/roboflow_v7/`) | CC BY 4.0 |

## A note on sorting success

Earlier versions of this README, and the preprint, reported a sorting success rate for a
run on 1 February 2026. That figure has been withdrawn: the outcome of each sorting event
was not recorded in a form that can be verified. No sorting success rate is claimed for
this cell. See the paper for what was evaluated.

The preprint and earlier versions of this README also attributed the runs to the
YOLOv8s-seg checkpoint and reported its accuracy. The runs used the YOLOv8n detector
described above.

## Citation

See `CITATION.cff`.

## Authors

**Muh Yuzril Ihza Baharuddin** — main researcher and developer
**Prof. Dr. Birol Elevli**, Ondokuz Mayıs Üniversitesi — academic supervisor

Part of a Master's thesis on real-time industrial quality control, *Derin Öğrenme ve
Üretim Yürütme Sistemi (ÜYS)*.
