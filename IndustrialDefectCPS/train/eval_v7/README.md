# Evaluation of the run-time YOLOv8n checkpoint on Roboflow version 7

Run on 25 December 2026 on the host laptop (Ultralytics 8.3.174, CPU) with
`../eval_split.py`, for the test (64 images) and validation (110 images) splits of
`../../data/roboflow_v7/`. Ground-truth boxes come from the COCO files of the export.
"Video-disjoint" excludes images that are frames of a video that also supplied training
frames. "Host decision" applies the class decision of `final.py` (confidence 0.5, defect
grades first, otherwise the most confident grade) to images whose ground truth holds one
grade.

| Split | Images | mAP@0.5, five grades | mAP@0.5:0.95, five grades | Host decision correct |
|---|---|---|---|---|
| test | 64 | 96.4% | 90.2% | 38 / 40 |
| test, video-disjoint | 43 | 98.7% | 94.8% | 37 / 37 |
| valid | 110 | 95.7% | 87.6% | 62 / 64 |
| valid, video-disjoint | 75 | 95.7% | 88.3% | 55 / 57 |

Over all labels, the validation split gives mAP@0.5 90.7% and mAP@0.5:0.95 81.4%,
reproducing the 90.9% and 81.3% stored in the checkpoint. The defect-region label `kusur`
is detected poorly (test mAP@0.5 56.8%); it is not used for sorting. All four wrong host
decisions assign a `cok iyi` workpiece to `yari iyi`.

These are 640 × 360 images of the proxies, not frames recorded by the cell during the
runs, whose true grades were not recorded.

`*_report.json` holds per-class precision, recall and AP and the confusion of the host
decision; `*_images.csv` lists every image with its source, grades and whether its video
also appears in training.
