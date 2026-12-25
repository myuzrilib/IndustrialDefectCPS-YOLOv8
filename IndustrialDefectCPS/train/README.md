# Training

Two checkpoints are provided. **The one used in the demonstration runs, and in the paper,
is the YOLOv8n detector in `yolov8n_2025-12-22/`.** The YOLOv8s-seg checkpoint in
`best.pt/` was trained later on the dataset archived on Zenodo and was not used in the
runs.

| | `yolov8n_2025-12-22/best.pt` | `best.pt/best.pt` |
|---|---|---|
| Used in the demonstration runs | **yes** | no |
| Task | detection | instance segmentation |
| Base model | `yolov8n.pt` | `yolov8s-seg.pt` |
| Trained | 22 Dec 2025 (Google Colab) | finished 2 May 2026 |
| Epochs / image size / batch | 50 / 640 / 16 | 150 (best epoch 148) / 640 / 32 |
| Classes | 7: the six below and a stray label `0` (ignored by the host) | 6: `cok iyi`, `cok kotu`, `curuk`, `iyi cig`, `kusur`, `yari iyi` |
| Validation, as stored in the checkpoint | box mAP@0.5 90.9%, mAP@0.5:0.95 81.3% (P 86.8%, R 87.8%) | box 93.3% / 88.7%; mask 93.4% / 86.6% |
| Training data | Roboflow version 7 of the image set, 665 source images split 491 / 110 / 64 (`../data/roboflow_v7/`) | the dataset on Zenodo (10.5281/zenodo.19928743) |
| Size / SHA-256 | 6.2 MB / `7c18c52e…023d` | 23.9 MB / `28a1b9aa…aa3d` |

The validation figures are the `train_metrics` stored in each checkpoint, so anyone can
read them back with `torch.load(path, weights_only=False)["train_metrics"]`.
For the YOLOv8n checkpoint, a re-evaluation on the validation and test splits, including
the images that share no video with training, is in [`eval_v7/`](eval_v7/) (`eval_split.py`).

**How the run-time model was identified.** The host saves the frame that triggered each
classification, with the predicted class in the file name, and the frame it saves is the
frame the model saw. On 17 such frames from runs on 29 and 30 Dec 2025, 22 Jan 2026 and
2 Feb 2026, the YOLOv8n checkpoint reproduced the recorded class in 17 of 17 cases and the
YOLOv8s-seg checkpoint in 2 of 17 (`runtime_model_check.csv`; prediction at confidence 0.5
with the class priority of `final.py`). The later model should therefore not be assumed to
transfer to the cell's camera without retraining or validation on its frames.

## `yolov8s.py`

The training script for the YOLOv8s-seg checkpoint, with its hyperparameters: 150 epochs,
patience 20, batch 32, 640 px, AdamW (lr0 0.001, lrf 0.01, weight decay 0.0005), HSV,
±10° rotation, 0.7 scale, 2° shear, mosaic, mixup 0.1, copy-paste 0.1 and horizontal flip.
Edit `DATA_PATH` to point at your dataset root, then run `python yolov8s.py`. It
validates, prints the metrics and exports an ONNX copy as its final step.

The training script of the YOLOv8n checkpoint was not kept; its arguments are stored in
the checkpoint (`train_args`).
