import builtins

import pytest

from hako import launcher


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(launcher, "ENV", tmp_path / ".env")
    monkeypatch.setattr(launcher, "LOG", tmp_path / "hako.log")
    monkeypatch.setattr(launcher, "router_reachable", lambda url: True)
    started = []
    monkeypatch.setattr("hako.app.main", lambda: started.append(True))
    return tmp_path, started


def feed(monkeypatch, answers, password="p@ss word é"):
    it = iter(answers)
    monkeypatch.setattr(builtins, "input", lambda prompt="": next(it))
    monkeypatch.setattr(launcher.getpass, "getpass", lambda prompt="": password)


def test_first_run_asks_and_saves(env, monkeypatch):
    tmp, started = env
    feed(monkeypatch, ["192.168.1.1", ""])
    launcher.main()
    cfg = launcher.read_env()
    assert cfg["ROUTER_URL"] == "http://192.168.1.1"
    assert cfg["ROUTER_USER"] == "root"
    assert cfg["ROUTER_PASS"] == "p@ss word é"
    assert started


def test_second_run_uses_saved(env, monkeypatch):
    tmp, started = env
    (tmp / ".env").write_bytes("﻿ROUTER_URL=http://10.0.0.1\nROUTER_USER=admin\nROUTER_PASS=x\n".encode())
    feed(monkeypatch, [""])  # just Enter
    launcher.main()
    assert launcher.read_env()["ROUTER_URL"] == "http://10.0.0.1"
    assert started


def test_change_settings(env, monkeypatch):
    tmp, _ = env
    (tmp / ".env").write_text("ROUTER_URL=http://10.0.0.1\nROUTER_USER=admin\nROUTER_PASS=x\n")
    feed(monkeypatch, ["c", "192.168.18.1", "telecomadmin"], password="new")
    launcher.main()
    cfg = launcher.read_env()
    assert (cfg["ROUTER_URL"], cfg["ROUTER_USER"], cfg["ROUTER_PASS"]) == \
        ("http://192.168.18.1", "telecomadmin", "new")
