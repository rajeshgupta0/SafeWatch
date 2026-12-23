"""Runs the two models on a frame and applies the rules."""

import cv2
from ultralytics import YOLO

from . import config, rules
from .modes import classes_needed

INK = (30, 28, 26)
WHITE = (255, 255, 255)
RED = (48, 48, 214)
COLOURS = {
    "motorcycle": (0, 196, 247), "bicycle": (120, 180, 60), "person": (214, 150, 60),
    "car": (90, 140, 0), "bus": (170, 90, 150), "truck": (40, 120, 230),
    "cell phone": (150, 60, 200), "laptop": (150, 150, 60), "book": (100, 100, 160),
}


class Detector:
    def __init__(self, objects, checks, line_at=0.5, people_limit=30, still=False, fast=False):
        self.objects = set(objects)
        self.checks = set(checks)
        self.line_at = line_at
        self.people_limit = people_limit
        self.still = still

        self.model = YOLO(config.FAST_MODEL if fast else config.OBJECT_MODEL)
        need = classes_needed(objects, checks)
        self.class_ids = [i for i, name in self.model.names.items() if name in need]
        self.helmet_model = YOLO(config.HELMET_MODEL) if self.checks & {"helmet", "triple"} else None

        # a photo has only one frame, so there is nothing to wait for
        need_frames = 1 if still else config.CONFIRM_FRAMES
        self.confirm = rules.Confirm(need_frames, config.CONFIRM_WINDOW)
        self.unique = rules.UniqueCount(1 if still else config.COUNT_AFTER_FRAMES)
        self.line = None

    def find_objects(self, frame):
        options = dict(classes=self.class_ids, verbose=False)
        if self.still:
            result = self.model(frame, conf=config.OBJECT_CONF, **options)[0]
            ids = range(1, len(result.boxes) + 1)
        else:
            # weak boxes are passed on as well: ByteTrack uses them to keep an old track
            # alive, but tracker.yaml does not let them start a new one
            result = self.model.track(frame, persist=True, conf=0.1, tracker=config.TRACKER, **options)[0]
            if result.boxes.id is None:
                return []
            ids = result.boxes.id.int().tolist()

        found = []
        for track_id, cls, box in zip(ids, result.boxes.cls.int().tolist(), result.boxes.xyxy.tolist()):
            self.unique.update(track_id, self.model.names[cls])
            found.append({"id": track_id, "label": self.unique.label(track_id), "box": box})
        return found

    def find_heads(self, frame):
        """Heads in the whole frame. Running this on a cut-out of each bike was tried first:
        the enlarged heads confused the model and black helmets came back as "Without Helmet".
        """
        result = self.helmet_model(frame, conf=config.HEAD_CONF, verbose=False)[0]
        heads = []
        for cls, conf, box in zip(result.boxes.cls.int().tolist(), result.boxes.conf.tolist(),
                                  result.boxes.xyxy.tolist()):
            name = self.helmet_model.names[cls].lower().replace("_", "").replace(" ", "").replace("-", "")
            if "helmet" not in name:
                continue  # a retrained model may also know number plates or riders
            no_helmet = name.startswith(("no", "without"))
            heads.append({"box": box, "conf": conf, "bare": no_helmet and conf >= config.NO_HELMET_CONF})
        return heads

    def check_bikes(self, frame, people, bikes):
        """Returns (alerts, notes). Notes are drawn on the frame, alerts are saved."""
        alerts, notes = [], []
        h, w = frame.shape[:2]
        all_heads = self.find_heads(frame) if bikes else []
        for bike_id, rider_ids in rules.match_riders(people, bikes).items():
            # YOLO sometimes puts bike and rider in one "motorcycle" box. Then there is no
            # person box, so look for heads in the bike box. A parked bike has none.
            rider_boxes = [people[i] for i in rider_ids] or [bikes[bike_id]]
            zone = rules.riding_zone(bikes[bike_id], rider_boxes, w, h)
            heads = rules.heads_of_riders(all_heads, rider_boxes)

            # riders hide each other, so use whichever count is higher
            riders = max(len(rider_ids), len(heads))
            bare = [head for head in heads if head["bare"]]

            if "helmet" in self.checks:
                if bare:
                    notes.append((bare[0]["box"], "No helmet"))
                if self.confirm.update(("no_helmet", bike_id), bare):
                    alerts.append(self.alert("no_helmet", bike_id, zone, max(b["conf"] for b in bare) if bare else None))
            if "triple" in self.checks:
                if riders >= 3:
                    notes.append((zone, f"{riders} on one bike"))
                if self.confirm.update(("triple", bike_id), riders >= 3):
                    alerts.append(self.alert("triple", bike_id, zone))
        return alerts, notes

    def check_phones(self, people, phones):
        alerts, notes = [], []
        holders = rules.phone_holders(people, phones)
        for person_id, box in people.items():
            using = person_id in holders
            if using:
                notes.append((box, "Phone"))
            if self.confirm.update(("phone", person_id), using):
                alerts.append(self.alert("phone", person_id, box))
        return alerts, notes

    def check_limit(self, people, frame):
        over = len(people) > self.people_limit
        if not over and ("limit", 0) in self.confirm.done:
            self.confirm.reset(("limit", 0))  # ready for the next time it fills up
        if self.confirm.update(("limit", 0), over):
            h, w = frame.shape[:2]
            return [self.alert("limit", 0, (0, 0, w, h))]
        return []

    @staticmethod
    def alert(kind, track_id, box, conf=None):
        return {"kind": kind, "track": track_id, "box": box, "conf": conf}

    def process(self, frame):
        """Returns the marked frame, the alerts raised on it and the current numbers."""
        h, w = frame.shape[:2]
        found = self.find_objects(frame)
        people = {o["id"]: o["box"] for o in found if o["label"] == "person"}
        bikes = {o["id"]: o["box"] for o in found if o["label"] == "motorcycle"}
        phones = [o["box"] for o in found if o["label"] == "cell phone"]

        alerts, notes = [], []
        if self.helmet_model:
            a, n = self.check_bikes(frame, people, bikes)
            alerts += a
            notes += n
        if "phone" in self.checks:
            a, n = self.check_phones(people, phones)
            alerts += a
            notes += n
        if "limit" in self.checks:
            alerts += self.check_limit(people, frame)

        shown = [o for o in found if o["label"] in self.objects]
        if "line" in self.checks and not self.still:
            if self.line is None:
                self.line = rules.LineCount(self.line_at * h, margin=0.01 * h)
            for o in shown:
                self.line.update(o["id"], o["label"], o["box"])

        return self.draw(frame, shown, notes), alerts, self.numbers(shown)

    def numbers(self, shown):
        now = {name: 0 for name in self.objects}
        for o in shown:
            now[o["label"]] += 1
        totals = self.unique.totals() if "count" in self.checks else {}
        rows = []
        for name in sorted(self.objects):
            row = {"label": name, "now": now[name], "total": None, "up": None, "down": None}
            if "count" in self.checks:
                row["total"] = totals.get(name, 0)
            if self.line:
                row["up"], row["down"] = self.line.up[name], self.line.down[name]
            rows.append(row)
        return rows

    def draw(self, frame, shown, notes):
        out = frame.copy()
        scale = max(0.45, frame.shape[1] / 1900)
        thick = max(1, round(frame.shape[1] / 640))
        for o in shown:
            label = o["label"] if self.still else f'{o["label"]} {o["id"]}'
            self.tag(out, o["box"], label, COLOURS.get(o["label"], INK), scale, thick)
        for box, text in notes:
            self.tag(out, box, text, RED, scale, thick + 1, at_bottom=text.endswith("bike"))
        if self.line:
            y = int(self.line.y)
            cv2.line(out, (0, y), (out.shape[1], y), WHITE, thick + 2)
            cv2.line(out, (0, y), (out.shape[1], y), INK, thick)
        return out

    @staticmethod
    def tag(img, box, text, colour, scale, thick, at_bottom=False):
        x1, y1, x2, y2 = map(int, box)
        cv2.rectangle(img, (x1, y1), (x2, y2), colour, thick)
        (tw, th), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, scale, 1)
        top = y2 - th - 8 if at_bottom else max(0, y1 - th - 8)
        cv2.rectangle(img, (x1, top), (x1 + tw + 8, top + th + 8), colour, -1)
        light = sum(colour) > 420
        cv2.putText(img, text, (x1 + 4, top + th + 3), cv2.FONT_HERSHEY_SIMPLEX, scale,
                    INK if light else WHITE, 1, cv2.LINE_AA)
