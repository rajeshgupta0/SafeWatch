import io

import pytest

import app as web
from safewatch import config, db


@pytest.fixture
def client():
    return web.app.test_client()


@pytest.fixture
def alert_id():
    session = db.start_session("road.mp4", "two_wheeler", ["helmet"])
    (config.EVIDENCE / "test.jpg").write_bytes(b"photo")
    return db.add_alert(session, "no_helmet", 65, 0.8, "test.jpg")


@pytest.mark.parametrize("page", ["/", "/alerts", "/history", "/alarms", "/alerts.csv", "/status"])
def test_pages_open(client, page):
    assert client.get(page).status_code == 200


def test_start_needs_a_file(client):
    answer = client.post("/start", data={"mode": "people", "objects": "person", "source": "file"})
    assert answer.status_code == 400


def test_start_refuses_other_file_types(client):
    data = {"mode": "people", "objects": "person", "source": "file", "file": (io.BytesIO(b"x"), "notes.txt")}
    assert client.post("/start", data=data).status_code == 400


def test_start_needs_something_to_detect(client):
    assert client.post("/start", data={"mode": "people", "source": "camera"}).status_code == 400


def test_other_websites_are_blocked(client):
    assert client.post("/stop", headers={"Origin": "http://evil.example"}).status_code == 403


def test_review_is_saved_and_counted(client, alert_id):
    assert client.post(f"/alerts/{alert_id}", data={"status": "wrong", "note": "cap"}).status_code == 200
    row = db.list_alerts(status="wrong")[0]
    assert (row["id"], row["note"]) == (alert_id, "cap")
    assert client.post(f"/alerts/{alert_id}", data={"status": "maybe"}).status_code == 400


def test_deleting_a_session_removes_alerts_and_photos(client, alert_id):
    session = next(a["session_id"] for a in db.list_alerts() if a["id"] == alert_id)
    client.post(f"/history/{session}/delete")
    assert db.list_alerts(session_id=session) == []
    assert not (config.EVIDENCE / "test.jpg").exists()
