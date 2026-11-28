"""Client for the Huawei HG8145X6 (and similar EchoLife ONTs) web admin.

The router has no public API, so this module reproduces what the browser
does on the admin pages:

1. ``POST /asp/GetRandCount.asp``  -> one-time login token
2. ``POST /login.cgi``             -> session cookie (password is base64)
3. Load the MAC filter page        -> list of entries + CSRF token (hwonttoken)
4. ``addcfg.cgi`` / ``del.cgi`` / ``set.cgi`` to change the list

Firmware versions differ. Every path and field name lives in ``Endpoints``,
so you can change them without touching the logic. To check them, open the
router UI in your browser, press F12 > Network, make a change by hand, and
compare the requests with the values below.
"""

from __future__ import annotations

import base64
import re
from urllib.parse import urlparse
from dataclasses import dataclass, field

import requests

MAC_RE = re.compile(r"^([0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}$")


def normalize_mac(mac: str) -> str:
    mac = mac.strip()
    if not MAC_RE.match(mac):
        raise ValueError(f"Invalid MAC address: {mac!r}")
    return mac.replace("-", ":").upper()


def _unescape_js(s: str) -> str:
    """Huawei pages hex-escape strings, e.g. 'AA\\x3aBB' -> 'AA:BB'."""
    return re.sub(r"\\x([0-9A-Fa-f]{2})", lambda m: chr(int(m.group(1), 16)), s)


class RouterError(Exception):
    pass


@dataclass
class Endpoints:
    rand_count: str = "/asp/GetRandCount.asp"
    login: str = "/login.cgi"
    logout: str = "/logout.cgi?RequestFile=html/logout.html"
    filter_page: str = "/html/amp/wlanadv/WlanMacFilter.asp"
    request_file: str = "html/amp/wlanadv/WlanMacFilter.asp"
    # TR-069 path of one Wi-Fi radio/SSID. {ssid} is 1 for 2.4 GHz and
    # usually 5 for 5 GHz on dual-band Huawei ONTs.
    wlan_path: str = "InternetGatewayDevice.LANDevice.1.WLANConfiguration.{ssid}"
    filter_obj: str = "X_HW_WlanMacFilter"
    mac_field: str = "SourceMACAddress"
    # Fields on the WLAN object that turn filtering on and pick the mode.
    enable_field: str = "X_HW_WlanMacFilterEnable"
    policy_field: str = "X_HW_WlanMacFilterPolicy"  # 0 = blacklist, 1 = whitelist


@dataclass
class MacEntry:
    id: str          # full TR-069 instance path, needed to delete it
    mac: str
    ssid: int


@dataclass
class FilterState:
    ssid: int
    enabled: bool | None
    mode: str | None          # "block" | "allow" | None (unknown)
    entries: list[MacEntry] = field(default_factory=list)


class HuaweiONT:
    def __init__(self, base_url: str, username: str, password: str,
                 endpoints: Endpoints | None = None, timeout: float = 10.0):
        base_url = base_url.strip()
        if "://" not in base_url:  # "192.168.1.1" -> "http://192.168.1.1"
            base_url = "http://" + base_url
        self.base_url = base_url.rstrip("/")
        self.username = username
        self.password = password
        self.ep = endpoints or Endpoints()
        self.timeout = timeout
        self.s = requests.Session()
        self.logged_in = False

    # ---------- low level ----------
    def _url(self, path: str) -> str:
        return self.base_url + path

    def _post(self, path: str, data=None):
        r = self.s.post(self._url(path), data=data, timeout=self.timeout)
        r.raise_for_status()
        return r

    def _get(self, path: str):
        r = self.s.get(self._url(path), timeout=self.timeout)
        r.raise_for_status()
        return r

    # ---------- session ----------
    def login(self) -> None:
        # The router expects this cookie before login.
        # Same host/path as the router's own cookie, so its reply replaces it.
        self.s.cookies.clear()
        self.s.cookies.set("Cookie", "body:Language:english:id=-1",
                           domain=urlparse(self.base_url).hostname, path="/")
        token = self._post(self.ep.rand_count).text.lstrip("\ufeff").strip()
        r = self._post(self.ep.login, data={
            "UserName": self.username,
            "PassWord": base64.b64encode(self.password.encode()).decode(),
            "Language": "english",
            "x.X_HW_Token": token,
        })
        # On success the cookie gets a real session id (not id=-1).
        cookie = next((c.value for c in self.s.cookies if c.name == "Cookie"), "")
        if "id=-1" in cookie or "loginerror" in r.text.lower():
            raise RouterError("Login failed: check username/password "
                              "(or the router locked you out after too many tries)")
        self.logged_in = True

    def logout(self) -> None:
        if not self.logged_in:
            return
        try:
            self._post(self.ep.logout, data={"x.X_HW_Token": self._csrf_token()})
        finally:
            self.logged_in = False

    def _ensure_login(self):
        if not self.logged_in:
            self.login()

    def _filter_page(self) -> str:
        self._ensure_login()
        text = self._get(self.ep.filter_page).text
        if "login.cgi" in text or "GetRandCount" in text:
            # Session expired: log in again once.
            self.logged_in = False
            self.login()
            text = self._get(self.ep.filter_page).text
        return text

    def _csrf_token(self, page: str | None = None) -> str:
        page = page if page is not None else self._filter_page()
        m = re.search(r'id="hwonttoken"\s+value="([^"]+)"', page) or \
            re.search(r'value="([^"]+)"\s+id="hwonttoken"', page)
        if not m:
            raise RouterError("Could not find hwonttoken on the filter page. "
                              "The page path may differ on your firmware.")
        return m.group(1)

    # ---------- MAC filter ----------
    def get_filter(self, ssid: int = 1) -> FilterState:
        page = _unescape_js(self._filter_page())
        wlan = self.ep.wlan_path.format(ssid=ssid)
        obj = re.escape(f"{wlan}.{self.ep.filter_obj}.")
        entries = [
            MacEntry(id=m.group(1), mac=normalize_mac(m.group(2)), ssid=ssid)
            for m in re.finditer(
                rf'"({obj}\d+)"\s*,\s*"([0-9A-Fa-f:\-]{{17}})"', page)
        ]
        scope = _wlan_scope(page, wlan)
        enabled = _find_flag(scope, self.ep.enable_field)
        policy = _find_flag(scope, self.ep.policy_field)
        mode = None if policy is None else ("allow" if policy else "block")
        return FilterState(ssid=ssid, enabled=enabled, mode=mode, entries=entries)

    def add_mac(self, mac: str, ssid: int = 1) -> None:
        mac = normalize_mac(mac)
        if any(e.mac == mac for e in self.get_filter(ssid).entries):
            return
        wlan = self.ep.wlan_path.format(ssid=ssid)
        self._post(
            f"/addcfg.cgi?x={wlan}.{self.ep.filter_obj}&RequestFile={self.ep.request_file}",
            data={f"x.{self.ep.mac_field}": mac, "x.X_HW_Token": self._csrf_token()},
        )

    def delete_mac(self, entry_id: str) -> None:
        self._post(
            f"/del.cgi?RequestFile={self.ep.request_file}",
            data={entry_id: "", "x.X_HW_Token": self._csrf_token()},
        )

    def set_filter(self, ssid: int, enabled: bool, mode: str) -> None:
        if mode not in ("allow", "block"):
            raise ValueError("mode must be 'allow' or 'block'")
        wlan = self.ep.wlan_path.format(ssid=ssid)
        self._post(
            f"/set.cgi?x={wlan}&RequestFile={self.ep.request_file}",
            data={
                f"x.{self.ep.enable_field}": "1" if enabled else "0",
                f"x.{self.ep.policy_field}": "1" if mode == "allow" else "0",
                "x.X_HW_Token": self._csrf_token(),
            },
        )


def _wlan_scope(page: str, wlan: str) -> str:
    """The part of the page describing one WLAN object (not its filter entries).
    Falls back to the whole page if the firmware doesn't name the object."""
    m = re.search(re.escape(wlan) + r'"', page)
    return page[m.start():m.start() + 600] if m else page


def _find_flag(page: str, name: str) -> bool | None:
    m = re.search(rf'{re.escape(name)}\W{{1,6}}([01])\b', page)
    return None if not m else m.group(1) == "1"
