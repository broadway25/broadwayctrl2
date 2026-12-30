"""Feedback parser round-trip against the mock transport's synthetic frames."""

from app.htd import feedback
from app.htd.feedback import (
    RECORD_LENGTH, OFF_ZONE, OFF_STATE, OFF_SOURCE, OFF_VOLUME,
    MASK_POWER, MASK_MUTE, SYNC_BYTE, encode_volume,
)
from app.htd import protocol


def _record(zone, power, mute, source_zero_indexed, volume):
    rec = [0] * RECORD_LENGTH
    rec[0] = SYNC_BYTE
    rec[OFF_ZONE] = zone
    state = 0
    if power:
        state |= MASK_POWER
    if mute:
        state |= MASK_MUTE
    rec[OFF_STATE] = state
    rec[OFF_SOURCE] = source_zero_indexed
    rec[OFF_VOLUME] = encode_volume(volume)
    rec[RECORD_LENGTH - 1] = protocol.checksum(rec[: RECORD_LENGTH - 1])
    return rec


# --- Real captures from the live unit (RASP-SER01, 2026-12-30) ---------------
# Full 98-byte query replies: 14-byte header + 6 zone records. Used as a
# regression guard that the parser matches the actual hardware.
def _hex(s):
    return bytes(int(b, 16) for b in s.split())


REAL_C_Z1_VOL50_MUTE = _hex(
    "02 00 00 06 00 3F 3F 00 00 00 00 00 00 86 "
    "02 00 01 05 03 00 00 0C 06 F6 00 08 00 1B "
    "02 00 02 05 00 00 00 00 06 FA 00 04 00 0D "
    "02 00 03 05 00 00 00 00 06 EF 00 00 00 FF "
    "02 00 04 05 00 00 00 00 06 00 06 08 00 1F "
    "02 00 05 05 00 00 00 00 06 F6 00 00 00 08 "
    "02 00 06 05 00 00 00 00 06 00 00 00 00 13"
)
REAL_DND_ON = _hex(
    "02 00 00 06 00 3F 3F 00 00 00 00 00 00 86 "
    "02 00 01 05 07 00 00 0C 0B F6 00 08 00 24 "
    "02 00 02 05 00 00 00 00 06 FA 00 04 00 0D "
    "02 00 03 05 00 00 00 00 06 EF 00 00 00 FF "
    "02 00 04 05 00 00 00 00 06 00 06 08 00 1F "
    "02 00 05 05 00 00 00 00 06 F6 00 00 00 08 "
    "02 00 06 05 00 00 00 00 06 00 00 00 00 13"
)


def test_real_capture_zone1_on_vol50_muted():
    zones = {z.zone_id: z for z in feedback.parse_stream(REAL_C_Z1_VOL50_MUTE)}
    assert set(zones) == {"1", "2", "3", "4", "5", "6"}  # header record skipped
    z1 = zones["1"]
    assert z1.power is True
    assert z1.mute is True
    assert z1.dnd is False
    assert z1.source == "7"   # idx8 = 0x06 -> input 7
    assert z1.volume == 50    # idx9 = 0xF6 -> 246 - 196


def test_real_capture_dnd_bit():
    z1 = {z.zone_id: z for z in feedback.parse_stream(REAL_DND_ON)}["1"]
    assert z1.dnd is True      # idx4 bit2
    assert z1.power is True and z1.mute is True


def test_real_capture_source_sweep():
    # idx8 0-indexed: input1->0x00, input2->0x01, input12->0x0B
    assert feedback._decode_source(0x00) == "1"
    assert feedback._decode_source(0x01) == "2"
    assert feedback._decode_source(0x0B) == "12"


def test_parse_single_record():
    rec = _record(zone=1, power=True, mute=False, source_zero_indexed=4, volume=20)
    zs = feedback.parse_record(rec, {"1": "Living"})
    assert zs is not None
    assert zs.zone_id == "1"
    assert zs.name == "Living"
    assert zs.power is True
    assert zs.source == "5"  # 0-indexed 4 -> input 5
    assert zs.volume == 20


def test_bad_checksum_rejected():
    rec = _record(zone=1, power=True, mute=False, source_zero_indexed=0, volume=10)
    rec[-1] ^= 0xFF  # corrupt checksum
    assert feedback.parse_record(rec) is None


def test_parse_stream_multiple_zones():
    stream = []
    for z in range(1, 7):
        stream += _record(zone=z, power=(z % 2 == 0), mute=False,
                           source_zero_indexed=0, volume=z * 5)
    states = feedback.parse_stream(bytes(stream))
    assert len(states) == 6
    by_zone = {s.zone_id: s for s in states}
    assert by_zone["2"].power is True
    assert by_zone["3"].power is False
    assert by_zone["6"].volume == 30
