# Dataset configuration

Two versions of the annotated image set were used:

| Version | Used to train | Source images (train / valid / test) | Where |
|---|---|---|---|
| Roboflow v7, 22 Dec 2025 | the YOLOv8n detector **that ran in the demonstration runs** | 665 (491 / 110 / 64) | [`roboflow_v7/`](roboflow_v7/) (annotations and split) and Roboflow Universe |
| Later version (Zenodo) | the YOLOv8s-seg checkpoint (May 2026), not used in the runs | 665 (333 / 173 / 159) | [10.5281/zenodo.19928743](https://doi.org/10.5281/zenodo.19928743) |

The rest of this page describes the Zenodo version. `data.yaml` is the Ultralytics dataset
descriptor used to train the YOLOv8s-seg checkpoint.

The images themselves are not in this repository. Full dataset and annotations:
[10.5281/zenodo.19928743](https://doi.org/10.5281/zenodo.19928743)

## Partitions (Zenodo version)

665 original images of proxy spherical defects, split **333 / 173 / 159 before
augmentation**. The training partition is then augmented threefold, giving the
999 / 173 / 159 that `data.yaml` describes.

Splitting before augmenting is what keeps augmented copies of a training image out of the
validation and test partitions. It does not keep out frames of the same video, which in the v7 export make up
a third of the validation and test images (see `roboflow_v7/README.md`); this was not
checked for the Zenodo version.

Annotations are COCO segmentation polygons.

## Classes (Zenodo version)

`nc: 6`

| Class | Role |
|---|---|
| `cok iyi` | quality grade |
| `yari iyi` | quality grade |
| `iyi cig` | quality grade |
| `curuk` | quality grade |
| `cok kotu` | quality grade |
| `kusur` | defect region — not a sorting target |

Five grades, four physical stations: two grades share the station at 2.00 m. The mapping
from class to station lives in `../inference/final.py`.

## A note on the reported mAP

The headline mAP is a mean across all six categories, which differ in difficulty — the
defect-region category is not a quality grade. It is therefore not directly comparable to
a five-class grading accuracy. Per-class mAP was not reported separately.

## `path`

`data.yaml` carries an absolute path from the machine the model was trained on. Change it
to your own dataset root before training.
