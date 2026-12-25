# PiLED

Linux-native, open-source, WLED-like LED controller for Raspberry Pi 5 (and other Linux SBCs).
Controls addressable LED strips (WS2811/WS2812B/WS2813/SK6812/APA102/SK9822) and 12V/24V analog
PWM strips (single-colour, CCT, RGB, RGBW, RGBCCT) from one web interface, with segments,
effects, presets, an automatic PSU current limiter (ABL) and a REST/WebSocket API with a
WLED JSON compatibility layer.

See `specs.md` for the full requirements specification.

## Architecture

```
browser (Vue 3 SPA)  --REST/WS-->  FastAPI backend (piled)
                                      |  renderer thread (>=30 FPS, target 40-60)
                                      |  power limiter (estimated-current ABL)
                                      v
                              LED drivers (common interface)
              neopixel/Blinka (PIO on Pi 5, PWM/DMA via rpi_ws281x on Pi <= 4)
              | spidev (APA102/SK9822) | sysfs PWM | simulated
                                      |
                              SQLite + JSON (data dir)
```

The renderer runs in a dedicated thread, independent of web requests and browser connections.
If no LED hardware is present (dev machine, CI, x86 container), every output automatically
falls back to a **simulated driver** with the same interface that reports frame rate, estimated
current and output state, so the whole stack (effects, segments, limiter, presets) is fully
testable without hardware.

## Quick start — Docker (recommended for dev/CI)

```bash
docker compose up -d --build
# web UI + API: http://localhost:8080
```

The image is multi-arch (linux/arm64, linux/amd64):

```bash
docker buildx build --platform linux/arm64,linux/amd64 -t yourname/piled:latest --push .
```

`docker-compose.yml` persists all data in `./data`, restarts automatically
(`restart: unless-stopped`), maps port 8080 (or use `network_mode: host` — see comments in the
file) and runs privileged so the container can reach GPIO/PWM/SPI/DMA. For a granular
alternative to `privileged: true`, see the commented `devices:` list in `docker-compose.yml`.
Stop with `docker compose stop` — PiLED shuts the LEDs off safely on SIGTERM.

## Production — native systemd service on Raspberry Pi OS

```bash
sudo apt-get install -y python3-venv python3-dev gcc libffi-dev
sudo mkdir -p /opt/piled /var/lib/piled
sudo apt install python3-gpiozero python3-lgpio   # software PWM for analog strips
sudo python3 -m venv --system-site-packages /opt/piled/venv
sudo /opt/piled/venv/bin/pip install "/opt/piled-src[hardware]"   # rpi_ws281x + spidev + Blinka on arm64
# on Raspberry Pi 5 add the pi5 extra (PIO neopixel driver, rpi_ws281x DMA unsupported):
# sudo /opt/piled/venv/bin/pip install "/opt/piled-src[hardware,pi5]"
sudo cp -r backend /opt/piled/
sudo cp deploy/pileld.service /etc/systemd/system/
sudo systemctl daemon-reload && sudo systemctl enable --now pileld
journalctl -u pileld -f
```

The service auto-restarts on failure, logs to journald and turns the LEDs off on stop.

## Home Assistant

PiLED emulates the [WLED](https://kno.wled.ge/) JSON API, so the built-in WLED
integration of Home Assistant works with it. PiLED announces itself over mDNS:
open **Settings → Devices & services** and add the discovered *PiLED* device (or
add the WLED integration by IP address). Both must be on the same network.

- The WLED API is served on port 80 (`PILED_WLED_PORT`, `0` disables it).
- Like WLED it needs **no login**. Disable it or limit it to certain IP
  addresses under *Settings → Home Assistant (WLED API)*.
- Supported: on/off, brightness, colour, effect, speed, intensity, palette,
  segments, presets and playlists. An analog strip appears as a light with one segment. Nightlight, sync, restart and
  firmware update controls have no effect or are not offered.

## Development on a remote Linux host over SSH

Deploy the repo to any Linux machine (e.g. a Raspberry Pi) and run it from the
user's home directory as a systemd service:

```bash
# one-time bootstrap (reads the remote sudo password once from
# $PILED_REMOTE_PASS or ~/.piled-remote-pass, then expects SSH key auth):
export PILED_REMOTE_HOST=192.168.5.108 PILED_REMOTE_USER=leon   # any Linux host
PILED_REMOTE_PASS=... ./deploy/setup-remote-dev.sh
# web UI + API: http://192.168.5.108:8080  (default login admin/admin)
```

This copies the repo (including `.git`) to `$PILED_REMOTE_DIR` (default
`~/piled`) on the remote, builds the frontend, creates a venv with `.[hardware]`,
installs the `piled-dev` systemd unit (from `deploy/pileld-dev.service`, paths
substituted) and grants passwordless `sudo systemctl restart piled-dev`.
The only hardware-specific part is auto-detected on the remote: on a Raspberry
Pi 5 the `pi5` extra (PIO neopixel driver) is installed as well.

Daily dev loop — every change lands back in this repo on your PC:

```bash
./deploy/sync-to-remote.sh      # push local changes to the remote + restart piled-dev
./deploy/sync-from-remote.sh    # pull remote-side changes back, then commit here
git fetch remote && git merge remote/main   # or fetch commits made on the remote
                                # (git remote add remote ssh://user@host$HOME/piled)
ssh "$PILED_REMOTE_USER@$PILED_REMOTE_HOST" 'journalctl -u piled-dev -f'   # logs
```

## Hardware wiring

- **Addressable strips (5V)**: data line to a PWM/PIO-capable GPIO driven by the Adafruit
  Blinka `neopixel` library — the same stack as the
  [ANAVI Miracle uHAT examples](https://github.com/AnaviTechnology/anavi-examples/tree/master#anavi-miracle-uhat)
  (`neopixel.NeoPixel(board.D18, ...)`; the Miracle uHAT DIN is pin 12 = GPIO18). Supported
  pins: GPIO 10/12/13/18/19/21. On **Raspberry Pi 5** the BCM2712 has no DMA channel usable
  by rpi_ws281x, so Blinka uses its PIO-based driver (package
  `Adafruit-Blinka-Raspberry-Pi5-Neopixel`, installed via the `pi5` pip extra); on Pi <= 4
  Blinka drives rpi_ws281x (PWM/DMA) internally, so one backend covers all Pis. This is the
  only WS281x backend (`driver: "auto"`/`"neopixel"`; the old direct `rpi_ws281x` driver was
  removed as redundant). APA102/SK9822 use SPI (`/dev/spidev0.x`). Common GND between Pi and
  strip; power the strip from a properly rated PSU.
- **ANAVI Light pHAT** (12V RGB, non-addressable): select *Analog* in Settings; the
  default pins are red GPIO9, green GPIO11 and blue GPIO10, driven by software PWM
  (`gpiozero` + `lgpio`). Segments and pixel effects do not apply. Keep SPI disabled,
  as it uses the same pins. Set the LED count (default 30): the power estimate
  assumes 20 mA per LED at full white.
- **12V/24V analog strips**: driven through MOSFETs on hardware PWM channels via sysfs
  (`/sys/class/pwm`), following the wiring of the
  [Anavi Light pHAT](https://github.com/AnaviTechnology/anavi-docs/blob/main/anavi-light-phat/anavi-light-phat.md)
  (e.g. `pwmchip2`, channels 0/2/3 for R/G/B). Configure each PWM channel (`chip`, `channel`,
  `gpio`) in the output settings; 12V and 24V strips are both supported — set the output
  voltage and per-channel max current accordingly.

On non-Pi or hardware-less machines every driver degrades to the simulated driver
(set `PILED_SIMULATE=1` to force it).

## Configuration (environment variables)

| Variable | Default | Meaning |
|---|---|---|
| `PILED_DATA_DIR` | `data` (or `/data` in Docker) | SQLite DB + JSON backups |
| `PILED_HOST` / `PILED_PORT` | `0.0.0.0` / `8080` | bind address |
| `PILED_FPS` | `40` | renderer target FPS (30 min, 40–60 typical) |
| `PILED_SIMULATE` | unset | force simulated drivers |
| `PILED_RENDER` | `1` | set `0` to disable the renderer thread |
| `PILED_STATIC_DIR` | `/app/static` | built frontend (served at `/`) |

## Security (login, users, roles)

Authentication is **enabled by default** with `admin` / `admin` — change this immediately
(Settings → Security & users, or header → *password*).

- Passwords are stored **bcrypt-hashed** (cost 12) in the SQLite DB — never in plaintext.
- Login creates a session token (`HttpOnly`, `SameSite=Lax` cookie `piled_session`, 7-day expiry);
  only the SHA-256 hash of the token is stored server-side. `POST /api/auth/logout` revokes it.
- API clients (e.g. Home Assistant) can use `Authorization: Bearer <session-token>` instead of the cookie.
- Roles:
  - **admin** — everything: outputs, segments, palettes, power limiter settings, presets, backup/restore, user management.
  - **user** — control only: on/off, brightness, colours, effects, palettes, loading presets, live preview. No config changes.
- Admins can add/remove users and reset passwords in the web UI (Settings → Security & users);
  the last admin cannot be deleted/demoted. Login is throttled (10 attempts/min/IP).
- Auth can be disabled by an admin (`PUT /api/auth/settings {"enabled": false}`) — then the API is open,
  matching the trusted-LAN default of spec §3.15.

Endpoints: `POST /api/auth/login`, `POST /api/auth/logout`, `GET /api/auth/me`,
`POST /api/auth/change-password`, `GET/POST /api/auth/users`, `PUT/DELETE /api/auth/users/{name}`,
`GET/PUT /api/auth/settings`.

## API

- Brightness is expressed in **percent, 0–100 %** (100 % = 255 PWM) in `/api/state` and in
  output/segment configs. The WLED-compatible `/json/*` endpoints keep WLED's 0–255
  `bri`/`lum` wire scale and are mapped automatically.
- Segments use 0-based half-open ranges on the wire (`start`/`stop`, WLED-compatible);
  the web UI shows them 1-based and inclusive (first LED = 1, first segment id = 1, so
  10 LEDs split in two is `1–5` and `6–10`).
- REST: `/api/state`, `/api/outputs`, `/api/outputs/{id}/segments`, `/api/effects`,
  `/api/palettes`, `/api/power`, `/api/presets`, `/api/info`, `/api/backup` — see
  `backend/piled/api/routes.py`.
- WebSocket: `/ws` streams `{type:"state", state, preview}` ~4×/s; send
  `{"cmd":"state","patch":{...}}` to control.
- WLED-compatible JSON API (for Home Assistant's WLED integration etc.):
  `/json/state` (GET/POST), `/json/info`, `/json/effects`, `/json/palettes`, `/json/cfg`.

## Development

```bash
python3 -m venv /tmp/piled-venv
/tmp/piled-venv/bin/pip install -e ".[dev]"     # from repo root
/tmp/piled-venv/bin/python -m pytest tests -q   # 45 tests, simulated drivers
PILED_SIMULATE=1 PYTHONPATH=backend /tmp/piled-venv/bin/python -m piled   # run backend
cd frontend && npm install && npm run dev       # frontend dev server (proxies to :8080)
```

The Vue 3 + TypeScript frontend in `frontend/` is built by the Dockerfile (node stage);
it is served by the backend at `/` in production.

## Roadmap (spec §4)

Phases 1–3 + API skeleton are implemented: architecture, drivers (hardware + simulated),
Docker/systemd deployment, rendering engine, colour/brightness management, maximum PSU current
limiter (addressable **and** analog), segments, 21 builtin effects, presets, REST/WS/WLED API.
Next: playlists & transitions (6), USB audio + music-reactive effects (7), sync/MQTT/E1.31 (9),
auth & mDNS (10).
