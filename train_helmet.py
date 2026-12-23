"""Retrain the helmet model on your own photos.

    python train_helmet.py path/to/data.yaml

data.yaml is the file that Roboflow gives with a "YOLOv8" export. One class name must be
like "helmet" and one like "no helmet". Use a GPU, for example a free Colab one.
"""

import argparse
import shutil

from ultralytics import YOLO

from safewatch import config

parser = argparse.ArgumentParser(description="Retrain the helmet model")
parser.add_argument("data")
parser.add_argument("--epochs", type=int, default=50)
args = parser.parse_args()

model = YOLO(config.HELMET_MODEL)  # start from the present model, not from zero
model.train(data=args.data, epochs=args.epochs, imgsz=640)
after = YOLO(model.trainer.best).val(data=args.data, split="val")

print(f"mAP50 on the validation photos: {after.box.map50:.3f}")
shutil.copy(model.trainer.best, config.ROOT / "models" / "helmet_new.pt")
print("Saved models/helmet_new.pt. To use it, set HELMET_MODEL=models/helmet_new.pt")
