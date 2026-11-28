import threading

import pytest
from werkzeug.serving import make_server

from hako.app import create_app
from hako.mock_router import create_mock
from hako.router import HuaweiONT, RouterError, normalize_mac


@pytest.fixture
def mock():
    app = create_mock()
    srv = make_server("127.0.0.1", 0, app)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    yield app, f"http://127.0.0.1:{srv.server_port}"
    srv.shutdown()


@pytest.fixture
def router(mock):
    return HuaweiONT(mock[1], "root", "admin")


def test_normalize_mac():
    assert normalize_mac("aa-bb-cc-dd-ee-ff") == "AA:BB:CC:DD:EE:FF"
    with pytest.raises(ValueError):
        normalize_mac("not-a-mac")


def test_router_url_without_scheme():
    assert HuaweiONT(" 192.168.1.1/ ", "u", "p").base_url == "http://192.168.1.1"


def test_bad_password(mock):
    with pytest.raises(RouterError):
        HuaweiONT(mock[1], "root", "wrong").login()


def test_add_list_delete(router):
    router.add_mac("aa:bb:cc:dd:ee:ff", 1)
    router.add_mac("aa:bb:cc:dd:ee:ff", 1)  # duplicate is ignored
    router.add_mac("11:22:33:44:55:66", 5)
    f1, f5 = router.get_filter(1), router.get_filter(5)
    assert [e.mac for e in f1.entries] == ["AA:BB:CC:DD:EE:FF"]
    assert [e.mac for e in f5.entries] == ["11:22:33:44:55:66"]
    router.delete_mac(f1.entries[0].id)
    assert router.get_filter(1).entries == []
    assert len(router.get_filter(5).entries) == 1


def test_set_filter_is_per_band(router):
    router.set_filter(5, True, "allow")
    f1, f5 = router.get_filter(1), router.get_filter(5)
    assert (f1.enabled, f1.mode) == (False, "block")
    assert (f5.enabled, f5.mode) == (True, "allow")


def test_relogin_after_session_expiry(mock, router):
    router.get_filter(1)
    mock[0].state["sessions"].clear()  # router drops the session
    router.add_mac("aa:bb:cc:dd:ee:01", 1)
    assert len(router.get_filter(1).entries) == 1


def test_dashboard_api(router):
    c = create_app(router, ssids=[1, 5]).test_client()
    assert c.post("/api/macs", json={"mac": "aa:bb:cc:dd:ee:ff"}).status_code == 200
    data = c.get("/api/filters").get_json()
    assert all(len(f["entries"]) == 1 for f in data)  # added to both bands
    assert c.post("/api/macs", json={"mac": "zz"}).status_code == 400
    assert c.post("/api/macs", data={"mac": "aa:bb:cc:dd:ee:ff"}).status_code == 400  # non-JSON
    assert c.put("/api/filters/1", json={"enabled": True, "mode": "block"}).status_code == 200
    c.delete("/api/macs", json={"id": data[0]["entries"][0]["id"]})
    data = c.get("/api/filters").get_json()
    assert data[0]["enabled"] is True and data[0]["entries"] == []
    assert c.get("/").status_code == 200
