"""Body part and gym modes. Both use the YOLO pose model."""

import cv2
from ultralytics import YOLO

from . import config, draw, gym, rules

BONES = {
    "head": [(0, 1), (0, 2), (1, 3), (2, 4)],
    "arms": [(5, 7), (7, 9), (6, 8), (8, 10)],
    "torso": [(5, 6), (5, 11), (6, 12), (11, 12)],
    "legs": [(11, 13), (13, 15), (12, 14), (14, 16)],
}
PART_COLOURS = {"head": (60, 170, 245), "arms": (214, 150, 60), "torso": (90, 140, 0), "legs": (170, 90, 150)}
# where each name is written: the middle of these points
NAMES = {
    "head": {"Head": (0, 1, 2)},
    "arms": {"Left arm": (7,), "Right arm": (8,)},
    "torso": {"Torso": (5, 6, 11, 12)},
    "legs": {"Left leg": (13,), "Right leg": (14,)},
}


class PoseBase:
    def __init__(self, still):
        self.still = still
        self.model = YOLO(config.POSE_MODEL)
        self.active = set()

    def find_people(self, frame):
        """List of (track id, box, points, confidence of each point)."""
        if self.still:
            result = self.model(frame, conf=0.35, verbose=False)[0]
            ids = range(1, len(result.boxes) + 1)
        else:
            result = self.model.track(frame, persist=True, conf=0.1, tracker=config.TRACKER, verbose=False)[0]
            if result.boxes.id is None:
                return []
            ids = result.boxes.id.int().tolist()
        if len(result.boxes) == 0:
            return []
        points = result.keypoints
        return list(zip(ids, result.boxes.xyxy.tolist(), points.xy.tolist(), points.conf.tolist()))

    @staticmethod
    def bones(img, points, conf, parts, thick):
        for part in parts:
            for a, b in BONES[part]:
                if conf[a] >= gym.MIN_CONF and conf[b] >= gym.MIN_CONF:
                    start, end = (tuple(map(int, points[i])) for i in (a, b))
                    cv2.line(img, start, end, PART_COLOURS[part], thick * 2, cv2.LINE_AA)
                    for spot in (start, end):
                        cv2.circle(img, spot, thick * 3, draw.WHITE, -1, cv2.LINE_AA)
                        cv2.circle(img, spot, thick * 3, PART_COLOURS[part], thick, cv2.LINE_AA)


class BodyParts(PoseBase):
    def __init__(self, parts, checks, still=False):
        super().__init__(still)
        self.parts, self.checks = parts, set(checks)
        self.unique = rules.UniqueCount(1 if still else config.COUNT_AFTER_FRAMES)
        self.down_since = {}
        self.reported = set()

    def lying_down(self, points, conf, box):
        if min(conf[i] for i in (5, 6, 11, 12)) < gym.MIN_CONF:
            return False
        shoulder = [(points[5][i] + points[6][i]) / 2 for i in (0, 1)]
        hip = [(points[11][i] + points[12][i]) / 2 for i in (0, 1)]
        return gym.lean(shoulder, hip) > 60 and box[2] - box[0] > box[3] - box[1]

    def process(self, frame, second=0):
        out, alerts = frame.copy(), []
        self.active = set()
        scale, thick = draw.sizes(out)
        people = self.find_people(frame)
        found = {}
        for track_id, box, points, conf in people:
            self.unique.update(track_id, "person")
            self.bones(out, points, conf, self.parts, thick)
            for part in self.parts:
                for name, spots in NAMES[part].items():
                    seen = [points[i] for i in spots if conf[i] >= gym.MIN_CONF]
                    if seen:
                        found[name] = found.get(name, 0) + 1
                        x, y = (sum(p[i] for p in seen) / len(seen) for i in (0, 1))
                        draw.label(out, x + 4 * thick, y, name, PART_COLOURS[part], scale)
            if "fall" in self.checks:
                self.check_fall(alerts, out, track_id, box, points, conf, second, scale, thick)

        row = {"label": "person", "now": len(people), "up": None, "down": None,
               "total": self.unique.totals().get("person", 0) if "count" in self.checks else None,
               "lines": [f"{name}: {n}" for name, n in found.items()]}
        return out, alerts, [row]

    def check_fall(self, alerts, out, track_id, box, points, conf, second, scale, thick):
        if not self.lying_down(points, conf, box):
            self.down_since.pop(track_id, None)
            self.reported.discard(track_id)
            return
        draw.box(out, box, "Lying down", draw.RED, scale, thick + 1)
        began = self.down_since.setdefault(track_id, second)
        if not self.still and second - began < config.LYING_SECONDS:
            return
        self.active.add("fall")
        if track_id not in self.reported:
            self.reported.add(track_id)
            alerts.append({"kind": "fall", "track": track_id, "box": box, "conf": None, "detail": ""})


class GymCoach(PoseBase):
    def __init__(self, exercise, checks, still=False):
        super().__init__(still)
        self.alert_on_form = "form" in checks
        self.coach = gym.Coach(exercise)
        self.person = None
        self.mistakes = 0

    def pick_person(self, people):
        """Stay with the same person, else take the biggest one."""
        for one in people:
            if one[0] == self.person:
                return one
        best = max(people, key=lambda one: rules.area(one[1]), default=None)
        self.person = best[0] if best else None
        return best

    def process(self, frame, second=0):
        out, alerts = frame.copy(), []
        self.active = set()
        scale, thick = draw.sizes(out)
        one = self.pick_person(self.find_people(frame))
        if one is None:
            self.coach.message = "Nobody in view"
        else:
            track_id, box, points, conf = one
            for text in self.coach.update(points, conf, second):
                self.mistakes += 1
                if self.alert_on_form:
                    # a new number each time: every mistake is its own alert
                    alerts.append({"kind": "form", "track": self.mistakes, "box": box, "conf": None, "detail": text})
            self.bones(out, points, conf, BONES, thick)
            if self.coach.told and self.alert_on_form:
                self.active.add("form")
        good = self.coach.message == "Good form"
        draw.label(out, 10, 10, self.coach.message, PART_COLOURS["torso"] if good else draw.RED, scale * 1.8)
        return out, alerts, self.numbers()

    def numbers(self):
        coach = self.coach
        base = {"up": None, "down": None}
        name = coach.rule["name"]
        if coach.rule["joint"] is None:
            seconds = int(coach.held)
            return [{**base, "label": f"{name} seconds", "now": seconds, "total": seconds, "lines": ["held with good form"]}]
        return [
            {**base, "label": f"{name} reps", "now": coach.reps, "total": coach.reps, "lines": ["full reps"]},
            {**base, "label": "Good reps", "now": coach.good, "total": coach.good, "lines": ["no mistake seen"]},
        ]
