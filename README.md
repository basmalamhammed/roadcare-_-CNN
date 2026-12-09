# RoadCare

Road damage reporting for Egyptian streets. A citizen photographs a pothole, a CNN classifies the damage, and the municipality sees every report on a live map with a priority score.

Built as a full pipeline: dataset preparation, CNN training, an inference service, a REST backend, and two web frontends.

![status](https://img.shields.io/badge/status-active-17a398)

---

## What it does

**For the citizen**

- Report a pothole or a crack with one photo and their GPS location.
- Get a tracking code (`RC-000001`) back immediately.
- Track the report later and see its status and photo.

**For the municipality**

- A dashboard with every report on an OpenStreetMap view, colored by severity.
- Filter by status, move a report through the workflow, see live statistics.
- Duplicate reports within 30 m of an open report are merged into one record with a report count, so the same pothole does not show up five times.

---

## How it works

```
Citizen (browser)                      Dashboard (browser)
        |                                      |
        +------------------+-------------------+
                           |
                           v
                 FastAPI backend  (backend/main.py)
                 SQLite + uploaded images
                           |
                           |  POST /predict  (multipart image)
                           v
                 AI service  (ai/ai_service.py)
                           |
                           v
             EfficientNetB0 CNN  ->  pothole | crack | none
                                     + confidence
```

The backend is the only thing the browser talks to. It calls the AI service over HTTP, stores the result, and serves the two frontend pages itself.

---
## The model

| | |
|---|---|
| Architecture | EfficientNetB0, ImageNet weights, frozen base then fine-tuned |
| Input | 224 x 224 RGB |
| Classes | `pothole`, `crack`, `none` |
| Augmentation | horizontal flip, rotation, zoom, brightness, contrast |
| Training | 5 epochs head only at 1e-4, then 20 epochs fine-tune at 5e-5, Adam |
| Output | softmax over the three classes, best class plus its probability |

**Dataset preparation** (`ai/make_crops.py`)

The training data starts as COCO-format road imagery with bounding boxes around damage. The script turns it into a classification dataset:

- `pothole` and `crack` crops are square crops centered on the annotated box, up to 1000 per class.
- `none` is sampled from square patches of the same road images that contain no damage box at all, so the model learns what an intact road looks like instead of guessing.

`ai/prepare_dataset.py` then splits everything into train / validation / test (70 / 15 / 15, fixed seed) and warns when the classes are badly unbalanced.

**Training** (`ai/train.py`)

Two-stage transfer learning with a checkpoint on validation accuracy, then a held-out test pass that prints accuracy, a confusion matrix, and a per-class classification report.

### Results

Held-out test set, 450 images, 150 per class, never seen during training or checkpoint selection:

| Metric | Value |
|---|---|
| Test accuracy | **85.3%** |
| Macro F1 | 0.85 |

| Class | Precision | Recall | F1 | Support |
|---|---|---|---|---|
| `crack` | 0.88 | 0.87 | 0.87 | 150 |
| `none` | 0.79 | 0.96 | 0.87 | 150 |
| `pothole` | 0.92 | 0.73 | 0.81 | 150 |

Confusion matrix (rows = truth, columns = prediction, order `crack` / `none` / `pothole`):

```
[[130  13   7]
 [  3 144   3]
 [ 15  25 110]]
```

The weakest point is `pothole` recall at 0.73: about a quarter of real potholes come back as something else, mostly `none`. Precision on that class is high (0.92), so when the model does call something a pothole it is usually right.

**The main constraint here is the data, not the architecture.** Training used 700 crops per class, all cut from one public road-damage dataset. That is small for a three-class problem where two of the classes look alike: a shallow pothole in flat light is close to an intact road surface, and the `none` patches are sampled from the same roads as the damage crops, so the hardest negatives resemble the positives. A larger and more varied set, meaning more roads, more weather and lighting, and harder negative sampling, is where the biggest gain is, not in a heavier backbone.

Dataset: 2,100 training images (700 per class), 450 validation, 450 test.

---
## API

Full contract: [`docs/API_CONTRACT.md`](docs/API_CONTRACT.md). Interactive docs at `/docs`.

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/reports` | Submit a report (image, lat, lng) |
| `GET` | `/reports` | List reports, optional `?status=` |
| `GET` | `/reports/{tracking_code}` | Track one report |
| `PATCH` | `/reports/{id}/status` | Move a report through the workflow |
| `GET` | `/stats` | Dashboard statistics |
| `POST` | `/predict` | AI service, image in, damage type and confidence out |

### Report lifecycle

```
new  ->  confirmed  ->  in_progress  ->  resolved
   \->  rejected
```

Illegal transitions are rejected with `409`, so the dashboard cannot skip a step.

### Priority score

Each report gets a 0 to 100 score from three inputs: the damage type (a pothole weighs more than a crack), how many citizens reported the same spot, and the model confidence. `severity` is derived from the score, not from confidence alone, so a very confident crack still ranks below a pothole.

---

## Project structure

```
roadcare/
  ai/
    make_crops.py         COCO annotations -> classification crops
    inspect_coco.py       quick dataset stats
    prepare_dataset.py    train / val / test split
    train.py              EfficientNetB0 training + evaluation
    ai_service.py         FastAPI inference service
    models/               trained model and class names (not in git)
  backend/
    main.py               REST API + serves the frontend
    mock_api.py           in-memory API for frontend work without the model
  frontend/
    citizen.html          report and track pages
    dashboard.html        map, list, status workflow
    styles.css            shared stylesheet
  docs/
    API_CONTRACT.md       the agreement between the three parts
```

---

## Run it locally

Three processes. The backend needs the AI service running, and the browser only needs the backend.

**1. AI service**

```bash
cd ai
pip install -r requirements.txt
# put roadcare_cnn.keras and classes.json in ai/models/
uvicorn ai_service:app --port 8001
```

**2. Backend**

```bash
cd backend
pip install -r requirements.txt
uvicorn main:app --reload
```

**3. Open**

```
http://127.0.0.1:8000/            citizen page
http://127.0.0.1:8000/dashboard   dashboard
```

Working on the frontend without the model? Run `uvicorn mock_api:app --reload` instead and you get seeded data in memory.

---

## Deployment notes

- SQLite and the `images/` folder live on disk, so a host with a persistent volume is required. Free tiers that wipe the filesystem on restart will lose reports.
- The AI service runs inside the same container as the backend on Railway. `start.sh` starts both and waits for the model port before the backend boots.
- TensorFlow alone needs roughly 400 to 500 MB of RAM. On a 512 MB instance, converting the model to ONNX with `tf2onnx` and serving it with `onnxruntime` is the lighter path.

---
## Roadmap

- More training data: pothole crops from more roads, weather and lighting, plus harder negatives. This is the highest-value change for recall.
- Damage localization: return a bounding box, not just a class. The API already reserves the field.
- Before and after photos on the dashboard when a report is resolved.
- Replace SQLite with PostgreSQL for a multi-user deployment.
- Arabic interface for the citizen page.

---

## Stack

`Python` `FastAPI` `TensorFlow / Keras` `EfficientNetB0` `SQLite` `httpx` `Leaflet` `OpenStreetMap` `HTML/CSS/JS`