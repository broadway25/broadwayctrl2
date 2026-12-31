#!/usr/bin/env bash
#
# Self-update the Lync6 controller: fast-forward the repo and restart the
# systemd service. Triggered from the app via POST /api/system/update, which
# launches this script DETACHED (new session) so it survives the service
# process being killed during the restart.
#
# Args (passed by the API from settings):
#   $1 = repo working dir   (e.g. /home/pi/lync6/controller)
#   $2 = systemd unit name  (e.g. lync6-controller)
#   $3 = git branch         (e.g. main)
#
# Requires the sudoers rule in deploy/lync6-sudoers so the service user can
# restart the unit without a password.
set -euo pipefail

DIR="${1:-/home/pi/lync6/controller}"
UNIT="${2:-lync6-controller}"
BRANCH="${3:-main}"
LOG="/tmp/lync6-self-update.log"

{
    echo "=== $(date -Is) self-update starting (dir=$DIR unit=$UNIT branch=$BRANCH) ==="
    cd "$DIR"
    git fetch --prune origin "$BRANCH"
    git merge --ff-only "origin/$BRANCH"
    echo "now at: $(git rev-parse --short HEAD) $(git log -1 --pretty=%s)"
    # --no-block: systemd queues the restart in PID 1 and returns immediately,
    # so the restart still happens even though this script (and its parent) are
    # about to be killed when the service's cgroup is torn down.
    sudo systemctl restart --no-block "$UNIT"
    echo "=== $(date -Is) restart queued ==="
} >>"$LOG" 2>&1
