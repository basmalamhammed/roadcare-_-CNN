import json
import sys
from collections import Counter
from pathlib import Path

folder = Path(sys.argv[1])
data = json.loads((folder / "_annotations.coco.json").read_text(encoding="utf-8"))

cats = {c["id"]: c["name"] for c in data["categories"]}
print("الفئات:", cats)
print("عدد الصور:", len(data["images"]))

per_image = {}
for a in data["annotations"]:
    per_image.setdefault(a["image_id"], set()).add(cats[a["category_id"]])

print("صور من غير أي علامة:", len(data["images"]) - len(per_image))
print("عدد الصور في كل فئة:", dict(Counter(n for s in per_image.values() for n in s)))
print("صور فيها أكتر من فئة:", sum(len(s) > 1 for s in per_image.values()))