import csv
import io
import os
import uuid
from pathlib import Path

from flask import Flask, Response, abort, jsonify, redirect, render_template, request, send_from_directory, url_for

from safewatch import config, db
from safewatch.modes import ALERTS, CHECKS, MODES, clean_choice
from safewatch.runner import Runner

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = config.MAX_UPLOAD_MB * 1024 * 1024
app.jinja_env.globals.update(ALERTS=ALERTS, CHECKS=CHECKS, MODES=MODES)

db.setup()
runner = Runner()


@app.template_filter("clock")
def clock(seconds):
    return f"{int(seconds) // 60}:{int(seconds) % 60:02d}"


@app.before_request
def same_site_only():
    """Another website open in the browser must not be able to start or delete things here."""
    origin = request.headers.get("Origin")
    if request.method == "POST" and origin and origin != request.host_url.rstrip("/"):
        abort(403)


def failed(message, code=400):
    return jsonify(error=message), code


@app.errorhandler(413)
def too_big(_):
    return failed(f"The file is larger than {config.MAX_UPLOAD_MB} MB.", 413)


def number(name, low, high, default):
    try:
        return min(high, max(low, int(request.form.get(name, default))))
    except ValueError:
        return default


@app.get("/")
def monitor():
    samples = sorted(p.name for p in (config.ROOT / "samples").glob("*.jpg"))
    return render_template("monitor.html", page="monitor", samples=samples)


@app.post("/start")
def start():
    if runner.busy():
        return failed("Another session is running. Stop it first.", 409)
    mode = request.form.get("mode", "")
    try:
        objects, checks = clean_choice(mode, request.form.getlist("objects"), request.form.getlist("checks"))
    except ValueError as error:
        return failed(str(error))

    settings = {
        "line_at": number("line_at", 10, 90, 50) / 100,
        "people_limit": number("people_limit", 1, 1000, 30),
        "fast": request.form.get("quality") == "fast",
    }
    source = request.form.get("source")
    delete_after = False
    if source == "camera":
        path, kind = number("camera", 0, 10, 0), "camera"
        name = f"Camera {path}"
    elif source == "sample":
        name = Path(request.form.get("sample", "")).name
        path, kind = config.ROOT / "samples" / name, "photo"
        if path.suffix != ".jpg" or not path.is_file():
            return failed("Pick a sample photo.")
    else:
        upload = request.files.get("file")
        if not upload or not upload.filename:
            return failed("Choose a video or photo.")
        name = Path(upload.filename).name[:120]
        ending = Path(name).suffix.lower()
        if ending not in config.VIDEO_TYPES | config.PHOTO_TYPES:
            return failed("Use an mp4, avi, mov, mkv or webm video, or a jpg, png or webp photo.")
        kind = "photo" if ending in config.PHOTO_TYPES else "video"
        path = config.UPLOADS / f"{uuid.uuid4().hex}{ending}"
        upload.save(path)
        delete_after = True

    session_id = runner.start(path, name, mode, objects, checks, kind, delete_after, **settings)
    return jsonify(session=session_id)


@app.post("/stop")
def stop():
    runner.stop()
    return jsonify(ok=True)


@app.get("/status")
def status():
    return jsonify(runner.snapshot())


@app.get("/feed")
def feed():
    return Response(runner.stream(), mimetype="multipart/x-mixed-replace; boundary=frame",
                    headers={"Cache-Control": "no-store"})


@app.get("/evidence/<name>")
def evidence(name):
    return send_from_directory(config.EVIDENCE, name)


def alert_filters():
    kind, state = request.args.get("kind", ""), request.args.get("status", "")
    session_id = request.args.get("session", type=int)
    return kind if kind in ALERTS else "", state if state in ("new", "correct", "wrong") else "", session_id


@app.get("/alerts")
def alerts():
    kind, state, session_id = alert_filters()
    return render_template("alerts.html", page="alerts", alerts=db.list_alerts(kind, state, session_id),
                           summary=db.review_summary(), kind=kind, status=state, session=session_id)


@app.post("/alerts/<int:alert_id>")
def review(alert_id):
    state = request.form.get("status", "")
    if state not in ("new", "correct", "wrong"):
        return failed("Unknown status.")
    if not db.review_alert(alert_id, state, request.form.get("note", "").strip()[:200]):
        return failed("Alert not found.", 404)
    return jsonify(ok=True)


@app.get("/alerts.csv")
def alerts_csv():
    kind, state, session_id = alert_filters()
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["id", "alert", "source", "video time", "confidence", "saved at", "review", "note"])
    for a in db.list_alerts(kind, state, session_id, limit=100000):
        row = [a["id"], ALERTS[a["kind"]], a["source"], clock(a["at_second"]), a["confidence"] or "",
               a["created_at"], a["status"], a["note"]]
        # a cell that starts with = or + would run as a formula in Excel
        writer.writerow(["'" + c if isinstance(c, str) and c[:1] in "=+-@" and c else c for c in row])
    return Response(out.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": "attachment; filename=safewatch-alerts.csv"})


@app.get("/history")
def history():
    return render_template("history.html", page="history", sessions=db.list_sessions())


@app.post("/history/<int:session_id>/delete")
def delete(session_id):
    if runner.busy() and runner.snapshot()["session"] == session_id:
        return failed("Stop this session first.", 409)
    for photo in db.delete_session(session_id):
        (config.EVIDENCE / photo).unlink(missing_ok=True)
    return redirect(url_for("history"))


if __name__ == "__main__":
    # No login yet, so it only listens on this computer.
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", 5000)), threaded=True)
