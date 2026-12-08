"""
prepare_dataset.py
------------------
بيجهّز الصور للتدريب: بيقسمها Train / Val / Test ويطبع تقرير سريع.

الشكل المتوقع للمجلد المصدر (raw_data):
    raw_data/
        pothole/   صور حفر
        crack/     صور شروخ
        none/      صور طريق سليم

الاستخدام:
    python prepare_dataset.py --src raw_data --out data
"""
import argparse
import random
import shutil
from pathlib import Path

IMG_EXT = {".jpg", ".jpeg", ".png", ".webp"}
CLASSES = ["pothole", "crack", "none"]


def split_class(files, train=0.7, val=0.15, seed=42):
    files = sorted(files)
    random.Random(seed).shuffle(files)
    n = len(files)
    n_train = int(n * train)
    n_val = int(n * val)
    return {
        "train": files[:n_train],
        "val": files[n_train:n_train + n_val],
        "test": files[n_train + n_val:],
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default="raw_data")
    ap.add_argument("--out", default="data")
    args = ap.parse_args()

    src, out = Path(args.src), Path(args.out)
    if not src.exists():
        raise SystemExit(f"المجلد {src} مش موجود. اعمليه وحطي فيه مجلد لكل فئة: {CLASSES}")

    if out.exists():
        shutil.rmtree(out)

    report = {}
    for cls in CLASSES:
        cls_dir = src / cls
        if not cls_dir.exists():
            print(f"تحذير: مفيش مجلد {cls_dir}، هتتخطى الفئة دي")
            continue
        files = [p for p in cls_dir.iterdir() if p.suffix.lower() in IMG_EXT]
        if not files:
            print(f"تحذير: مفيش صور في {cls_dir}")
            continue
        for split, items in split_class(files).items():
            dest = out / split / cls
            dest.mkdir(parents=True, exist_ok=True)
            for f in items:
                shutil.copy2(f, dest / f.name)
            report[(cls, split)] = len(items)

    print("\nتقرير التقسيم")
    print(f"{'الفئة':<10}{'train':>8}{'val':>8}{'test':>8}")
    for cls in CLASSES:
        row = [report.get((cls, s), 0) for s in ("train", "val", "test")]
        print(f"{cls:<10}{row[0]:>8}{row[1]:>8}{row[2]:>8}")

    counts = [sum(report.get((c, s), 0) for s in ("train", "val", "test")) for c in CLASSES]
    nonzero = [c for c in counts if c]
    if nonzero and max(nonzero) > 3 * min(nonzero):
        print("\nتنبيه: الفئات مش متوازنة (فرق كبير في العدد). ده هيأثر على الموديل.")


if __name__ == "__main__":
    main()