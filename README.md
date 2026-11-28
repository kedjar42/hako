# hako

A local web dashboard that logs in to a **Huawei HG8145X6-10** fiber router and manages its **Wi-Fi MAC access list** (block or allow devices by MAC address, on each band).

## Quick start

**Windows:** double-click `run.bat`. The first time, it installs what it needs and asks for the router address (it suggests your PC's default gateway), username and password. Then it opens the dashboard at http://127.0.0.1:8080, which is hako's own page, not the router's. To change the router settings later, type `C` when it starts. If something fails, the window shows the reason and also saves it to `hako.log`.

**Mac / Linux:**

Run this on a computer connected to your router's network:

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env        # then set ROUTER_PASS (and ROUTER_URL/USER if different)
.venv/bin/python -m hako.app
```

Open http://127.0.0.1:8080.

The router's admin address is usually `http://192.168.100.1` or `http://192.168.18.1`. Use the same username and password you use for its web page. Many ISPs ship `root` / `admin` or `telecomadmin` / `admintelecom`, or print them on the label.

## Features

- Shows the MAC filter list for the 2.4 GHz and 5 GHz bands
- Adds a MAC to one band or to both
- Removes entries
- Turns the filter on or off per band and switches between **Block listed** and **Allow only listed**. It asks for confirmation before turning on an empty allow list, because that would lock every device out, including yours.

## ⚠ Check against your firmware first

Huawei has no public API. hako repeats the requests your browser sends to the router's admin pages, and paths and field names can differ between firmware versions and ISPs. All of them are in `Endpoints` in `hako/router.py`.

If something doesn't work:
1. Open the router's admin page in Chrome or Firefox and press **F12**, then open the **Network** tab.
2. Make the same change by hand (for example, add a MAC in *Advanced → WLAN → MAC Filter*).
3. Compare the request URL and form fields with `Endpoints`, and update whatever differs.

Keep a second way to reach the router, such as an Ethernet cable, while you test **allow-only** mode.

## Development

A mock router copies the HG8145X6 endpoints, so you can work without the real device:

```bash
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m pytest
.venv/bin/python -m hako.mock_router                              # terminal 1 (login root/admin)
ROUTER_URL=http://127.0.0.1:8081 ROUTER_PASS=admin .venv/bin/python -m hako.app   # terminal 2
```

## Security notes

- The dashboard listens on `127.0.0.1` only, and its API accepts JSON requests only, so other websites can't send it forged form posts.
- Your router password is stored in `.env`, which git ignores.
- Most routers allow only one admin session at a time. While hako is logged in, the router's own web page may log you out, and the reverse.
