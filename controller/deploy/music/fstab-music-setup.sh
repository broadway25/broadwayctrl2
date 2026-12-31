#!/usr/bin/env bash
#
# Configure a reboot-proof fstab auto-mount for the music USB drive so it mounts
# at boot with Samba-writable / MPD-readable permissions.
#
# Idempotent: re-running is safe (skips the fstab edit if the UUID is already
# there). Backs up /etc/fstab and ROLLS BACK if the new mount fails to validate,
# so a bad entry can never leave the Pi unbootable.
#
# Usage (on the Pi):
#   bash ~/lync6/controller/deploy/music/fstab-music-setup.sh [UUID] [MOUNT] [FSTYPE] [OWNER]
# Defaults match this deployment's NTFS "MUSIC" drive.
set -euo pipefail

UUID_VAL="${1:-702AB14D2AB110D8}"
MOUNT="${2:-/mnt/music}"
FSTYPE="${3:-ntfs-3g}"
OWNER="${4:-pi}"

OPTS="defaults,nofail,uid=${OWNER},gid=audio,umask=002,windows_names,x-systemd.device-timeout=10"
FSTAB_LINE="UUID=${UUID_VAL}  ${MOUNT}  ${FSTYPE}  ${OPTS}  0  0"
BACKUP="/etc/fstab.bak.$(date +%Y%m%d-%H%M%S)"

echo "==> Target: UUID=${UUID_VAL} -> ${MOUNT} (${FSTYPE}), owner ${OWNER}"

echo "==> Ensuring mount point exists: ${MOUNT}"
sudo mkdir -p "${MOUNT}"

if [ "${FSTYPE}" = "ntfs-3g" ]; then
    echo "==> Ensuring ntfs-3g is installed"
    sudo apt-get install -y ntfs-3g
fi

echo "==> Adding 'mpd' to the 'audio' group (so it can read the library)"
sudo usermod -aG audio mpd || true

echo "==> Backing up /etc/fstab -> ${BACKUP}"
sudo cp /etc/fstab "${BACKUP}"

if grep -q "UUID=${UUID_VAL}" /etc/fstab; then
    echo "==> fstab already has an entry for UUID=${UUID_VAL} -- not adding another"
else
    echo "==> Appending fstab entry:"
    echo "      ${FSTAB_LINE}"
    echo "${FSTAB_LINE}" | sudo tee -a /etc/fstab >/dev/null
fi

echo "==> Stopping mpd to release the current mount"
sudo systemctl stop mpd || true

if mountpoint -q "${MOUNT}"; then
    echo "==> Unmounting the existing ${MOUNT}"
    sudo umount "${MOUNT}" || {
        echo "!! ${MOUNT} is busy. What is holding it:"
        sudo fuser -mv "${MOUNT}" || true
        echo "!! Stop that process and re-run. (fstab was not activated.)"
        exit 1
    }
fi

sudo systemctl daemon-reload

echo "==> Mounting ${MOUNT} per fstab"
if ! sudo mount "${MOUNT}"; then
    echo "!! Mount FAILED -- rolling back /etc/fstab from ${BACKUP}"
    sudo cp "${BACKUP}" /etc/fstab
    sudo systemctl daemon-reload
    echo "!! fstab restored. Trying numeric gid can help:"
    echo "!!   getent group audio   # then re-run with gid=<number> if it was a gid name issue"
    sudo systemctl start mpd || true
    exit 1
fi

echo "==> Mounted. Current options:"
findmnt "${MOUNT}" || true

echo "==> Verifying mpd can read the library"
if sudo -u mpd ls "${MOUNT}" >/dev/null 2>&1; then
    echo "   OK: mpd can read ${MOUNT}"
else
    echo "!! WARNING: mpd cannot read ${MOUNT}. Check uid/gid/umask in the options above."
fi

echo "==> Starting mpd + rescanning"
sudo systemctl start mpd
sleep 1
mpc update || true

echo
echo "Done. ${MOUNT} will now auto-mount at boot (nofail = boots even if unplugged)."
