#!/usr/bin/env bash
#
# Set up fauxmo: emulates WeMo smart-home switches on the LAN so Alexa can
# control the Lync6 by name ("Alexa, turn on Devotional") with NO skill, NO
# account linking, and NO ngrok -- it talks to the controller on localhost.
#
# Devices created: Devotional, Tamil (on=play folder / off=pause) and Amp
# (on=power on+restore / off=graceful off). Edit fauxmo-config.template.json to
# add more folders (give each a unique port), then re-run this.
#
# Usage (on the Pi):
#   bash ~/lync6/controller/deploy/smarthome/setup.sh
set -euo pipefail

CTRL_DIR="${1:-/home/pi/lync6/controller}"
VENV="${HOME}/lync6/fauxmo-venv"
TEMPLATE="${CTRL_DIR}/deploy/smarthome/fauxmo-config.template.json"
CONFIG="${CTRL_DIR}/deploy/smarthome/fauxmo-config.json"  # generated (gitignored)

# Pull the voice token from the controller's .env so fauxmo can authenticate.
TOKEN=""
if [ -f "${CTRL_DIR}/.env" ]; then
    TOKEN="$(grep -E '^LYNC6_VOICE_API_TOKEN=' "${CTRL_DIR}/.env" | head -1 | cut -d= -f2-)"
fi
if [ -z "${TOKEN}" ]; then
    echo "!! LYNC6_VOICE_API_TOKEN not found in ${CTRL_DIR}/.env" >&2
    echo "   Add it there (the same token you set for Alexa), then re-run." >&2
    exit 1
fi

echo "==> Creating fauxmo venv at ${VENV}"
python3 -m venv "${VENV}"
"${VENV}/bin/pip" install --upgrade pip >/dev/null
"${VENV}/bin/pip" install fauxmo

echo "==> Generating ${CONFIG} from template (token injected)"
sed "s|__VOICE_TOKEN__|${TOKEN}|g" "${TEMPLATE}" > "${CONFIG}"
chmod 600 "${CONFIG}"  # it holds the token

echo "==> Installing + starting the systemd service"
sudo cp "${CTRL_DIR}/deploy/smarthome/fauxmo.service" /etc/systemd/system/lync6-fauxmo.service
sudo systemctl daemon-reload
sudo systemctl enable --now lync6-fauxmo

sleep 2
systemctl --no-pager --full status lync6-fauxmo | head -n 6 || true

cat <<'EOF'

==================================================================
Emulated devices are live. In the Alexa app (or voice):
  "Alexa, discover devices"      (wait ~20s)
Then:
  "Alexa, turn on Devotional"    -> plays the Devotional folder
  "Alexa, turn on Tamil"         -> plays the Tamil folder
  "Alexa, turn off Devotional"   -> pause
  "Alexa, turn on the amp"       -> power on + restore zones
  "Alexa, turn off the amp"      -> graceful power-off

Your Echo must be on the SAME home Wi-Fi/LAN as the Pi (it is).
To add folders: edit deploy/smarthome/fauxmo-config.template.json (unique
port per device), re-run this script, then "Alexa, discover devices" again.
==================================================================
EOF
