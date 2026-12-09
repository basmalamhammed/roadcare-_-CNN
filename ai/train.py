import json
import numpy as np
import tensorflow as tf
from tensorflow import keras
from sklearn.metrics import confusion_matrix, classification_report

DATA = "data"
IMG_SIZE = (224, 224)
BATCH = 32
EPOCHS_HEAD = 5
EPOCHS_FINE = 20

train_ds = keras.utils.image_dataset_from_directory(
    f"{DATA}/train", image_size=IMG_SIZE, batch_size=BATCH, seed=42
)
val_ds = keras.utils.image_dataset_from_directory(
    f"{DATA}/val", image_size=IMG_SIZE, batch_size=BATCH, shuffle=False
)
test_ds = keras.utils.image_dataset_from_directory(
    f"{DATA}/test", image_size=IMG_SIZE, batch_size=BATCH, shuffle=False
)
classes = train_ds.class_names
print("Classes:", classes)
with open("classes.json", "w") as f:
    json.dump(classes, f)

autotune = tf.data.AUTOTUNE
train_ds = train_ds.prefetch(autotune)
val_ds = val_ds.prefetch(autotune)
test_ds = test_ds.prefetch(autotune)

augment = keras.Sequential([
    keras.layers.RandomFlip("horizontal"),
    keras.layers.RandomRotation(0.05),
    keras.layers.RandomZoom(0.15),
    keras.layers.RandomBrightness(0.2),
    keras.layers.RandomContrast(0.2),
])

base = keras.applications.EfficientNetB0(
    include_top=False,
    weights="imagenet",
    input_shape=IMG_SIZE + (3,),
    pooling="avg",
)
base.trainable = False

inputs = keras.Input(shape=IMG_SIZE + (3,))
x = augment(inputs)
x = base(x, training=False)
x = keras.layers.Dropout(0.3)(x)
outputs = keras.layers.Dense(len(classes), activation="softmax")(x)
model = keras.Model(inputs, outputs)

checkpoint = keras.callbacks.ModelCheckpoint(
    "roadcare_cnn.keras", monitor="val_accuracy", save_best_only=True
)

model.compile(
    optimizer=keras.optimizers.Adam(1e-4),
    loss="sparse_categorical_crossentropy",
    metrics=["accuracy"],
)
model.fit(train_ds, validation_data=val_ds, epochs=EPOCHS_HEAD, callbacks=[checkpoint])

base.trainable = True
model.compile(
    optimizer=keras.optimizers.Adam(5e-5),
    loss="sparse_categorical_crossentropy",
    metrics=["accuracy"],
)
model.fit(train_ds, validation_data=val_ds, epochs=EPOCHS_FINE, callbacks=[checkpoint])

best = keras.models.load_model("roadcare_cnn.keras")
labels = np.concatenate([y.numpy() for _, y in test_ds])
preds = np.argmax(best.predict(test_ds), axis=1)

print("\nTest accuracy:", float((preds == labels).mean()))
print("\nConfusion matrix (rows = truth, columns = prediction):")
print(classes)
print(confusion_matrix(labels, preds))
print(classification_report(labels, preds, target_names=classes))