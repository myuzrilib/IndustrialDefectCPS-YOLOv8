"""Evaluate a checkpoint on a split of the Roboflow v7 export (paper Section 2.2).

Ground-truth boxes are taken from the split's COCO file (`_annotations.coco.json`), so only
the images of the split are needed. Two evaluations are run:

* the whole split, and
* the images that are NOT frames of a video that also supplied training frames
  (video-disjoint subset), using the training split's COCO file to find those videos.

For each it writes Ultralytics detection metrics (per class) and, on images whose
ground truth contains exactly one quality grade, the class decision the host makes
(`final.py`: confidence 0.5, defect grades take priority, otherwise the most confident
grade), as an accuracy and a confusion matrix.

Usage:
    python eval_split.py --images <folder that contains the split's .jpg files, searched recursively>
                         --coco <that split's _annotations.coco.json>
                         --train-coco ../data/roboflow_v7/train_annotations.coco.json
                         [--weights yolov8n_2025-12-22/best.pt] [--out eval_out]
"""
import argparse, json, os, re, shutil, sys
from collections import Counter

import numpy as np
from ultralytics import YOLO

GRADES = ["cok iyi", "yari iyi", "iyi cig", "curuk", "cok kotu"]   # five sorting grades
PRIORITY = ["yari iyi", "curuk", "iyi cig"]                        # host: defects first
VIDEO = re.compile(r"(.*_(?:mp4|MOV))-\d+")


def host_decision(result, names):
    """Replicates the class decision of final.py."""
    best, best_conf = None, 0.0
    for b in result.boxes:
        raw = names[int(b.cls[0])]
        conf = float(b.conf[0])
        if raw not in GRADES:
            continue
        if raw in PRIORITY:
            return raw
        if conf > best_conf:
            best, best_conf = raw, conf
    return best


def main():
    ap = argparse.ArgumentParser()
    here = os.path.dirname(os.path.abspath(__file__))
    ap.add_argument("--images", required=True, help="folder searched recursively for the split's images")
    ap.add_argument("--coco", required=True)
    ap.add_argument("--train-coco", default=os.path.join(here, "..", "data", "roboflow_v7", "train_annotations.coco.json"))
    ap.add_argument("--weights", default=os.path.join(here, "yolov8n_2025-12-22", "best.pt"))
    ap.add_argument("--out", default="eval_out")
    ap.add_argument("--name", default="split")
    a = ap.parse_args()

    model = YOLO(a.weights)
    names = model.names
    idx = {v: k for k, v in names.items()}

    coco = json.load(open(a.coco, encoding="utf-8"))
    cats = {c["id"]: c["name"] for c in coco["categories"]}
    train = json.load(open(a.train_coco, encoding="utf-8"))
    train_videos = {VIDEO.match(i["extra"]["name"]).group(1)
                    for i in train["images"] if VIDEO.match(i["extra"]["name"])}

    root = os.path.abspath(os.path.join(a.out, a.name + "_dataset"))
    shutil.rmtree(root, ignore_errors=True)
    os.makedirs(os.path.join(root, "images"))
    os.makedirs(os.path.join(root, "labels"))

    anns = {}
    for an in coco["annotations"]:
        anns.setdefault(an["image_id"], []).append(an)

    found = {}
    for d, _, files in os.walk(a.images):          # the images may sit anywhere under --images
        for fn in files:
            found.setdefault(fn, os.path.join(d, fn))
    rows, missing = [], []
    for im in coco["images"]:
        src = found.get(im["file_name"])
        if src is None:
            missing.append(im["file_name"])
            continue
        dst = os.path.join(root, "images", im["file_name"])
        shutil.copyfile(src, dst)
        W, H = im["width"], im["height"]
        lines, grades = [], []
        for an in anns.get(im["id"], []):
            name = cats[an["category_id"]]
            if name not in idx:
                continue
            x, y, w, h = an["bbox"]
            lines.append(f"{idx[name]} {(x + w / 2) / W:.6f} {(y + h / 2) / H:.6f} {w / W:.6f} {h / H:.6f}")
            if name in GRADES:
                grades.append(name)
        with open(os.path.join(root, "labels", os.path.splitext(im["file_name"])[0] + ".txt"), "w") as f:
            f.write("\n".join(lines))
        m = VIDEO.match(im["extra"]["name"])
        shared = bool(m and m.group(1) in train_videos)
        rows.append(dict(path=dst, file=im["file_name"], source=im["extra"]["name"],
                         grades=sorted(set(grades)), shared_video=shared))
    if missing:
        print(f"WARNING: {len(missing)} images listed in the COCO file were not found, e.g. {missing[0]}")
    if not rows:
        sys.exit("no images found")

    subsets = {"all": rows, "video_disjoint": [r for r in rows if not r["shared_video"]]}
    report = {"weights": os.path.abspath(a.weights), "coco": os.path.abspath(a.coco),
              "images_found": len(rows), "images_missing": len(missing)}

    for sname, sub in subsets.items():
        lst = os.path.join(root, f"{sname}.txt")
        with open(lst, "w") as f:
            f.write("\n".join(r["path"] for r in sub))
        yml = os.path.join(root, f"{sname}.yaml")
        with open(yml, "w") as f:
            f.write(f"path: {root}\ntrain: {lst}\nval: {lst}\nnames:\n")
            for k in sorted(names):
                f.write(f"  {k}: '{names[k]}'\n")
        m = model.val(data=yml, split="val", imgsz=640, batch=8, plots=True, verbose=False,
                      project=os.path.abspath(a.out), name=f"{a.name}_{sname}", exist_ok=True)
        per = {}
        for i, c in enumerate(m.box.ap_class_index):
            p, r, ap50, ap = m.box.class_result(i)
            per[names[int(c)]] = dict(P=round(float(p), 4), R=round(float(r), 4),
                                      AP50=round(float(ap50), 4), AP50_95=round(float(ap), 4))
        grade_ap50 = [per[g]["AP50"] for g in GRADES if g in per]
        grade_ap = [per[g]["AP50_95"] for g in GRADES if g in per]

        single = [r for r in sub if len(r["grades"]) == 1]
        cm = {g: Counter() for g in GRADES}
        correct = 0
        for r in single:
            res = model.predict(r["path"], conf=0.5, verbose=False)[0]
            pred = host_decision(res, names) or "none"
            cm[r["grades"][0]][pred] += 1
            correct += pred == r["grades"][0]
        report[sname] = dict(
            images=len(sub),
            instances_per_class=dict(Counter(n for r in sub for n in r["grades"])),
            all_classes=dict(mAP50=round(float(m.box.map50), 4), mAP50_95=round(float(m.box.map), 4)),
            five_grades=dict(mAP50=round(float(np.mean(grade_ap50)), 4) if grade_ap50 else None,
                             mAP50_95=round(float(np.mean(grade_ap)), 4) if grade_ap else None),
            per_class=per,
            host_decision=dict(images_with_one_grade=len(single), correct=correct,
                               accuracy=round(correct / len(single), 4) if single else None,
                               confusion={g: dict(cm[g]) for g in GRADES}),
        )
        print(sname, json.dumps(report[sname]["five_grades"]), report[sname]["host_decision"]["accuracy"])

    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, f"{a.name}_report.json"), "w") as f:
        json.dump(report, f, indent=2)
    with open(os.path.join(a.out, f"{a.name}_images.csv"), "w", encoding="utf-8") as f:
        f.write("file,source,grades,shared_video\n")
        for r in rows:
            f.write(f"\"{r['file']}\",\"{r['source']}\",\"{';'.join(r['grades'])}\",{int(r['shared_video'])}\n")


if __name__ == "__main__":
    main()
