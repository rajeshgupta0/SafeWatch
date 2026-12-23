"""Decides when an alarm sounds. The browser and the phone play it."""

import threading
import time
from collections import deque
from datetime import datetime

from . import db
from .modes import ALERTS

SOUNDS = {"beep": "Beep", "bell": "Bell", "siren": "Siren", "buzzer": "Buzzer", "none": "No sound"}
REPEATS = {0: "Once", 3: "Every 3 seconds", 10: "Every 10 seconds", 30: "Every 30 seconds"}

DEFAULTS = {kind: {"enabled": 1, "sound": "beep", "volume": 70, "repeat": 0, "say": "", "from": "", "to": ""}
            for kind in ALERTS}
DEFAULTS["fall"].update(sound="siren", repeat=10, say="Someone is lying down")
DEFAULTS["zone"].update(sound="siren", repeat=10)
DEFAULTS["seen"].update(sound="bell")
DEFAULTS["form"].update(sound="buzzer", volume=50, repeat=10, say="{detail}")
DEFAULTS["no_helmet"].update(say="No helmet")


def in_hours(start, end, now):
    """All are "HH:MM". Empty means always. 22:00 to 06:00 goes past midnight."""
    if not start or not end or start == end:
        return True
    return start <= now < end if start < end else now >= start or now < end


def clean_rule(kind, given):
    """Take only known values from the form."""
    rule = dict(DEFAULTS[kind])
    rule["enabled"] = 1 if given.get("enabled") else 0
    if given.get("sound") in SOUNDS:
        rule["sound"] = given["sound"]
    for name, allowed in (("volume", range(0, 101)), ("repeat", REPEATS)):
        try:
            if int(given.get(name)) in allowed:
                rule[name] = int(given[name])
        except (TypeError, ValueError):
            pass
    rule["say"] = str(given.get("say", "")).strip()[:80]
    for name in ("from", "to"):
        try:
            rule[name] = datetime.strptime(str(given.get(name, "")), "%H:%M").strftime("%H:%M")
        except ValueError:
            rule[name] = ""
    return rule


class Alarms:
    def __init__(self):
        self.lock = threading.Lock()
        self.events = deque(maxlen=50)
        self.number = 0
        self.last = {}
        self.rules = {**DEFAULTS, **{k: r for k, r in db.load_alarms().items() if k in ALERTS}}

    def save(self, rules):
        db.save_alarms(rules)
        self.rules = {**self.rules, **rules}

    def begin(self):
        """A new session starts fresh."""
        with self.lock:
            self.last.clear()
            self.events.clear()

    def update(self, alerts, active, clock=None, seconds=None):
        """alerts: new ones in this frame. active: kinds that are still going on."""
        clock = clock or datetime.now().strftime("%H:%M")
        seconds = time.monotonic() if seconds is None else seconds
        with self.lock:
            for alert in alerts:
                self.fire(alert["kind"], alert["detail"], clock, seconds)
            for kind in active:
                gap = self.rules[kind]["repeat"]
                if gap and kind in self.last and seconds - self.last[kind][0] >= gap:
                    self.fire(kind, self.last[kind][1], clock, seconds)

    def fire(self, kind, detail, clock, seconds):
        rule = self.rules[kind]
        if not rule["enabled"] or not in_hours(rule["from"], rule["to"], clock):
            return
        self.last[kind] = (seconds, detail)
        self.number += 1
        self.events.append({"id": self.number, "name": ALERTS[kind], "detail": detail, "sound": rule["sound"],
                            "volume": rule["volume"], "say": rule["say"].replace("{detail}", detail)})

    def after(self, number):
        with self.lock:
            return [e for e in self.events if e["id"] > number]
