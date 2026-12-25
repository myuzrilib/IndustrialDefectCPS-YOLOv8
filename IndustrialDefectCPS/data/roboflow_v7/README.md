# Image set used to train the run-time model (Roboflow version 7)

The YOLOv8n detector that ran in the demonstration runs
(`../../train/yolov8n_2025-12-22/best.pt`) was trained on version 7 of the annotation
project, exported from Roboflow on 22 December 2025 (COCO segmentation format, CC BY 4.0).
The images can be downloaded from
<https://universe.roboflow.com/takemicchi/objek-kusur-tespiti-rnrqn/dataset/7>.
This folder keeps the annotation files of that export, as downloaded, so that the split
stays on record if the online version changes.

| Split | Source images | Images in the export |
|---|---|---|
| train | 491 | 1,473 (three augmented copies of each) |
| valid | 110 | 110 |
| test | 64 | 64 |
| total | 665 | 1,647 |

Preprocessing: resize to fit within 640 × 640. Augmentation of the training split only:
horizontal and vertical flips, 90° rotations, rotation within ±15°, brightness 0 to +17%,
exposure ±8%, salt-and-pepper noise on 1.73% of pixels.

Labels: `cok iyi`, `yari iyi`, `iyi cig`, `curuk`, `cok kotu`, `kusur` and a stray label
`0` that carries annotations in all three splits. The host ignores `0` and `kusur`
(`CLASS_TRANSLATION` in `../../inference/final.py`).

**Overlap between splits.** No source image appears in more than one split, but some
source images are frames extracted from the same video: 35 of the 110 validation images
and 21 of the 64 test images are frames of videos that also contributed training frames
(`split.csv`, column `video_also_in_train`). Evaluating the run-time model without these images gives the same or higher scores
(`../../train/eval_v7/`).

`split.csv` lists every source image with its split, the number of exported copies and,
for video frames, the source video.

The later version deposited on Zenodo (10.5281/zenodo.19928743), on which the YOLOv8s-seg
checkpoint was trained, has the same number of source images (665) split 333 / 173 / 159;
see `../README.md`.
