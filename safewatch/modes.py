"""What each mode can look for. The setup form is built from this file."""

CHECKS = {
    "count": "Count each one once",
    "line": "Count crossings over a line",
    "helmet": "Rider without helmet",
    "triple": "Three or more on one bike",
    "phone": "Phone in use",
    "limit": "Too many people in view",
    "seen": "Alert when any of these appears",
    "zone": "Alert when one enters a marked area",
    "fall": "Person lying down",
    "form": "Alert on wrong form",
}

MODES = {
    "two_wheeler": {
        "name": "Two-wheeler",
        "hint": "Road or gate camera. Helmet checks run only on people who are on a bike.",
        "objects": ["motorcycle", "bicycle", "person"],
        "default_objects": ["motorcycle"],
        "checks": ["count", "line", "helmet", "triple", "zone"],
        "default_checks": ["count", "helmet", "triple"],
    },
    "four_wheeler": {
        "name": "Four-wheeler",
        "hint": "Parking, toll or road camera. Tick only car to ignore buses and trucks.",
        "objects": ["car", "bus", "truck"],
        "default_objects": ["car", "bus", "truck"],
        "checks": ["count", "line", "seen", "zone"],
        "default_checks": ["count"],
    },
    "people": {
        "name": "People",
        "hint": "Entrance, queue, lab or event hall. For a room that should be empty at night, tick the appears alert.",
        "objects": ["person"],
        "default_objects": ["person"],
        "checks": ["count", "line", "limit", "seen", "zone"],
        "default_checks": ["count"],
    },
    "classroom": {
        "name": "Classroom",
        "hint": "For teachers: head count and phones in hand. It does not know who anyone is.",
        "objects": ["person", "cell phone", "laptop", "book"],
        "default_objects": ["person", "cell phone"],
        "checks": ["count", "phone", "limit"],
        "default_checks": ["count", "phone"],
    },
    "driver": {
        "name": "Driver cabin",
        "hint": "Camera must be inside the vehicle. A road camera cannot see a phone well.",
        "objects": ["person", "cell phone"],
        "default_objects": ["person", "cell phone"],
        "checks": ["phone"],
        "default_checks": ["phone"],
    },
    "body": {
        "name": "Body parts",
        "hint": "Marks head, arms, torso and legs. Can also alert when someone stays on the floor.",
        "objects": ["head", "arms", "torso", "legs"],
        "default_objects": ["head", "arms", "torso", "legs"],
        "checks": ["count", "fall"],
        "default_checks": ["count"],
    },
    "gym": {
        "name": "Gym coach",
        "hint": "Counts reps and points out wrong form. One person, whole body in view.",
        "objects": [],
        "default_objects": [],
        "checks": ["form"],
        "default_checks": ["form"],
    },
    "all": {
        "name": "Everything",
        "hint": "All vehicles, people and phones together. Hard to read on a busy road.",
        "objects": ["motorcycle", "bicycle", "car", "bus", "truck", "person", "cell phone"],
        "default_objects": ["motorcycle", "bicycle", "car", "bus", "truck", "person"],
        "checks": ["count", "line", "helmet", "triple", "phone", "limit", "zone"],
        "default_checks": ["count", "helmet", "triple"],
    },
}

ALERTS = {
    "no_helmet": "No helmet",
    "triple": "Triple riding",
    "phone": "Phone in use",
    "limit": "Over limit",
    "seen": "Appeared",
    "zone": "In marked area",
    "fall": "Lying down",
    "form": "Wrong form",
}


def clean_choice(mode, objects, checks):
    """Keep only the options that belong to the chosen mode."""
    if mode not in MODES:
        raise ValueError("Pick a mode first.")
    allowed = MODES[mode]
    objects = [o for o in allowed["objects"] if o in objects]
    checks = [c for c in allowed["checks"] if c in checks]
    if allowed["objects"] and not objects:
        raise ValueError("Tick at least one thing to detect.")
    return objects, checks


def classes_needed(objects, checks):
    """Some checks need extra classes even if the user did not tick them."""
    need = set(objects)
    if "helmet" in checks or "triple" in checks:
        need |= {"motorcycle", "person"}
    if "phone" in checks:
        need |= {"person", "cell phone"}
    if "limit" in checks:
        need.add("person")
    return need
