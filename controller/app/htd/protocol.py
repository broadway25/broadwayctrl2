"""HTD Lync 6 RS232 protocol encoder.

Ported from the proven Scala implementation
(broadway25/broadwayctrl -> MediaPlayerActor.scala). The frame format is:

    0x02 0x00 <zone> <cmdCode> <data> <checksum>

      0x02, 0x00 : header / reserved (constant)
      zone       : 0x00 = all, 0x01..0x06 = zones 1..6
      cmdCode    : 0x04 common command, 0x15 volume, 0x01 mp3 repeat, 0x05 query
      data       : command / data byte
      checksum   : (sum of all preceding bytes) mod 256

All public helpers return ``list[int]`` of byte values (0..255). The serial
layer is responsible for writing the bytes and the trailing carriage return.

This module is pure (no I/O) so it can be unit-tested against known-good frames.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

# --- Static maps (ported verbatim from MediaPlayerActor.scala) ---------------

# Zone identifiers. 0x00 addresses all zones.
ZONES: dict[str, int] = {
    "all": 0x00,
    "1": 0x01,
    "2": 0x02,
    "3": 0x03,
    "4": 0x04,
    "5": 0x05,
    "6": 0x06,
}

# 12 input channels: input 1 -> 0x10 (16) ... input 12 -> 0x1B (27).
INPUT_IDS: dict[str, int] = {str(v + 1): (16 + v) for v in range(12)}

# Party-mode inputs: input 1 -> 0x36 (54) ...
PARTY_INPUT_IDS: dict[str, int] = {str(v + 1): (54 + v) for v in range(12)}

# Volume curve. The amp's volume data byte starts at 0xC5 for level 1, runs up
# to 0xFF for level 59, and wraps to 0x00 for level 60 (maximum).
VOLUME_NOS: dict[str, int] = {str(v): (196 + v) for v in range(1, 60)}
VOLUME_NOS["60"] = 0x00
# Level 0 (silent) is the natural extension of the curve: data = 196 + 0 = 0xC4,
# matching the feedback decode (level = raw - 196). Used by the "turn off" voice
# action to drop every zone to 0 before cutting mains.
VOLUME_NOS["0"] = 0xC4

# Command data bytes (the <data> field for a 0x04 common command, unless the
# command remaps the command code -- see FRAME_BUILDERS below).
HTD_COMMANDS: dict[str, int] = {
    "poweron": 0x55,
    "poweroff": 0x56,
    "muteon": 0x1E,
    "muteoff": 0x1F,
    "dndon": 0x59,
    "dndoff": 0x5A,
    "mp3repeaton": 0xFF,
    "mp3repeatoff": 0x00,
    "mp3forward": 0x0A,
    "mp3play": 0x0B,
    "mp3back": 0x0C,
    "mp3stop": 0x0D,
    "volume": 0x31,
    "input": 0x32,
    "partyinput": 0x33,
}

# Command codes used in the 4th frame byte.
CMD_CODE_COMMON: int = 0x04
CMD_CODE_VOLUME: int = 0x15
CMD_CODE_MP3_REPEAT: int = 0x01
CMD_CODE_QUERY: int = 0x05

HEADER: int = 0x02
RESERVED: int = 0x00


class ProtocolError(ValueError):
    """Raised when a command/zone/data combination is invalid."""


@dataclass(frozen=True)
class CommandData:
    """Optional data payload for a command."""

    volume: Optional[str] = None
    input: Optional[str] = None
    party_source: Optional[str] = None


def checksum(frame_without_cksum: list[int]) -> int:
    """Return the HTD checksum: sum of bytes mod 256."""
    return sum(frame_without_cksum) % 256


def _build_frame(reserved: int, zone: int, cmd_code: int, data: int) -> list[int]:
    """Assemble ``0x02 <reserved> <zone> <cmd_code> <data> <checksum>``."""
    partial = [HEADER, reserved, zone, cmd_code, data]
    return partial + [checksum(partial)]


def query_zone_frame(zone: str) -> list[int]:
    """Frame that queries status. ``all`` -> query every zone (zone byte 0x00).

    e.g. query zone 1 volume status => 02 00 01 04 57 5E in the vendor docs; the
    all-zone query is 02 00 00 05 00 07.
    """
    z = ZONES.get(zone)
    if z is None:
        raise ProtocolError(f"Invalid zone: {zone!r}")
    return _build_frame(RESERVED, z, CMD_CODE_QUERY, 0x00)


def build_frames(
    command: str, zone: str, data: Optional[CommandData] = None
) -> list[list[int]]:
    """Return one or more RS232 frames for a logical command.

    Mirrors ``MediaPlayerActor.htdCommandToCmdDataList``. A command addressed to
    ``all`` zones (for non-power, non-party commands) expands to one frame per
    zone 1..6. Raises :class:`ProtocolError` on invalid input.
    """
    if zone not in ZONES:
        raise ProtocolError(f"Invalid zone: {zone!r}")
    if command not in HTD_COMMANDS:
        raise ProtocolError(f"Invalid command: {command!r}")

    data = data or CommandData()

    # --- validate data-bearing commands ---
    if command == "volume":
        if not data.volume or data.volume not in VOLUME_NOS:
            raise ProtocolError(f"Invalid volume: {data.volume!r}")
    elif command == "input":
        if not data.input or data.input not in INPUT_IDS:
            raise ProtocolError(f"Invalid input: {data.input!r}")
    elif command == "partyinput":
        if not data.party_source or data.party_source not in PARTY_INPUT_IDS:
            raise ProtocolError(f"Invalid party input: {data.party_source!r}")

    base_zone = ZONES[zone]
    data_val = HTD_COMMANDS[command]

    # MP3 transport/repeat commands are always addressed to zone 0.
    if command.startswith("mp3"):
        base_zone = 0x00

    # Determine (reserved_byte, cmd_code, data_byte) per command family.
    if command in ("poweron", "poweroff"):
        # All zones: 0x55/0x56. Single zone: 0x57/0x58 (data_val + 2).
        reserved = 0x00
        cmd_code = CMD_CODE_COMMON
        data_byte = data_val + (2 if base_zone > 0 else 0)
    elif command in ("mp3repeaton", "mp3repeatoff"):
        reserved = 0x00
        cmd_code = CMD_CODE_MP3_REPEAT
        data_byte = data_val
    elif command == "volume":
        reserved = 0x01
        cmd_code = CMD_CODE_VOLUME
        data_byte = VOLUME_NOS[data.volume]
    elif command == "input":
        reserved = 0x00
        cmd_code = CMD_CODE_COMMON
        data_byte = INPUT_IDS[data.input]
    elif command == "partyinput":
        reserved = 0x00
        cmd_code = CMD_CODE_COMMON
        data_byte = PARTY_INPUT_IDS[data.party_source]
    else:
        # mute/dnd/mp3 transport: plain common command carrying data_val.
        reserved = 0x00
        cmd_code = CMD_CODE_COMMON
        data_byte = data_val

    # Determine which zones to emit frames for.
    if command.startswith("power"):
        zone_ids = [base_zone]
    elif command == "partyinput":
        # Party input targets the source zone number itself.
        zone_ids = [int(data.party_source)]
    elif zone == "all":
        zone_ids = [ZONES[z] for z in ("1", "2", "3", "4", "5", "6")]
    else:
        zone_ids = [base_zone]

    frames = [
        _build_frame(reserved, zid, cmd_code, data_byte) for zid in sorted(zone_ids)
    ]
    return frames


def to_hex(frame: list[int]) -> str:
    """Human-readable hex string for logging/tests, e.g. '02 00 01 04 57 5E'."""
    return " ".join(f"{b & 0xFF:02X}" for b in frame)
