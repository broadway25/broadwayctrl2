# Music source services (Phase 3)

Three services run on the Pi; their audio-out goes to the Pi's **3.5mm analog
jack**, which is physically wired to **one dedicated HTD input** (`LYNC6_MUSIC_INPUT_ID`,
default `12` = the old "MP3" input). The controller only *routes* zones to that
input and controls the **local library (MPD)**; Spotify/AirPlay are driven by their
native sender apps — we just surface now-playing + which source is active.

Run everything below on the Pi (`ssh pi@RASP-SER01.local`). Files referenced live
in this folder (`~/lync6/controller/deploy/music/` after `git pull`).

---

## 0. Audio routing — do this first
Force audio out the 3.5mm jack and confirm the card name:
```bash
sudo raspi-config        # System Options -> Audio -> "Headphones" (3.5mm jack)
aplay -l                 # note the analog card — usually: card 0: Headphones [bcm2835 Headphones]
```
Test tone (should come out the HTD input → whichever zone is on that source):
```bash
speaker-test -D plughw:Headphones -c2 -twav -l1
```

> **We do NOT use dmix.** Bookworm Lite has no PipeWire/PulseAudio, and ALSA dmix
> across multiple service users (mpd/raspotify/shairport, each a different user)
> caused contention — MPD playback stalled at 0:00. Each player instead opens the
> card directly (`plughw:Headphones`); only **one source plays at a time**, which is
> fine for whole-house audio. (`deploy/music/asound.conf` is kept for reference only
> — don't install it unless you actually need simultaneous mixing and are ready to
> debug cross-user dmix IPC permissions.)
> If you add a USB DAC/HAT, use its name from `aplay -l` in place of `Headphones`.

---

## 1. Local library — MPD
```bash
sudo apt update && sudo apt install -y mpd mpc
sudo cp ~/lync6/controller/deploy/music/mpd.conf /etc/mpd.conf
# Put your music under the music_directory (default /mnt/music — a USB mount or a dir).
# MPD runs as user `mpd`; it must be able to read that path:
sudo usermod -aG <group-that-can-read-music> mpd   # e.g. the mount's group; or chmod the dir
sudo systemctl restart mpd
mpc update && sleep 3 && mpc stats     # should show tracks once the library is scanned
mpc add / && mpc play                  # quick play test
```
The controller connects to `127.0.0.1:6600`, so the app's **Music tab transport
(play/pause/next/prev)** and now-playing work as soon as MPD is up.

## 2. Spotify Connect — raspotify (librespot)  ⚠️ BLOCKED by Spotify
> Since late 2025 Spotify refuses the per-track audio decryption key to many
> accounts on librespot devices (`error audio key 0 1` → `Unable to load key` →
> decode fails → skip). It affects all librespot versions; **there is no fix on our
> side**. Librespot also holds the sound card open while idle, starving MPD — so we
> **disable it**: `sudo systemctl disable --now raspotify`. For Spotify, **AirPlay
> from the phone** to Lync6 instead (§3). Install steps kept for reference:
```bash
sudo apt install -y curl && curl -sSL https://dtcooper.github.io/raspotify/install.sh | sh
```
`/etc/raspotify/conf`: `LIBRESPOT_NAME="Lync6"`, `LIBRESPOT_DEVICE="plughw:Headphones"`,
`LIBRESPOT_INITIAL_VOLUME="100"`. Then `sudo systemctl restart raspotify` and pick
**"Lync6"** in the Spotify app — but expect the audio-key failure above.

## 3. AirPlay — shairport-sync
```bash
sudo apt install -y shairport-sync
```
Edit `/etc/shairport-sync.conf`:
```
general = { name = "Lync6"; };
alsa    = { output_device = "plughw:Headphones"; };   // direct to the card
```
```bash
sudo systemctl enable --now shairport-sync
```
Then AirPlay to **"Lync6"** from an Apple device.

---

## Hearing it in a zone
Audio only reaches a room if that zone is **on** and set to the **music input (12)**.
From the app: set the zone's Source to **MP3**, power it on, raise volume. Or use the
controller convenience call `POST /api/music/listen` (routes chosen zones to the music
input, optionally starts MPD).

## Loading music over the network — Samba share
So you can drag music folders onto the Pi from any computer (no USB shuffling):
```bash
bash ~/lync6/controller/deploy/music/samba-setup.sh   # installs + configures Samba
sudo smbpasswd -a pi                                   # set the share password (one-time)
```
Then connect to the share:
- **macOS:** Finder → Go → Connect to Server → `smb://<pi-ip>/music`
- **Windows:** `\\<pi-ip>\music`

Log in as `pi` with the Samba password. Copy folders in, then tap **Rescan library**
in the app (or `mpc update`). Share stanza reference: `deploy/music/smb-music.conf`.

> **USB / permissions:** if `/mnt/music` is a vfat/exFAT/NTFS USB drive, unix
> permissions come from the fstab **mount options**, not Samba. Mount it writable
> by `pi` and readable by `mpd` (`uid=pi,gid=audio,umask=002`) and add mpd to that
> group: `sudo usermod -aG audio mpd`. On ext4 the share's masks handle it. Also
> make sure the drive is auto-mounted at boot (fstab) or the share is empty after
> a reboot.

### fstab auto-mount for this deployment (NTFS "MUSIC" drive)
The music USB is NTFS (`ntfs-3g`). Add this one line to `/etc/fstab` so it
auto-mounts at boot with Samba-writable / MPD-readable permissions:
```
UUID=702AB14D2AB110D8  /mnt/music  ntfs-3g  defaults,nofail,uid=pi,gid=audio,umask=002,windows_names,x-systemd.device-timeout=10  0  0
```
Apply without rebooting:
```bash
sudo cp /etc/fstab /etc/fstab.bak        # backup
sudo apt-get install -y ntfs-3g          # usually already present
sudo usermod -aG audio mpd               # let mpd read via the audio group
sudo systemctl stop mpd                  # release the current mount
sudo umount /mnt/music                    # unmount the root-owned auto-mount
sudo nano /etc/fstab                      # add the line above
sudo systemctl daemon-reload
sudo mount -a                             # mount per fstab (no reboot needed)
findmnt /mnt/music                        # verify uid=pi,gid=audio in the options
sudo -u mpd ls /mnt/music                 # must list files (read OK)
sudo systemctl start mpd && mpc update
```
> If `mount -a` errors on `gid=audio`, use the numeric gid instead
> (`getent group audio` → e.g. `gid=29`).

## Troubleshooting
- **Samba share not visible / can't log in** → `systemctl status smbd`; confirm you
  ran `sudo smbpasswd -a pi`; `testparm -s` validates the config; same LAN only.
- **No sound at all** → wrong ALSA card. Re-check `aplay -l` and the names in
  `/etc/asound.conf`; `speaker-test -D default` must play.
- **"device or resource busy"** → a service is grabbing `hw:` directly instead of
  `default`/dmix. Make sure MPD `device "default"`, librespot `LIBRESPOT_DEVICE=default`,
  shairport `output_device = "default"`.
- **MPD finds no tracks** → `music_directory` wrong or unreadable by the `mpd` user;
  `sudo -u mpd ls /mnt/music` must list files, then `mpc update`.
- **Spotify/AirPlay device not shown** → service not running / not on the same LAN:
  `systemctl status raspotify shairport-sync`.
