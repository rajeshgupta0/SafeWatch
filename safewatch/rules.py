"""Detection rules. Only boxes and numbers here, so they can be tested without a model.

A box is (x1, y1, x2, y2). Every distance is relative to the size of the bike,
so a rule gives the same answer for a 480p and a 1080p video.
"""

from collections import Counter, defaultdict, deque


def area(box):
    return max(0, box[2] - box[0]) * max(0, box[3] - box[1])


def share_inside(inner, outer):
    """How much of `inner` lies inside `outer`, from 0 to 1."""
    w = min(inner[2], outer[2]) - max(inner[0], outer[0])
    h = min(inner[3], outer[3]) - max(inner[1], outer[1])
    if w <= 0 or h <= 0 or area(inner) == 0:
        return 0.0
    return w * h / area(inner)


def centre(box):
    return (box[0] + box[2]) / 2, (box[1] + box[3]) / 2


def contains(box, point):
    return box[0] <= point[0] <= box[2] and box[1] <= point[1] <= box[3]


def is_riding(person, bike):
    """Is this person sitting on this bike?

    Checked on real road video: from a high camera the person box often ends right
    where the bike box starts, so overlap alone misses many riders.
    """
    px, _ = centre(person)
    bike_w, bike_h = bike[2] - bike[0], bike[3] - bike[1]
    lined_up = bike[0] - 0.1 * bike_w <= px <= bike[2] + 0.1 * bike_w
    head_above_bike = person[1] < bike[1] + 0.2 * bike_h
    seat_touches = person[3] >= bike[1] - 0.1 * bike_h
    feet_on_bike = person[3] <= bike[3] + 0.1 * bike_h
    return lined_up and head_above_bike and seat_touches and feet_on_bike


def match_riders(people, bikes):
    """Give every person to at most one bike: the one closest to the middle of their box.

    people and bikes are {track_id: box}. Returns {bike_id: [person_id, ...]}.
    """
    riders = {bike_id: [] for bike_id in bikes}
    for person_id, person in people.items():
        options = [
            (abs(centre(person)[0] - centre(bike)[0]) / (bike[2] - bike[0]), bike_id)
            for bike_id, bike in bikes.items()
            if is_riding(person, bike)
        ]
        if options:
            riders[min(options)[1]].append(person_id)
    return riders


def riding_zone(bike, rider_boxes, frame_w, frame_h):
    """Area that holds the bike and everyone on it, with room for heads."""
    boxes = [bike] + rider_boxes
    x1, y1 = min(b[0] for b in boxes), min(b[1] for b in boxes)
    x2, y2 = max(b[2] for b in boxes), max(b[3] for b in boxes)
    pad_x, pad_y = 0.08 * (x2 - x1), 0.12 * (y2 - y1)
    return (
        int(max(0, x1 - pad_x)), int(max(0, y1 - pad_y)),
        int(min(frame_w, x2 + pad_x)), int(min(frame_h, y2)),
    )


def heads_of_riders(heads, rider_boxes):
    """Keep heads that are in the upper part of a rider, so a passer-by is left out."""
    kept = []
    for head in heads:
        point = centre(head["box"])
        for box in rider_boxes:
            top = box[1] - 0.15 * (box[3] - box[1])
            upper = (box[0], top, box[2], box[1] + 0.5 * (box[3] - box[1]))
            if contains(upper, point):
                kept.append(head)
                break
    return kept


def in_zone(box, zone):
    """Uses the bottom middle of the box, where feet or wheels touch the ground."""
    return contains(zone, ((box[0] + box[2]) / 2, box[3]))


def phone_holders(people, phones):
    """People whose box has a phone in it. A phone lying on a far desk is ignored."""
    holders = set()
    for phone in phones:
        around = [(area(box), pid) for pid, box in people.items() if contains(box, centre(phone))]
        if around:
            holders.add(min(around)[1])
    return holders


class Confirm:
    """Raise an alert once, after it is seen in `need` of the last `window` frames."""

    def __init__(self, need=8, window=12):
        self.need = need
        self.seen = defaultdict(lambda: deque(maxlen=window))
        self.done = set()

    def update(self, key, hit):
        self.seen[key].append(bool(hit))
        if key in self.done or sum(self.seen[key]) < self.need:
            return False
        self.done.add(key)
        return True

    def active(self, key):
        """Already confirmed and still going on in the newest frame."""
        return key in self.done and self.seen[key][-1]

    def reset(self, key):
        self.done.discard(key)
        self.seen.pop(key, None)


class UniqueCount:
    """Count a track once, after `min_frames` frames, under its most common label."""

    def __init__(self, min_frames=5):
        self.min_frames = min_frames
        self.labels = defaultdict(Counter)

    def update(self, track_id, label):
        self.labels[track_id][label] += 1

    def label(self, track_id):
        return self.labels[track_id].most_common(1)[0][0]

    def totals(self):
        result = Counter()
        for votes in self.labels.values():
            if sum(votes.values()) >= self.min_frames:
                result[votes.most_common(1)[0][0]] += 1
        return dict(result)


class LineCount:
    """Count tracks whose centre goes from one side of a horizontal line to the other."""

    def __init__(self, y, margin):
        self.y = y
        self.margin = margin
        self.side = {}
        self.up = Counter()
        self.down = Counter()

    def update(self, track_id, label, box):
        _, cy = centre(box)
        if abs(cy - self.y) < self.margin:
            return
        side = "below" if cy > self.y else "above"
        before = self.side.get(track_id)
        self.side[track_id] = side
        if before == "above" and side == "below":
            self.down[label] += 1
        elif before == "below" and side == "above":
            self.up[label] += 1
