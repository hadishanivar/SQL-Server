"""Holoo Assistant — desktop entry point (like the main program's run_app.py).

Serves the Flask app on 127.0.0.1 (first free port 5005-5014, so it can run
next to the main program on 5000), opens the browser, uses waitress when
installed.  Usage from source: ``python run_app.py``.
"""
from __future__ import annotations

import logging
import os
import socket
import sys
import threading
import webbrowser

APP_NAME = "Holoo Assistant"
PORT_RANGE = range(5005, 5015)
LOG_FILE = os.path.join(
    os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"),
    "HolooAssistant",
    "app.log",
)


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


def candidate_ports() -> list[int]:
    """APP_PORT (server deployments) wins; otherwise scan the 5005-5014 range."""
    env_port = os.environ.get("APP_PORT", "").strip()
    if env_port:
        try:
            return [int(env_port)]
        except ValueError:
            pass
    return list(PORT_RANGE)


def pick_port() -> int | None:
    for port in candidate_ports():
        if port_free(port):
            return port
    return None


def bind_host() -> str:
    """Loopback by default (desktop); APP_HOST=0.0.0.0 for server deployments."""
    return os.environ.get("APP_HOST", "").strip() or "127.0.0.1"


def make_app():
    import app as app_module

    flask_app = app_module.app
    if getattr(sys, "frozen", False):
        # Bundled templates/static live in the PyInstaller resource dir.
        base = getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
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
    logging.info("starting %s", APP_NAME)
    port = pick_port()
    host = bind_host()
    if port is None:
        logging.info("ports busy, opening existing instance")
        webbrowser.open(f"http://127.0.0.1:{candidate_ports()[0]}")
        return 0
    url = f"http://127.0.0.1:{port}"
    flask_app = make_app()
    if not os.environ.get("NO_BROWSER"):
        threading.Timer(1.2, lambda: webbrowser.open(url)).start()
    logging.info("serving at %s (bind %s)", url, host)
    try:
        serve(flask_app, host, port)
    except KeyboardInterrupt:
        logging.info("interrupted, bye")
    return 0


if __name__ == "__main__":
    sys.exit(main())
