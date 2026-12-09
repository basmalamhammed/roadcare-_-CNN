import io
import json
from pathlib import Path

import numpy as np
from fastapi import FastAPI, File, HTTPException, UploadFile
from PIL import Image
from tensorflow import keras

MODEL_DIR = Path(__file__).parent / "models"
model = keras.models.load_model(MODEL_DIR / "roadcare_cnn.keras")
classes = json.loads((MODEL_DIR / "classes.json").read_text())

app = FastAPI(title="RoadCare AI Service")


@app.post("/predict")
async def predict(image: UploadFile = File(...)):
    try:
        img = Image.open(io.BytesIO(await image.read())).convert("RGB").resize((224, 224))
    except Exception:
        raise HTTPException(400, "Invalid image")
    batch = np.expand_dims(np.asarray(img, dtype="float32"), 0)
    probs = model.predict(batch, verbose=0)[0]
    idx = int(np.argmax(probs))
    return {
        "damage_type": classes[idx],
        "confidence": round(float(probs[idx]), 4),
        "bbox": None,
    }