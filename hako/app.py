"""Local web dashboard for the router's Wi-Fi MAC filter.

Configure via environment variables (or a .env file next to the repo):
  ROUTER_URL   default http://192.168.100.1
  ROUTER_USER  default root
  ROUTER_PASS  (required)
  HAKO_SSIDS   comma-separated WLAN indexes to manage, default "1,5"
  HAKO_PORT    default 8080
"""

from __future__ import annotations

import os
import threading
from dataclasses import asdict
from pathlib import Path

from flask import Flask, jsonify, request, send_from_directory

from .router import HuaweiONT, RouterError, normalize_mac


def _load_dotenv():
    env = Path(__file__).resolve().parent.parent / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8-sig").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def create_app(router: HuaweiONT | None = None, ssids: list[int] | None = None) -> Flask:
    _load_dotenv()
    if router is None:
        password = os.environ.get("ROUTER_PASS")
        if not password:
            raise SystemExit("Set ROUTER_PASS (in the environment or .env)")
        router = HuaweiONT(
            os.environ.get("ROUTER_URL", "http://192.168.100.1"),
            os.environ.get("ROUTER_USER", "root"),
            password,
        )
    if ssids is None:
        ssids = [int(x) for x in os.environ.get("HAKO_SSIDS", "1,5").split(",") if x.strip()]

    app = Flask(__name__, static_folder=None)
    lock = threading.Lock()  # the router handles one session at a time
    static = Path(__file__).parent / "static"

    def guarded(fn):
        try:
            with lock:
                return fn()
        except (RouterError, ValueError) as e:
            return jsonify(error=str(e)), 400
        except Exception as e:  # network errors, timeouts
            router.logged_in = False
            return jsonify(error=f"Router unreachable: {e}"), 502

    def body():
        # JSON only: a plain HTML form on another site cannot send this,
        # which blocks cross-site requests against the dashboard.
        if not request.is_json:
            raise ValueError("Expected JSON body")
        return request.get_json()

    @app.get("/")
    def index():
        return send_from_directory(static, "index.html")

    @app.get("/api/filters")
    def filters():
        return guarded(lambda: jsonify([asdict(router.get_filter(s)) for s in ssids]))

    @app.post("/api/macs")
    def add():
        def run():
            data = body()
            mac = normalize_mac(data.get("mac", ""))
            targets = [int(data["ssid"])] if data.get("ssid") else ssids
            for s in targets:
                router.add_mac(mac, s)
            return jsonify(ok=True)
        return guarded(run)

    @app.delete("/api/macs")
    def delete():
        def run():
            entry_id = body().get("id", "")
            if ".X_HW_WlanMacFilter." not in entry_id:
                raise ValueError("Invalid entry id")
            router.delete_mac(entry_id)
            return jsonify(ok=True)
        return guarded(run)

    @app.put("/api/filters/<int:ssid>")
    def set_mode(ssid):
        def run():
            data = body()
            router.set_filter(ssid, bool(data.get("enabled")), data.get("mode", "block"))
            return jsonify(ok=True)
        return guarded(run)

    return app


def _open_browser_when_ready(url: str, port: int):
    """Open the dashboard only once the server accepts connections."""
    import socket
    import time
    import webbrowser

    def wait():
        for _ in range(100):
            try:
                socket.create_connection(("127.0.0.1", port), timeout=0.5).close()
                webbrowser.open(url)
                return
            except OSError:
                time.sleep(0.2)
    threading.Thread(target=wait, daemon=True).start()


def main():
    app = create_app()
    port = int(os.environ.get("HAKO_PORT", "8080"))
    url = f"http://127.0.0.1:{port}"
    print(f"hako dashboard: {url}  (keep this window open)")
    if os.environ.get("HAKO_OPEN_BROWSER") == "1":
        _open_browser_when_ready(url, port)
    # Bound to localhost only: anyone who can reach this can change your Wi-Fi access.
    from werkzeug.serving import make_server
    make_server("127.0.0.1", port, app, threaded=True).serve_forever()


if __name__ == "__main__":
    main()
