"""A second small server that a phone on the same Wi-Fi can open.

The main app stays on this computer only. Phones reach just one page, and only with the
secret token. It uses https because browsers do not allow the camera on plain http.
"""

import threading
from secrets import compare_digest

import segno
from flask import Flask, abort, jsonify, render_template, request
from werkzeug.serving import make_server, make_ssl_devcert

from . import config
from .sources import local_ip


class PhoneServer:
    def __init__(self, camera, runner, alarms):
        self.camera, self.runner, self.alarms = camera, runner, alarms
        self.lock = threading.Lock()
        self.url = None

    def start(self):
        """Starts on first use, so nothing is open on the network before that."""
        with self.lock:
            if self.url is None:
                ip = local_ip()
                base = config.DATA / f"phone-{ip}"
                cert, key = base.with_suffix(base.suffix + ".crt"), base.with_suffix(base.suffix + ".key")
                if not (cert.exists() and key.exists()):
                    make_ssl_devcert(str(base), host=ip)
                server = make_server("0.0.0.0", config.PHONE_PORT, self.build(), threaded=True,
                                     ssl_context=(str(cert), str(key)))
                threading.Thread(target=server.serve_forever, daemon=True).start()
                self.url = f"https://{ip}:{config.PHONE_PORT}/{self.camera.token}"
        return self.url

    def qr(self):
        return segno.make(self.url, error="m").svg_inline(border=2, omitsize=True)

    def build(self):
        app = Flask("safewatch.phone", root_path=str(config.ROOT))
        app.config["MAX_CONTENT_LENGTH"] = 3 * 1024 * 1024

        @app.before_request
        def token_only():
            if request.endpoint == "static":
                return
            given = (request.view_args or {}).get("token", "")
            if not compare_digest(given.encode(), self.camera.token.encode()):
                abort(404)

        @app.get("/<token>")
        def page(token):
            return render_template("phone.html")

        @app.post("/<token>/frame")
        def frame(token):
            self.camera.touch()
            data = request.get_data()
            if data and not self.camera.push(data):
                abort(400)
            state = self.runner.snapshot()
            wanted = state["running"] and state["live"] == "phone"
            after = request.args.get("after", -1, type=int)
            return jsonify(wanted=wanted, message=state["message"], numbers=state["numbers"],
                           alarms=self.alarms.after(after) if wanted and after >= 0 else [],
                           last=self.alarms.number)

        return app
