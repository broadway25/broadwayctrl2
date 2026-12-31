#!/usr/bin/env bash
#
# Set up a Samba share for the Lync6 music library so you can drag music folders
# onto the Pi from any computer. Idempotent -- safe to re-run.
#
# Usage (on the Pi):
#   bash ~/lync6/controller/deploy/music/samba-setup.sh [SHARE_DIR] [SMB_USER]
# Defaults: SHARE_DIR=/mnt/music  SMB_USER=pi
set -euo pipefail

SHARE_DIR="${1:-/mnt/music}"
SMB_USER="${2:-pi}"
SMB_CONF="/etc/samba/smb.conf"

echo "==> Installing Samba"
sudo apt-get update -y
sudo apt-get install -y samba samba-common-bin

echo "==> Ensuring share dir exists: $SHARE_DIR"
sudo mkdir -p "$SHARE_DIR"

if grep -q '^\[music\]' "$SMB_CONF"; then
    echo "==> [music] share already in $SMB_CONF -- leaving it"
else
    echo "==> Appending [music] share to $SMB_CONF"
    sudo tee -a "$SMB_CONF" >/dev/null <<EOF

[music]
   comment = Lync6 music library
   path = $SHARE_DIR
   browseable = yes
   read only = no
   writable = yes
   guest ok = no
   valid users = $SMB_USER
   force user = $SMB_USER
   force group = $SMB_USER
   create mask = 0664
   directory mask = 0775
EOF
fi

echo "==> Validating config"
testparm -s >/dev/null

echo "==> Enabling + restarting smbd"
sudo systemctl enable smbd
sudo systemctl restart smbd

PI_IP="$(hostname -I 2>/dev/null | awk '{print $1}')"
cat <<EOF

==================================================================
Samba is up. One manual step -- set this user's Samba password:

    sudo smbpasswd -a $SMB_USER

Then connect from your computer:
    macOS    : Finder -> Go -> Connect to Server -> smb://${PI_IP:-<pi-ip>}/music
    Windows  : \\\\${PI_IP:-<pi-ip>}\\music
    (log in as '$SMB_USER' with the Samba password you just set)

After copying music, hit "Rescan library" in the app (or: mpc update).

NOTE: if $SHARE_DIR is a vfat/exFAT USB drive, unix permissions are set by the
mount options, not by Samba. Make sure the fstab entry mounts it writable by
'$SMB_USER' and readable by 'mpd' (e.g. uid=$SMB_USER,gid=audio,umask=002), and
that 'mpd' is in that group:  sudo usermod -aG audio mpd
==================================================================
EOF
