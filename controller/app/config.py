"""Runtime configuration (env-driven via pydantic-settings).

Replaces the old ``broadwayctrl.properties`` + the UI's hardcoded zone list.
Values can be overridden with environment variables (prefix ``LYNC6_``) or a
``.env`` file next to the service.
"""

from __future__ import annotations

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class ZoneConfig(BaseSettings):
    id: str
    name: str


# Default zone names (from the old Angular UI's hardcoded list).
DEFAULT_ZONE_NAMES: dict[str, str] = {
    "1": "Living",
    "2": "Dining",
    "3": "Office",
    "4": "Master",
    "5": "Smriti",
    "6": "Kavya",
}

# Default input/source names. 12 input channels; 8 = Chromecast, 12 = MP3, the
# rest generic. (1-6 keep the old room-style labels — change to Input-N if desired.)
DEFAULT_INPUT_NAMES: dict[str, str] = {
    "1": "Living",
    "2": "Dining",
    "3": "Office",
    "4": "Master",
    "5": "Smriti",
    "6": "Kavya",
    "7": "Input-7",
    "8": "Chromecast",
    "9": "Input-9",
    "10": "Input-10",
    "11": "Input-11",
    "12": "MP3",
}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="LYNC6_", env_file=".env", extra="ignore"
    )

    # --- HTTP server ---
    host: str = "0.0.0.0"
    port: int = 5000

    # --- Serial / HTD ---
    serial_port: str = "/dev/ttyUSB0"
    serial_baud: int = 38400
    # Seconds between automatic full status polls.
    poll_interval: float = 30.0
    # Mock serial (no hardware) for development on a laptop.
    serial_mock: bool = False

    # --- State store ---
    db_path: str = "lync6.sqlite"

    # --- Music ---
    # Which HTD input the Pi audio-out is physically wired to.
    music_input_id: str = "12"
    mpd_host: str = "127.0.0.1"
    mpd_port: int = 6600

    # --- Power (TP-Link Kasa) ---
    # TP-Link Kasa mains switch for the amp. Confirmed unit on the home LAN;
    # override via LYNC6_KASA_HOST or .env. Set to None/empty to disable power control.
    kasa_host: str | None = "10.101.9.102"
    # Minimum seconds the switch must stay in a state before it may change again.
    power_min_on_seconds: int = 60
    power_min_off_seconds: int = 60
    # Send an HTD mute + power-off command before cutting mains (prevents the
    # speaker "thump"/pop from an abrupt rail collapse on an amp with no output
    # muting relay).
    power_graceful_shutdown: bool = True
    # Seconds to wait after HTD power-off (standby) before the Kasa relay cuts
    # mains, so the output stage settles. Longer = quieter, to a point.
    power_graceful_delay_seconds: float = 2.5
    # After the amp is powered back ON via Kasa, replay the zone states
    # (power/source/volume/mute) captured at the last power-off.
    power_restore_on_boot: bool = True
    # Seconds to wait after mains-on before replaying, so the amp firmware has
    # booted and accepts RS232 commands.
    power_restore_delay_seconds: float = 6.0

    # --- Self-update (git pull + service restart, triggered from the app) ---
    # Enables POST /api/system/update. Runs a fixed script (no user input) that
    # fast-forwards the repo and restarts the service. Needs the sudoers rule in
    # deploy/lync6-sudoers. Disable to lock the endpoint out entirely.
    self_update_enabled: bool = True
    # Repo working dir to pull in, and the systemd unit to restart.
    self_update_dir: str = "/home/pi/lync6/controller"
    self_update_service: str = "lync6-controller"
    self_update_branch: str = "main"

    # --- Voice (Alexa) ---
    # Shared secret for the /api/voice/* endpoints. When set, callers must send
    # it as the `X-Voice-Token` header (the Alexa Lambda does). Leave None to
    # disable auth (fine on a private LAN; set it when exposing via a tunnel).
    voice_api_token: str | None = None
    # Voice "turn off": seconds to wait after zeroing all zones before cutting mains.
    voice_off_delay_seconds: int = 60
    # How many points "volume up/down" moves each active zone.
    voice_volume_step: int = 1
    # Folders exposed as name-free Alexa Smart Home devices ("Alexa, turn on X").
    # The Smart Home Lambda reads GET /api/voice/folders at discovery time and
    # registers one switch per name here. Keep this to a practical ~10-15; each
    # entry must match a real music subfolder name. Override via
    # LYNC6_VOICE_FOLDERS (JSON list) or .env.
    voice_folders: list[str] = Field(
        default_factory=lambda: ["Devotional", "Tamil"]
    )
    # Friendly name of the amp on/off Smart Home device ("Alexa, turn on <this>").
    voice_amp_device_name: str = "Amp"

    # Display names (JSON string overrides accepted via env).
    zone_names: dict[str, str] = Field(default_factory=lambda: dict(DEFAULT_ZONE_NAMES))
    input_names: dict[str, str] = Field(
        default_factory=lambda: dict(DEFAULT_INPUT_NAMES)
    )


settings = Settings()
