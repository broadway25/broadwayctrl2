"""Parse HTD Lync status feedback frames into ZoneState objects.

The Lync answers a Query-Status (0x05) command with a stream of fixed-length
per-zone records. The record is framed by a 0x02 sync byte and carries the
zone's power/source/volume/mute/DND state.

LAYOUT VALIDATED against the live unit (RASP-SER01, 2026-12-30) by diffing
zone-1 records across driven state changes. A full status reply is a 14-byte
header record (cmd 0x06, bytes[5..6]=0x3F 0x3F = zones 1..6 present) followed by
one 14-byte record per zone. Per-zone record layout, confirmed:

    idx 0  0x02 sync          idx 7  on-indicator (0x0C when on, 0x00 off)
    idx 1  0x00               idx 8  source (0-indexed: input = idx8 + 1)
    idx 2  zone (1..6)        idx 9  volume (0xC4 curve: level = raw - 196)
    idx 3  0x05 cmd           idx 10 treble/bass/balance region (unused)
    idx 4  state bits:        idx 11       "
       bit0 power             idx 12       "
       bit1 mute              idx 13 checksum (sum mod 256)
       bit2 DND
"""

from __future__ import annotations

from typing import Iterable

from ..state.models import ZoneState
from . import protocol

# --- Tunable layout constants (per-zone record) ------------------------------
RECORD_LENGTH = 14  # bytes per zone status record
SYNC_BYTE = protocol.HEADER  # 0x02

OFF_ZONE = 2  # zone number (1..6)
OFF_STATE = 4  # bit-packed state byte
OFF_SOURCE = 8  # source/input number
OFF_VOLUME = 9  # volume
OFF_CHECKSUM = RECORD_LENGTH - 1  # last byte

# Bit masks within the OFF_STATE byte (hardware-validated).
MASK_POWER = 0b00000001  # bit0
MASK_MUTE = 0b00000010   # bit1
MASK_DND = 0b00000100    # bit2

# Source byte idx8 is 0-indexed on this unit: input number = raw + 1.
SOURCE_IS_ZERO_INDEXED = True
# Volume byte idx9 uses the 0xC4 control curve, not a direct 0..60 value.
VOLUME_IS_DIRECT = False


def _decode_volume(raw: int) -> int:
    """Decode the volume byte to the 0..60 user scale."""
    if VOLUME_IS_DIRECT:
        return max(0, min(60, raw))
    # Inverse of the command curve (1 -> 0xC5 ... 59 -> 0xFF, 60 -> 0x00).
    if raw == 0x00:
        return 60
    return max(0, min(60, raw - 196))


def encode_volume(level: int) -> int:
    """Inverse of _decode_volume: user level 0..60 -> raw byte on the 0xC4 curve."""
    level = max(0, min(60, level))
    return 0x00 if level >= 60 else 196 + level


def _decode_source(raw: int) -> str:
    return str(raw + 1) if SOURCE_IS_ZERO_INDEXED else str(raw)


def parse_record(record: list[int], zone_names: dict[str, str] | None = None) -> ZoneState | None:
    """Parse one RECORD_LENGTH-byte record. Returns None if the checksum fails."""
    if len(record) < RECORD_LENGTH:
        return None
    body = record[:OFF_CHECKSUM]
    if protocol.checksum(body) != (record[OFF_CHECKSUM] & 0xFF):
        return None

    zone_id = str(record[OFF_ZONE] & 0xFF)
    if zone_id not in protocol.ZONES or zone_id == "all":
        return None

    state = record[OFF_STATE] & 0xFF
    names = zone_names or {}
    return ZoneState(
        zone_id=zone_id,
        name=names.get(zone_id, ""),
        power=bool(state & MASK_POWER),
        mute=bool(state & MASK_MUTE),
        dnd=bool(state & MASK_DND),
        source=_decode_source(record[OFF_SOURCE] & 0xFF),
        volume=_decode_volume(record[OFF_VOLUME] & 0xFF),
    )


def parse_stream(
    data: bytes | Iterable[int], zone_names: dict[str, str] | None = None
) -> list[ZoneState]:
    """Scan a raw byte stream for zone records, returning all that parse cleanly.

    Tolerant: skips bytes until a plausible RECORD_LENGTH window validates.
    """
    buf = list(data)
    out: dict[str, ZoneState] = {}
    i = 0
    while i <= len(buf) - RECORD_LENGTH:
        if buf[i] != SYNC_BYTE:
            i += 1
            continue
        window = buf[i : i + RECORD_LENGTH]
        zs = parse_record(window, zone_names)
        if zs is not None:
            out[zs.zone_id] = zs  # later records win
            i += RECORD_LENGTH
        else:
            i += 1
    return list(out.values())
