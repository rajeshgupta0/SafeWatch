"""Runs the two models on a frame and applies the rules."""

import cv2
from ultralytics import YOLO

from . import config, draw, rules
from .modes import classes_needed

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
        self.zone = None  # set from the page while running, as parts of width and height
        self.active = set()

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

    def raise_alert(self, alerts, kind, track_id, hit, box, conf=None, detail=""):
        """Save the first time, and note that it is still going on for the alarm."""
        key = (kind, track_id)
        if self.confirm.update(key, hit):
            alerts.append({"kind": kind, "track": track_id, "box": box, "conf": conf, "detail": detail})
        if self.confirm.active(key):
            self.active.add(kind)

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
                conf = max((head["conf"] for head in bare), default=None)
                self.raise_alert(alerts, "no_helmet", bike_id, bare, zone, conf)
            if "triple" in self.checks:
                if riders >= 3:
                    notes.append((zone, f"{riders} on one bike"))
                self.raise_alert(alerts, "triple", bike_id, riders >= 3, zone)
        return alerts, notes

    def check_phones(self, people, phones):
        alerts, notes = [], []
        holders = rules.phone_holders(people, phones)
        for person_id, box in people.items():
            using = person_id in holders
            if using:
                notes.append((box, "Phone"))
            self.raise_alert(alerts, "phone", person_id, using, box)
        return alerts, notes

    def check_limit(self, people, frame):
        over = len(people) > self.people_limit
        if not over and ("limit", 0) in self.confirm.done:
            self.confirm.reset(("limit", 0))  # ready for the next time it fills up
        h, w = frame.shape[:2]
        alerts = []
        self.raise_alert(alerts, "limit", 0, over, (0, 0, w, h), detail=f"{len(people)} people")
        return alerts

    def check_places(self, shown, frame):
        alerts, notes = [], []
        h, w = frame.shape[:2]
        for o in shown:
            if "seen" in self.checks:
                self.raise_alert(alerts, "seen", o["id"], True, o["box"], detail=o["label"])
            if "zone" in self.checks and self.zone:
                area = (self.zone[0] * w, self.zone[1] * h, self.zone[2] * w, self.zone[3] * h)
                inside = rules.in_zone(o["box"], area)
                if inside:
                    notes.append((o["box"], "In marked area"))
                self.raise_alert(alerts, "zone", o["id"], inside, o["box"], detail=o["label"])
        return alerts, notes

    def process(self, frame, second=0):
        """Returns the marked frame, the alerts raised on it and the current numbers."""
        h, w = frame.shape[:2]
        self.active = set()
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
        a, n = self.check_places(shown, frame)
        alerts += a
        notes += n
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
            row = {"label": name, "now": now[name], "total": None, "up": None, "down": None, "lines": []}
            if "count" in self.checks:
                row["total"] = totals.get(name, 0)
            if self.line:
                row["up"], row["down"] = self.line.up[name], self.line.down[name]
            rows.append(row)
        return rows

    def draw(self, frame, shown, notes):
        out = frame.copy()
        h, w = out.shape[:2]
        scale, thick = draw.sizes(out)
        for o in shown:
            text = o["label"] if self.still else f'{o["label"]} {o["id"]}'
            draw.box(out, o["box"], text, COLOURS.get(o["label"], draw.INK), scale, thick)
        for box, text in notes:
            draw.box(out, box, text, draw.RED, scale, thick + 1, at_bottom=text.endswith("bike"))
        if self.line:
            y = int(self.line.y)
            cv2.line(out, (0, y), (w, y), draw.WHITE, thick + 2)
            cv2.line(out, (0, y), (w, y), draw.INK, thick)
        if self.zone and "zone" in self.checks:
            corners = (self.zone[0] * w, self.zone[1] * h, self.zone[2] * w, self.zone[3] * h)
            draw.box(out, corners, "Marked area", draw.YELLOW, scale, thick + 1)
        return out
