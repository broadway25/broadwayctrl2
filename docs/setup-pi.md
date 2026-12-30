# Raspberry Pi setup

## 1. OS + packages
- Raspberry Pi OS (64-bit, Bookworm). `sudo apt update && sudo apt install -y python3-venv git`.
- A USB-RS232 adapter (FTDI recommended) between the Pi and the HTD Lync "RS-232" port.

## 2. Find the serial port
```bash
ls -l /dev/serial/by-id/      # stable path for the FTDI adapter
dmesg | grep ttyUSB           # usually /dev/ttyUSB0
```
Prefer the `by-id` path in `.env` so it survives reboots. Add the service user to
the `dialout` group: `sudo usermod -aG dialout pi`.

HTD Lync serial defaults: **38400 baud, 8N1** (matches `broadwayctrl.properties`).

## 3. Install the controller
```bash
sudo mkdir -p /opt/lync6 && sudo chown pi:pi /opt/lync6
cp -r controller /opt/lync6/controller
cd /opt/lync6/controller
python3 -m venv .venv && . .venv/bin/activate
pip install -e .
cp .env.example .env     # edit serial port, kasa host, music input id
```

## 4. Validate the feedback layout (one-time)
```bash
. .venv/bin/activate
python -m tools.sniff --port /dev/ttyUSB0 --baud 38400
```
Toggle a zone from a keypad, re-run, diff the hex, and tune the constants in
`app/htd/feedback.py` until parsed state matches the amp. (See docs/protocol.md.)

## 5. Services
```bash
sudo cp deploy/lync6-controller.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now lync6-controller
curl http://localhost:5000/health        # {"status":"ok"}
curl http://localhost:5000/api/state
```
Music services: follow `deploy/music/README.md` (raspotify, shairport-sync, MPD).
The old `rc.local` Java jars are no longer used — the Kasa switch control is now
built into this controller.

## 6. Audio routing
Wire the Pi audio-out (3.5mm jack or DAC/HAT) into the HTD input named by
`LYNC6_MUSIC_INPUT_ID` (default 12). Point raspotify / shairport-sync / MPD at the
same ALSA sink.

## Development without hardware
Set `LYNC6_SERIAL_MOCK=true` to run the full stack on a laptop; the mock transport
fabricates amp feedback so the API and app can be exercised end-to-end.
```bash
cd controller && python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
LYNC6_SERIAL_MOCK=true uvicorn app.main:app --reload
pytest -q
```
