"""
make_crops.py
-------------
بيحوّل داتا COCO (صور + مربعات حوالين الضرر) لمجلدات جاهزة للتصنيف:
    raw_data/pothole   raw_data/crack   raw_data/none

الاستخدام:
    python ai\\make_crops.py C:\\d\\train ai\\raw_data
"""
import json
import random
import sys
from pathlib import Path

from PIL import Image

SRC = Path(sys.argv[1])
OUT = Path(sys.argv[2])
MAX_PER_CLASS = 1000   # أقصى عدد صور لكل فئة
SIZE = 224             # حجم الصورة اللي هتدخل الـ CNN
MIN_SIDE = 40          # بنتجاهل المربعات الصغيرة جداً
rng = random.Random(42)

data = json.loads((SRC / "_annotations.coco.json").read_text(encoding="utf-8"))
cats = {c["id"]: c["name"] for c in data["categories"]}
images = {im["id"]: im for im in data["images"]}
LABEL = {"Potholes": "pothole", "Cracks": "crack"}


def square_crop(img, x, y, w, h):
    """قصّة مربعة حوالين المربع (من غير ما نشوّه الشكل)"""
    W, H = img.size
    side = int(min(max(w, h), W, H))
    cx, cy = x + w / 2, y + h / 2
    left = int(min(max(cx - side / 2, 0), W - side))
    top = int(min(max(cy - side / 2, 0), H - side))
    return img.crop((left, top, left + side, top + side))


def overlaps(a, b):
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    return not (ax + aw <= bx or bx + bw <= ax or ay + ah <= by or by + bh <= ay)


def save(img, label, name):
    folder = OUT / label
    folder.mkdir(parents=True, exist_ok=True)
    img.convert("RGB").resize((SIZE, SIZE)).save(folder / name, quality=92)


# 1) قصّات الحفر والشروخ
tasks = {"pothole": [], "crack": []}
boxes_by_image = {}
for a in data["annotations"]:
    name = cats[a["category_id"]]
    boxes_by_image.setdefault(a["image_id"], []).append(a["bbox"])
    x, y, w, h = a["bbox"]
    if name in LABEL and max(w, h) >= MIN_SIDE:
        tasks[LABEL[name]].append((a["image_id"], a["id"], a["bbox"]))

for label, items in tasks.items():
    rng.shuffle(items)
    for image_id, ann_id, (x, y, w, h) in items[:MAX_PER_CLASS]:
        img = Image.open(SRC / images[image_id]["file_name"])
        save(square_crop(img, x, y, w, h), label, f"{label[0]}_{ann_id}.jpg")

# 2) قصّات الطريق السليم: أجزاء مفيهاش أي مربع ضرر
none_count = 0
ids = list(images)
rng.shuffle(ids)
for image_id in ids:
    if none_count >= MAX_PER_CLASS:
        break
    img = Image.open(SRC / images[image_id]["file_name"])
    W, H = img.size
    if W < SIZE or H < SIZE:
        continue
    for _ in range(30):
        left, top = rng.randint(0, W - SIZE), rng.randint(0, H - SIZE)
        patch = (left, top, SIZE, SIZE)
        if not any(overlaps(patch, b) for b in boxes_by_image.get(image_id, [])):
            save(img.crop((left, top, left + SIZE, top + SIZE)), "none", f"n_{image_id}.jpg")
            none_count += 1
            break

for label in ("pothole", "crack", "none"):
    n = len(list((OUT / label).glob("*.jpg"))) if (OUT / label).exists() else 0
    print(f"{label}: {n} صورة")