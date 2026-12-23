"""Rep counting and form checks. Works on 17 body points, no model needed here.

Points follow the COCO order used by YOLO pose:
0 nose, 5/6 shoulders, 7/8 elbows, 9/10 wrists, 11/12 hips, 13/14 knees, 15/16 ankles.
Left is odd, right is even.
"""

import math

EXERCISES = {
    # top and bottom are joint angles in degrees. Between them the rep is in progress.
    "squat": {"name": "Squat", "view": "Side or front view", "joint": "knee", "top": 155, "bottom": 105, "shallow": 135},
    "lunge": {"name": "Lunge", "view": "Side view", "joint": "knee", "top": 155, "bottom": 115, "shallow": 135},
    "pushup": {"name": "Push-up", "view": "Side view", "joint": "elbow", "top": 145, "bottom": 100, "shallow": 125},
    "curl": {"name": "Biceps curl", "view": "Side view", "joint": "elbow", "top": 135, "bottom": 85, "shallow": 110},
    "press": {"name": "Shoulder press", "view": "Front or side view", "joint": "elbow", "top": 155, "bottom": 105, "shallow": 130},
    "plank": {"name": "Plank", "view": "Side view", "joint": None},
}

SHALLOW_TEXT = {
    "squat": "Go lower",
    "lunge": "Bend the knee more",
    "pushup": "Lower your chest more",
    "curl": "Curl all the way up",
    "press": "Bring the weight down to your shoulders",
}

MIN_CONF = 0.4
HOLD = 0.5  # a mistake must last this many seconds


def angle(a, b, c):
    """Angle at b, from 0 to 180."""
    one = math.atan2(a[1] - b[1], a[0] - b[0])
    two = math.atan2(c[1] - b[1], c[0] - b[0])
    degrees = abs(math.degrees(one - two)) % 360
    return 360 - degrees if degrees > 180 else degrees


def lean(shoulder, hip):
    """Degrees between the back and a vertical line. 0 is upright, 90 is lying flat."""
    return math.degrees(math.atan2(abs(shoulder[0] - hip[0]), abs(hip[1] - shoulder[1]) + 1e-6))


class Body:
    """The side of the body that the camera sees better, with names instead of numbers."""

    def __init__(self, points, conf):
        left = sum(conf[i] for i in (5, 7, 9, 11, 13, 15))
        right = sum(conf[i] for i in (6, 8, 10, 12, 14, 16))
        side = 0 if left >= right else 1
        self.points, self.conf = points, conf
        self.shoulder, self.elbow, self.wrist = (points[i + side] for i in (5, 7, 9))
        self.hip, self.knee, self.ankle = (points[i + side] for i in (11, 13, 15))
        self.arm_seen = min(conf[i + side] for i in (5, 7, 9, 11)) >= MIN_CONF
        self.leg_seen = min(conf[i + side] for i in (5, 11, 13, 15)) >= MIN_CONF

    def joint(self, name):
        if name == "elbow":
            return angle(self.shoulder, self.elbow, self.wrist)
        return angle(self.hip, self.knee, self.ankle)

    def front_knee(self):
        """In a lunge the more bent knee is the working one."""
        knees = [angle(self.points[h], self.points[h + 2], self.points[h + 4])
                 for h in (11, 12) if min(self.conf[h], self.conf[h + 2], self.conf[h + 4]) >= MIN_CONF]
        return min(knees)

    def faces_camera(self):
        shoulders = abs(self.points[5][0] - self.points[6][0])
        back = math.dist(self.shoulder, self.hip)
        return shoulders > 0.5 * back

    def back_line(self):
        """Shoulder, hip and ankle in one line give 180."""
        return angle(self.shoulder, self.hip, self.ankle)

    def hip_is_high(self):
        """Compare the hip with the straight line from shoulder to ankle. y grows downwards."""
        run = self.ankle[0] - self.shoulder[0]
        part = (self.hip[0] - self.shoulder[0]) / run if abs(run) > 1 else 0.5
        return self.hip[1] < self.shoulder[1] + part * (self.ankle[1] - self.shoulder[1])


def find_mistakes(exercise, body, bend):
    """What is wrong in this one frame."""
    found = []
    back = lean(body.shoulder, body.hip)
    if exercise == "squat":
        if back > 50:
            found.append("Keep your chest up")
        knees, ankles = (abs(body.points[i][0] - body.points[i + 1][0]) for i in (13, 15))
        if body.faces_camera() and bend < 130 and knees < 0.7 * ankles:
            found.append("Push your knees out")
    elif exercise == "lunge":
        if back > 30:
            found.append("Keep your chest up")
    elif exercise in ("pushup", "plank"):
        if body.back_line() < (150 if exercise == "pushup" else 167):
            found.append("Lower your hips" if body.hip_is_high() else "Lift your hips")
    elif exercise == "curl":
        if angle(body.elbow, body.shoulder, body.hip) > 45:
            found.append("Keep your elbow close to your body")
        if back > 18:
            found.append("Do not swing your back")
    elif exercise == "press":
        if back > 20:
            found.append("Do not lean back")
    return found


class Coach:
    def __init__(self, exercise):
        self.exercise = exercise
        self.rule = EXERCISES[exercise]
        self.reps = self.good = 0
        self.held = 0.0
        self.going_down = False
        self.deepest = 180
        self.smooth = None
        self.last_time = None
        self.since = {}      # mistake -> when it started
        self.told = set()    # mistakes already reported while they last
        self.bad_rep = False
        self.message = "Step back until your whole body is in view"

    def visible(self, body):
        return body.arm_seen if self.exercise in ("curl", "press") else body.leg_seen

    def in_position(self, body):
        """Push-ups and planks only count when the body is near flat, not while standing up."""
        if self.exercise in ("pushup", "plank"):
            return lean(body.shoulder, body.hip) > 50
        return True

    def update(self, points, conf, second):
        """Returns the list of mistakes to report now."""
        step = 0 if self.last_time is None else min(0.5, max(0, second - self.last_time))
        self.last_time = second
        body = Body(points, conf)
        if not self.visible(body):
            self.message = "Step back until your whole body is in view"
            return []
        if not self.in_position(body):
            self.message = "Get into position"
            return []

        new = []
        bend = None
        if self.rule["joint"]:
            bend = body.front_knee() if self.exercise == "lunge" else body.joint(self.rule["joint"])
            self.smooth = bend if self.smooth is None else 0.5 * self.smooth + 0.5 * bend
            bend = self.smooth
        new += self.lasting(find_mistakes(self.exercise, body, bend), second)
        if bend is None:
            if not self.since:
                self.held += step
        else:
            new += self.count(bend)
        self.message = next(iter(self.told), None) or (new[-1] if new else "Good form")
        return new

    def lasting(self, found, second):
        """Pass on a mistake once, after it has lasted HOLD seconds."""
        for text in list(self.since):
            if text not in found:
                del self.since[text]
                self.told.discard(text)
        new = []
        for text in found:
            began = self.since.setdefault(text, second)
            if text not in self.told and second - began >= HOLD:
                self.told.add(text)
                self.bad_rep = True
                new.append(text)
        return new

    def count(self, bend):
        """One rep is: straight, bent past `bottom`, straight again."""
        rule = self.rule
        if bend < rule["shallow"]:
            self.going_down = True
        self.deepest = min(self.deepest, bend)
        if not self.going_down or bend < rule["top"]:
            return []
        new = []
        if self.deepest <= rule["bottom"]:
            self.reps += 1
            self.good += not self.bad_rep
        else:
            new.append(SHALLOW_TEXT[self.exercise])
        self.going_down, self.deepest, self.bad_rep = False, 180, bool(self.told)
        return new
