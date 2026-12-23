"""Live cameras. Each one keeps only its newest frame, so the picture never falls behind."""

import os
import secrets
import socket
import threading
import time
from urllib.parse import urlsplit

import cv2
import numpy as np


class LiveCamera:
    """Laptop or USB camera (a number) or a network camera (an address)."""

    def __init__(self, address):
        self.address = address
        self.frame = None
        self.error = ""
        self.ready = threading.Condition()
        self.closed = threading.Event()
        threading.Thread(target=self.work, daemon=True).start()

    def open(self):
        if isinstance(self.address, int):
            # the default Windows driver can take 20 seconds to open, DirectShow does not
            return cv2.VideoCapture(self.address, cv2.CAP_DSHOW if os.name == "nt" else cv2.CAP_ANY)
        return cv2.VideoCapture(self.address)

    def work(self):
        failures = 0
        while not self.closed.is_set():
            video = self.open()
            while not self.closed.is_set():
                ok, frame = video.read()
                if not ok:
                    break
                failures = 0
                with self.ready:
                    self.frame = frame
                    self.ready.notify_all()
            video.release()
            failures += 1
            if failures > 3:
                with self.ready:
                    self.error = "No picture from this camera. Check that it is on and not used by another app."
                    self.ready.notify_all()
                return
            self.closed.wait(1.5)  # a Wi-Fi camera often comes back

    def read(self, wait=1.0):
        """The newest frame that was not given out yet, or None."""
        with self.ready:
            self.ready.wait_for(lambda: self.frame is not None or self.error, timeout=wait)
            if self.error:
                raise ValueError(self.error)
            frame, self.frame = self.frame, None
            return frame

    def close(self):
        self.closed.set()


class PhoneCamera:
    """Frames sent by the phone page. The token in the link keeps others on the Wi-Fi out."""

    def __init__(self):
        self.token = secrets.token_urlsafe(12)
        self.frame = None
        self.last_seen = 0
        self.ready = threading.Condition()

    def connected(self):
        return time.time() - self.last_seen < 5

    def touch(self):
        self.last_seen = time.time()

    def push(self, jpeg):
        frame = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR)
        if frame is None:
            return False
        with self.ready:
            self.frame = frame
            self.ready.notify_all()
        return True

    def read(self, wait=1.0):
        with self.ready:
            self.ready.wait_for(lambda: self.frame is not None, timeout=wait)
            frame, self.frame = self.frame, None
            return frame

    def close(self):
        self.frame = None


def check_address(text):
    """Returns (address, name to show). The name leaves out any user name and password."""
    text = text.strip()
    parts = urlsplit(text)
    if parts.scheme not in ("rtsp", "rtsps", "http", "https") or not parts.hostname:
        raise ValueError("The camera address must start with rtsp:// or http://")
    return text, f"{parts.scheme}://{parts.hostname}{parts.path}"[:120]


def local_ip():
    """Address of this computer on the Wi-Fi. Nothing is sent, the system only picks a route."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("192.168.255.255", 1))
            return s.getsockname()[0]
        except OSError:
            return "127.0.0.1"
