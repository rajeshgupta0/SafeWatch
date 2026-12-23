"""Reads frames in a background thread so the web page stays free."""

import threading
import time

import cv2

from . import config, db
from .modes import ALERTS


def build_detector(mode, objects, checks, still, settings):
    """Imported here because loading the models is slow."""
    if mode == "gym":
        from .pose import GymCoach
        return GymCoach(settings["exercise"], checks, still)
    if mode == "body":
        from .pose import BodyParts
        return BodyParts(objects, checks, still)
    from .detector import Detector
    return Detector(objects, checks, still=still, line_at=settings["line_at"],
                    people_limit=settings["people_limit"], fast=settings["fast"])


class Runner:
    def __init__(self, alarms):
        self.alarms = alarms
        self.lock = threading.Lock()
        self.new_frame = threading.Condition(self.lock)
        self.stop_asked = threading.Event()
        self.thread = None
        self.picture = None
        self.detector = None
        self.state = self.fresh(running=False, session=None, message="", live="")

    @staticmethod
    def fresh(**values):
        return {"progress": None, "speed": 0, "numbers": [], "alerts": [], "zone": False, **values}

    def snapshot(self):
        with self.lock:
            return {**self.state, "alerts": self.state["alerts"][:8], "has_picture": self.picture is not None}

    def busy(self):
        return self.thread is not None and self.thread.is_alive()

    def start(self, job):
        """job: source, name, mode, objects, checks, kind (photo, video, live), live, delete_after, settings"""
        if self.busy():
            raise RuntimeError("Another session is running. Stop it first.")
        job["session"] = db.start_session(job["name"], job["mode"], job["checks"])
        self.stop_asked.clear()
        self.alarms.begin()
        with self.lock:
            self.picture = None
            self.state = self.fresh(running=True, session=job["session"], message="Loading the models",
                                    live=job.get("live", ""), zone="zone" in job["checks"])
        self.thread = threading.Thread(target=self.work, args=(job,), daemon=True)
        self.thread.start()
        return job["session"]

    def stop(self):
        self.stop_asked.set()

    def set_zone(self, zone):
        if self.detector is not None:
            self.detector.zone = zone

    def work(self, job):
        frames, message = 0, "Finished"
        source = job["source"]
        try:
            self.detector = build_detector(job["mode"], job["objects"], job["checks"], job["kind"] == "photo", job["settings"])
            if job["kind"] == "photo":
                image = cv2.imread(str(source))
                if image is None:
                    raise ValueError("This photo could not be opened.")
                self.handle(job["session"], image, 0)
                frames = 1
            else:
                read = self.read_live if job["kind"] == "live" else self.read_video
                for frame, second in read(source):
                    self.handle(job["session"], frame, second)
                    frames += 1
                if self.stop_asked.is_set():
                    message = "Stopped"
        except ValueError as error:
            message = str(error)
        except Exception as error:  # show it on the page, a thread error is easy to miss
            message = f"Stopped by an error: {error}"
        finally:
            if job["kind"] == "live":
                source.close()
            self.detector = None
            with self.lock:
                numbers = self.state["numbers"]
            db.finish_session(job["session"], frames, numbers)
            if job.get("delete_after"):
                source.unlink(missing_ok=True)
            with self.new_frame:
                self.state.update(running=False, message=message)
                self.new_frame.notify_all()

    def read_live(self, camera):
        began, checked = time.time(), 0
        while not self.stop_asked.is_set():
            frame = camera.read()
            if frame is None:
                with self.lock:
                    self.state["message"] = "Waiting for the camera picture"
                if checked == 0:
                    began = time.time()
                continue
            yield frame, time.time() - began
            checked += 1
            self.progress(checked, began)

    def read_video(self, path):
        video = cv2.VideoCapture(str(path))
        if not video.isOpened():
            raise ValueError("This video could not be opened.")
        fps = video.get(cv2.CAP_PROP_FPS) or 25
        length = video.get(cv2.CAP_PROP_FRAME_COUNT)
        began, index = time.time(), 0
        try:
            while not self.stop_asked.is_set():
                ok, frame = video.read()
                if not ok:
                    if index == 0:
                        raise ValueError("No picture came from this video.")
                    return
                index += 1
                if index % config.FRAME_STEP:
                    continue
                yield frame, index / fps
                self.progress(index // config.FRAME_STEP, began, 100 * index / length if length > 0 else None)
        finally:
            video.release()

    def progress(self, checked, began, percent=None):
        with self.lock:
            self.state["speed"] = round(checked / max(0.001, time.time() - began), 1)
            self.state["progress"] = None if percent is None else min(100, round(percent))

    def handle(self, session_id, frame, second):
        marked, alerts, numbers = self.detector.process(frame, second)
        self.alarms.update(alerts, self.detector.active)
        saved = []
        for alert in alerts:
            photo = f'{session_id}_{alert["kind"]}_{alert["track"]}_{int(second * 1000)}.jpg'
            cv2.imwrite(str(config.EVIDENCE / photo), marked)
            alert_id = db.add_alert(session_id, alert["kind"], round(second, 1), alert["conf"], photo, alert["detail"])
            name = ALERTS[alert["kind"]] + (f': {alert["detail"]}' if alert["detail"] else "")
            saved.append({"id": alert_id, "name": name, "photo": photo, "second": round(second, 1)})

        ok, jpeg = cv2.imencode(".jpg", marked, [cv2.IMWRITE_JPEG_QUALITY, 82])
        with self.new_frame:
            if ok:
                self.picture = jpeg.tobytes()
            self.state.update(message="Checking", numbers=numbers, alerts=(saved[::-1] + self.state["alerts"])[:50])
            self.new_frame.notify_all()

    def stream(self):
        """Motion JPEG: one <img> tag on the page keeps receiving new pictures."""
        def part(jpeg):
            return b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + jpeg + b"\r\n"

        last = None
        while True:
            with self.new_frame:
                self.new_frame.wait_for(lambda: self.picture is not last or not self.state["running"], timeout=10)
                picture, running = self.picture, self.state["running"]
            if picture is not None and picture is not last:
                last = picture
                yield part(picture)
            elif not running:
                if last is not None:
                    yield part(last)  # browsers show a picture only when the next one begins
                return
