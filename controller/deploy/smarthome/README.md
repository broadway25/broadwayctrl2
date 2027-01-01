# Alexa name-free control (local smart-home emulation)

Say **"Alexa, turn on Devotional"** — no invocation name, no "play" (so Alexa's
music domain can't hijack it), no cloud skill, no account linking, **no ngrok**.

How: [fauxmo](https://github.com/n8henrie/fauxmo) emulates Belkin **WeMo** switches
on your LAN. Alexa discovers them like any smart plug and, on on/off, fauxmo calls
the controller's `/api/voice/*` endpoints on `localhost`. Everything stays on the
home network.

## Devices
| Alexa device | "turn on" | "turn off" |
|---|---|---|
| **Devotional** | play the `Devotional` folder | pause |
| **Tamil** | play the `Tamil` folder | pause |
| **Amp** | power on + restore zones | graceful power-off |

## Prerequisites
- The controller is running and `LYNC6_VOICE_API_TOKEN` is set in
  `~/lync6/controller/.env` (the setup script reads it).
- Your Echo is on the **same Wi-Fi/LAN** as the Pi (WeMo discovery is LAN-local).

## Setup (on the Pi)
```bash
cd ~/lync6/controller && git pull
bash deploy/smarthome/setup.sh
```
It creates a venv, `pip install fauxmo`, generates `fauxmo-config.json` from the
template with your token injected (the generated file is git-ignored, perms 600),
and installs/starts the `lync6-fauxmo` systemd service (auto-starts on boot).

Then discover:
```
"Alexa, discover devices"      (or Alexa app -> Devices -> + -> Add Device -> Other)
```
and control:
```
"Alexa, turn on Devotional"
"Alexa, turn on Tamil"
"Alexa, turn off the amp"
```

## Add more folders
Edit `fauxmo-config.template.json` — copy a device block, change `name`,
`on_json.folder`, and give it a **unique `port`** (12343, 12344, …). Re-run
`setup.sh`, then "Alexa, discover devices" again.

## Notes / limits
- WeMo emulation is **on/off only** — no volume by voice here. Volume stays in the
  app, or via the custom skill ("ask music system to volume up"). (Dimmable/Hue
  emulation for volume is a future option.)
- This runs independently of the cloud custom skill + ngrok; you can use either or
  both. This one needs no internet.
- Troubleshoot: `systemctl status lync6-fauxmo`, `journalctl -u lync6-fauxmo -f`.
  If discovery fails, confirm Echo + Pi are on the same subnet and UDP 1900 isn't
  blocked.
