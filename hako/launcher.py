"""Interactive start-up used by run.bat: ask for router settings, check them,
then start the dashboard. Every problem is printed in plain words and also
written to hako.log so it can be shared.
"""

from __future__ import annotations

import getpass
import os
import platform
import re
import socket
import subprocess
import sys
import traceback
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent
ENV = ROOT / ".env"
LOG = ROOT / "hako.log"
KEYS = ["ROUTER_URL", "ROUTER_USER", "ROUTER_PASS", "HAKO_SSIDS", "HAKO_PORT"]


def say(msg: str = ""):
    print(msg, flush=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(msg + "\n")


def read_env() -> dict:
    cfg = {}
    if ENV.exists():
        for line in ENV.read_text(encoding="utf-8-sig", errors="replace").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                cfg[k.strip()] = v.strip()
    return cfg


def write_env(cfg: dict):
    ENV.write_text("".join(f"{k}={cfg.get(k, '')}\n" for k in KEYS), encoding="utf-8")


def default_gateway() -> str | None:
    try:
        if platform.system() == "Windows":
            out = subprocess.run(["route", "print", "0.0.0.0"], capture_output=True,
                                 text=True, errors="replace", timeout=10).stdout
            m = re.search(r"^\s*0\.0\.0\.0\s+0\.0\.0\.0\s+(\d+\.\d+\.\d+\.\d+)", out, re.M)
        else:
            out = subprocess.run(["ip", "route"], capture_output=True, text=True, timeout=10).stdout
            m = re.search(r"default via (\d+\.\d+\.\d+\.\d+)", out)
        return m.group(1) if m else None
    except Exception:
        return None


def ask_settings(cfg: dict) -> dict:
    gw = cfg.get("ROUTER_URL") or default_gateway() or "192.168.100.1"
    gw = gw.replace("http://", "").replace("https://", "").rstrip("/")
    say("\n--- Router settings (same login as the router's own web page) ---")
    url = input(f"Router address [{gw}]: ").strip() or gw
    user_default = cfg.get("ROUTER_USER") or "root"
    user = input(f"Username [{user_default}]: ").strip() or user_default
    pw = ""
    while not pw:
        pw = getpass.getpass("Password (hidden while you type): ")
        if not pw:
            print("The password can't be empty.")
    if "://" not in url:
        url = "http://" + url
    cfg.update(ROUTER_URL=url, ROUTER_USER=user, ROUTER_PASS=pw)
    cfg.setdefault("HAKO_SSIDS", "1,5")
    cfg.setdefault("HAKO_PORT", "8080")
    write_env(cfg)
    say("Saved.")
    return cfg


def router_reachable(url: str) -> bool:
    u = urlparse(url)
    port = u.port or (443 if u.scheme == "https" else 80)
    try:
        socket.create_connection((u.hostname, port), timeout=4).close()
        return True
    except OSError:
        return False


def free_port(preferred: int) -> int:
    for port in [preferred] + list(range(8081, 8100)):
        with socket.socket() as s:
            try:
                s.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    raise SystemExit("No free port between 8080 and 8099.")


def main():
    LOG.write_text("", encoding="utf-8")
    say(f"hako starting - Python {sys.version.split()[0]} on {platform.platform()}")

    cfg = read_env()
    complete = all(cfg.get(k) for k in ("ROUTER_URL", "ROUTER_USER", "ROUTER_PASS"))
    if complete:
        say(f"\nRouter address : {cfg['ROUTER_URL']}")
        say(f"Username       : {cfg['ROUTER_USER']}")
        if input("\nPress Enter to start, or type C then Enter to change these: ").strip().lower() == "c":
            cfg = ask_settings(cfg)
    else:
        cfg = ask_settings(cfg)

    say(f"\nChecking the router at {cfg['ROUTER_URL']} ...")
    if router_reachable(cfg["ROUTER_URL"]):
        say("  OK, the router answers.")
    else:
        say("  WARNING: no answer from the router at that address.")
        say("  Check that this PC is on the router's Wi-Fi/cable and that the address")
        say("  opens the router's page in your browser. Run again and type C to change it.")

    port = free_port(int(cfg.get("HAKO_PORT") or 8080))
    for k, v in cfg.items():
        os.environ[k] = v
    os.environ["HAKO_PORT"] = str(port)
    os.environ["HAKO_OPEN_BROWSER"] = "1"

    from .app import main as run_app
    say(f"\nStarting the dashboard. Your browser will open http://127.0.0.1:{port}")
    say("(that is hako's own page - it talks to the router for you).")
    say("Keep this window open while you use it.\n")
    run_app()


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        pass
    except SystemExit as e:
        if e.code not in (None, 0):
            say(f"\nERROR: {e.code}")
        raise
    except Exception:
        say("\nERROR - hako crashed:\n" + traceback.format_exc())
        say(f"This was also saved to {LOG}")
        sys.exit(1)
