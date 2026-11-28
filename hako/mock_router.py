"""A fake HG8145X6 for development and tests.

Run:  python -m hako.mock_router   (listens on 127.0.0.1:8081, login root / admin)
Then: ROUTER_URL=http://127.0.0.1:8081 ROUTER_PASS=admin python -m hako.app
"""

from __future__ import annotations

import base64
import secrets

from flask import Flask, make_response, request

WLAN = "InternetGatewayDevice.LANDevice.1.WLANConfiguration.{}"


def create_mock(username="root", password="admin") -> Flask:
    app = Flask(__name__)
    st = {
        "sessions": set(), "rand": None, "csrf": secrets.token_hex(8), "next": 1,
        "macs": {},  # entry path -> mac
        "wlan": {1: {"en": 0, "pol": 0}, 5: {"en": 0, "pol": 0}},
    }

    def authed():
        c = request.cookies.get("Cookie", "")
        return any(f"id={s}" in c for s in st["sessions"])

    def csrf_ok():
        return request.form.get("x.X_HW_Token") == st["csrf"]

    @app.post("/asp/GetRandCount.asp")
    def rand():
        st["rand"] = secrets.token_hex(8)
        return "﻿" + st["rand"]

    @app.post("/login.cgi")
    def login():
        f = request.form
        ok = (f.get("UserName") == username
              and f.get("PassWord") == base64.b64encode(password.encode()).decode()
              and f.get("x.X_HW_Token") == st["rand"])
        st["rand"] = None
        if not ok:
            return "<script>var loginerror = 1;</script>"
        sid = secrets.token_hex(16)
        st["sessions"].add(sid)
        r = make_response("<script>window.location='/index.asp';</script>")
        r.set_cookie("Cookie", f"sid={sid}:Language:english:id={sid}")
        return r

    @app.post("/logout.cgi")
    def logout():
        st["sessions"].clear()
        return "bye"

    @app.get("/html/amp/wlanadv/WlanMacFilter.asp")
    def page():
        if not authed():
            return "<script>location='/'; /* login.cgi */</script>"
        rows = ",".join(
            # Real firmware hex-escapes ':' as \x3a
            f'new stMacFilter("{k}","{v.replace(":", chr(92) + "x3a")}")'
            for k, v in st["macs"].items())
        cfg = "".join(
            f'var wlan{i} = {{path:"{WLAN.format(i)}",X_HW_WlanMacFilterEnable:"{w["en"]}",'
            f'X_HW_WlanMacFilterPolicy:"{w["pol"]}"}};'
            for i, w in st["wlan"].items())
        return (f'<input type="hidden" name="onttoken" id="hwonttoken" value="{st["csrf"]}">'
                f"<script>var list = [{rows}]; {cfg}</script>")

    @app.post("/addcfg.cgi")
    def add():
        if not (authed() and csrf_ok()):
            return "denied", 403
        parent = request.args["x"]
        key = f"{parent}.{st['next']}"
        st["next"] += 1
        st["macs"][key] = request.form["x.SourceMACAddress"]
        return "ok"

    @app.post("/del.cgi")
    def delete():
        if not (authed() and csrf_ok()):
            return "denied", 403
        for k in list(request.form):
            st["macs"].pop(k, None)
        return "ok"

    @app.post("/set.cgi")
    def set_():
        if not (authed() and csrf_ok()):
            return "denied", 403
        idx = int(request.args["x"].rsplit(".", 1)[1])
        st["wlan"][idx] = {"en": int(request.form["x.X_HW_WlanMacFilterEnable"]),
                           "pol": int(request.form["x.X_HW_WlanMacFilterPolicy"])}
        return "ok"

    app.state = st
    return app


if __name__ == "__main__":
    create_mock().run(host="127.0.0.1", port=8081)
