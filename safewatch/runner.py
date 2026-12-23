"""Reads frames in a background thread so the web page stays free."""

import threading
import time

import cv2

from . import config, db
from .detector import Detector
from .modes import ALERTS


class Runner:
    def __init__(self):
        self.lock = threading.Lock()
        self.new_frame = threading.Condition(self.lock)
        self.stop_asked = threading.Event()
        self.thread = None
        self.picture = None
        self.state = {"running": False, "session": None, "message": "", "progress": None,
                      "speed": 0, "numbers": [], "alerts": []}

    def snapshot(self):
        with self.lock:
            return {**self.state, "alerts": self.state["alerts"][:8], "has_picture": self.picture is not None}

    def busy(self):
        return self.thread is not None and self.thread.is_alive()

    def start(self, source, name, mode, objects, checks, kind, delete_after=False, **settings):
        """kind is "photo", "video" or "camera"."""
        if self.busy():
            raise RuntimeError("Another session is running. Stop it first.")
        session_id = db.start_session(name, mode, checks)
        self.stop_asked.clear()
        with self.lock:
            self.picture = None
            self.state = {"running": True, "session": session_id, "message": "Loading the models",
                          "progress": None, "speed": 0, "numbers": [], "alerts": []}
        self.thread = threading.Thread(
            target=self.work, args=(session_id, source, objects, checks, kind, delete_after, settings), daemon=True
        )
        self.thread.start()
        return session_id

    def stop(self):
        self.stop_asked.set()

    def work(self, session_id, source, objects, checks, kind, delete_after, settings):
        frames, message = 0, "Finished"
        try:
            detector = Detector(objects, checks, still=kind == "photo", **settings)
            if kind == "photo":
                image = cv2.imread(str(source))
                if image is None:
                    raise ValueError("This photo could not be opened.")
                self.handle(session_id, detector, image, 0)
                frames = 1
            else:
                frames = self.read_video(session_id, detector, source, live=kind == "camera")
                if self.stop_asked.is_set():
                    message = "Stopped"
        except ValueError as error:
            message = str(error)
        except Exception as error:  # show it on the page, a thread error is easy to miss
            message = f"Stopped by an error: {error}"
        finally:
            with self.lock:
                numbers = self.state["numbers"]
            db.finish_session(session_id, frames, numbers)
            if delete_after:
                source.unlink(missing_ok=True)
            with self.new_frame:
                self.state.update(running=False, message=message)
                self.new_frame.notify_all()

    def read_video(self, session_id, detector, source, live):
        video = cv2.VideoCapture(source if live else str(source))
        if not video.isOpened():
            raise ValueError("The camera could not be opened." if live else "This video could not be opened.")
        fps = video.get(cv2.CAP_PROP_FPS) or 25
        length = 0 if live else video.get(cv2.CAP_PROP_FRAME_COUNT)
        index = checked = 0
        began = time.time()
        try:
            while not self.stop_asked.is_set():
                ok, frame = video.read()
                if not ok:
                    if index == 0:
                        raise ValueError("No picture came from this source.")
                    break
                index += 1
                if not live and index % config.FRAME_STEP:
                    continue
                checked += 1
                second = time.time() - began if live else index / fps
                self.handle(session_id, detector, frame, second)
                with self.lock:
                    self.state["speed"] = round(checked / (time.time() - began), 1)
                    if length > 0:
                        self.state["progress"] = min(100, round(100 * index / length))
        finally:
            video.release()
        return checked

    def handle(self, session_id, detector, frame, second):
        marked, alerts, numbers = detector.process(frame)
        saved = []
        for alert in alerts:
            photo = f'{session_id}_{alert["kind"]}_{alert["track"]}_{int(second * 1000)}.jpg'
            cv2.imwrite(str(config.EVIDENCE / photo), marked)
            alert_id = db.add_alert(session_id, alert["kind"], round(second, 1), alert["conf"], photo)
            saved.append({"id": alert_id, "name": ALERTS[alert["kind"]], "photo": photo, "second": round(second, 1)})

        ok, jpeg = cv2.imencode(".jpg", marked, [cv2.IMWRITE_JPEG_QUALITY, 82])
        with self.new_frame:
            if ok:
                self.picture = jpeg.tobytes()
            self.state.update(message="Checking", numbers=numbers, alerts=saved[::-1] + self.state["alerts"])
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
