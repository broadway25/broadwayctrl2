# Music source services (Phase 3)

Three services run on the Pi; their audio output is mixed to the Pi's audio-out,
which is physically wired to **one dedicated HTD input** (set `LYNC6_MUSIC_INPUT_ID`,
default `12` = the old "MP3" input). The controller only *routes* zones to that
input and controls the local library (MPD); Spotify/AirPlay are driven by their
native senders.

## 1. Spotify Connect — raspotify (librespot)
```bash
curl -sL https://dtcooper.github.io/raspotify/install.sh | sh
# /etc/raspotify/conf: set LIBRESPOT_NAME="Lync6", LIBRESPOT_BITRATE="320"
sudo systemctl enable --now raspotify
```

## 2. AirPlay — shairport-sync
```bash
sudo apt install -y shairport-sync
# /etc/shairport-sync.conf: general = { name = "Lync6"; };
sudo systemctl enable --now shairport-sync
```

## 3. Local library — MPD
```bash
sudo apt install -y mpd mpc
# Use the shipped mpd.conf (music_directory -> /opt/lync6/music), then:
sudo systemctl enable --now mpd
```

## Audio routing notes
- If using the Pi 3.5mm jack: `sudo raspi-config` → set audio output to headphones,
  or set `ALSA` default to the DAC/HAT you installed.
- raspotify, shairport-sync and MPD can all target the same ALSA device; only one
  typically plays at a time. Set each service's `output_device`/ALSA default to the
  same sink so whichever source is active reaches the HTD input.
- `LYNC6_MUSIC_INPUT_ID` must match the HTD input the audio-out cable is plugged into.
