import cv2
import numpy as np
import pytest

import app as web
from safewatch import alarms, sources
from safewatch.modes import ALERTS


def alert(kind="fall", detail=""):
    return {"kind": kind, "detail": detail}


@pytest.fixture
def alarm():
    a = alarms.Alarms()
    a.rules = {kind: dict(rule) for kind, rule in alarms.DEFAULTS.items()}
    return a


def test_hours_can_pass_midnight():
    assert alarms.in_hours("22:00", "06:00", "23:30")
    assert alarms.in_hours("22:00", "06:00", "05:59")
    assert not alarms.in_hours("22:00", "06:00", "12:00")
    assert alarms.in_hours("", "", "12:00")


def test_alarm_repeats_only_while_it_goes_on(alarm):
    alarm.rules["fall"]["repeat"] = 10
    alarm.update([alert()], {"fall"}, "12:00", 0)
    alarm.update([], {"fall"}, "12:00", 5)
    assert len(alarm.after(0)) == 1
    alarm.update([], {"fall"}, "12:00", 10)
    alarm.update([], set(), "12:00", 30)
    assert len(alarm.after(0)) == 2


def test_alarm_that_is_off_stays_silent(alarm):
    alarm.rules["fall"]["enabled"] = 0
    alarm.update([alert()], {"fall"}, "12:00", 0)
    assert alarm.after(0) == []


def test_form_alarm_speaks_the_mistake(alarm):
    alarm.update([alert("form", "Go lower")], set(), "12:00", 0)
    assert alarm.after(0)[0]["say"] == "Go lower"


def test_alarm_settings_are_checked_and_kept():
    client = web.app.test_client()
    rule = {"enabled": True, "sound": "trumpet", "volume": "900", "repeat": 10, "say": "Hi", "from": "22:00", "to": "x"}
    assert client.post("/alarms", json={"fall": rule, "unknown": {}}).status_code == 200
    saved = alarms.Alarms().rules
    assert set(saved) == set(ALERTS)
    assert (saved["fall"]["sound"], saved["fall"]["volume"], saved["fall"]["repeat"]) == ("siren", 70, 10)
    assert (saved["fall"]["say"], saved["fall"]["from"], saved["fall"]["to"]) == ("Hi", "22:00", "")


def test_password_is_not_shown_in_the_camera_name():
    address, name = sources.check_address("rtsp://admin:secret@192.168.1.20:554/live")
    assert "secret" in address and "secret" not in name
    for bad in ("file:///etc/passwd", "192.168.1.20", ""):
        with pytest.raises(ValueError):
            sources.check_address(bad)


def test_phone_page_needs_the_token():
    phone = web.phone_server.build().test_client()
    token = web.phone.token
    assert phone.get("/wrong").status_code == 404
    assert phone.post("/wrong/frame", data=b"x").status_code == 404
    assert phone.get(f"/{token}").status_code == 200


def test_phone_picture_arrives():
    phone = web.phone_server.build().test_client()
    jpeg = cv2.imencode(".jpg", np.zeros((40, 60, 3), np.uint8))[1].tobytes()
    assert phone.post(f"/{web.phone.token}/frame", data=jpeg).status_code == 200
    assert web.phone.connected()
    assert web.phone.read(0).shape == (40, 60, 3)
    assert web.phone.read(0) is None
    assert phone.post(f"/{web.phone.token}/frame", data=b"not a photo").status_code == 400


def test_start_with_phone_needs_a_connected_phone():
    web.phone.last_seen = 0
    data = {"mode": "people", "objects": "person", "source": "phone"}
    assert web.app.test_client().post("/start", data=data).status_code == 400
