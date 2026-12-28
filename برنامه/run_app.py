"""Holoo Live SQL Monitor — desktop entry point.

Used both from source (``python run_app.py``) and from the frozen
PyInstaller build (``HolooLiveSQLMonitor.exe``).

Behaviour:
  * serves the Flask app on 127.0.0.1, first free port 5000-5010
  * opens the default browser at the app URL
  * uses waitress (production WSGI) when installed, Flask dev server otherwise
  * frozen builds bundle templates/ + static/ and resolve them explicitly
  * if the app already listens on 5000, just open the browser (single instance)
"""
from __future__ import annotations

import logging
import os
import socket
import sys
import threading
import time
import webbrowser

APP_NAME = "Holoo Live SQL Monitor"
PORT_RANGE = range(5000, 5011)
LOG_FILE = os.path.join(
    os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"),
    "HolooLiveSQLMonitor",
    "app.log",
)


def resource_dir() -> str:
    """Directory holding bundled templates/static (frozen) or the program folder."""
    if getattr(sys, "frozen", False):  # PyInstaller
        return getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


def setup_logging() -> None:
    try:
        os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)
        logging.basicConfig(
            filename=LOG_FILE,
            level=logging.INFO,
            format="%(asctime)s %(levelname)s %(message)s",
        )
    except OSError:
        logging.basicConfig(level=logging.INFO)


def port_free(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind(("127.0.0.1", port))
            return True
        except OSError:
            return False


def pick_port() -> int | None:
    for port in PORT_RANGE:
        if port_free(port):
            return port
    return None


def make_app():
    # app.py lives next to this file in dev and inside the PYZ when frozen.
    import app as app_module

    flask_app = app_module.app
    base = resource_dir()
    if getattr(sys, "frozen", False):
        flask_app.template_folder = os.path.join(base, "templates")
        flask_app.static_folder = os.path.join(base, "static")
    return flask_app


def serve(flask_app, host: str, port: int) -> None:
    try:
        from waitress import serve as waitress_serve
    except ImportError:
        flask_app.run(host=host, port=port, debug=False, threaded=True)
        return
    waitress_serve(flask_app, host=host, port=port, threads=8,
                   channel_timeout=30, clear_untrusted_proxy_headers=True)


def main() -> int:
    setup_logging()
    logging.info("starting %s (frozen=%s)", APP_NAME, bool(getattr(sys, "frozen", False)))

    port = pick_port()
    if port is None:
        # every port busy — probably an existing instance; open it instead
        logging.info("ports busy, opening existing instance")
        webbrowser.open("http://127.0.0.1:5000")
        return 0

    url = f"http://127.0.0.1:{port}"
    flask_app = make_app()

    # give the server a moment, then open the browser (skip in headless builds)
    if not os.environ.get("NO_BROWSER"):
        threading.Timer(
            1.2, lambda: webbrowser.open(url)
        ).start()

    logging.info("serving at %s", url)
    try:
        serve(flask_app, "127.0.0.1", port)
    except KeyboardInterrupt:
        logging.info("interrupted, bye")
    return 0


if __name__ == "__main__":
    sys.exit(main())
