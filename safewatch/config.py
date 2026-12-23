import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = Path(os.environ.get("SAFEWATCH_DATA", ROOT / "data"))
UPLOADS = DATA / "uploads"
EVIDENCE = DATA / "evidence"
DATABASE = DATA / "safewatch.db"

OBJECT_MODEL = os.environ.get("OBJECT_MODEL", str(ROOT / "models" / "yolov8s.pt"))
FAST_MODEL = str(ROOT / "models" / "yolov8n.pt")
HELMET_MODEL = os.environ.get("HELMET_MODEL", str(ROOT / "models" / "helmet.pt"))
POSE_MODEL = os.environ.get("POSE_MODEL", str(ROOT / "models" / "yolov8n-pose.pt"))
TRACKER = str(ROOT / "models" / "tracker.yaml")

OBJECT_CONF = 0.30
HEAD_CONF = 0.30
NO_HELMET_CONF = 0.70  # lower values accuse riders whose helmet is seen from behind, see docs/results.md

FRAME_STEP = 2          # use every 2nd frame of a video, a laptop CPU cannot do all
CONFIRM_FRAMES = 8      # alert after 8 ...
CONFIRM_WINDOW = 12     # ... of the last 12 checked frames
COUNT_AFTER_FRAMES = 5  # ignore objects that flash for less than this

MAX_UPLOAD_MB = 500
VIDEO_TYPES = {".mp4", ".avi", ".mov", ".mkv", ".webm"}
PHOTO_TYPES = {".jpg", ".jpeg", ".png", ".webp"}

LYING_SECONDS = 3       # someone tying a shoe should not raise a fall alert
PHONE_PORT = int(os.environ.get("PHONE_PORT", 5443))
