"""Protocol tests: generated frames must match known-good values derived from
the proven Scala implementation and the vendor serial-protocol doc.
"""

import pytest

from app.htd import protocol
from app.htd.protocol import CommandData, ProtocolError


def hexes(frames):
    return [protocol.to_hex(f) for f in frames]


def test_query_all_matches_vendor_doc():
    # Vendor doc: all-zone status query = 02 00 00 05 00 07
    assert protocol.to_hex(protocol.query_zone_frame("all")) == "02 00 00 05 00 07"


def test_power_on_all():
    assert hexes(protocol.build_frames("poweron", "all")) == ["02 00 00 04 55 5B"]


def test_power_off_all():
    assert hexes(protocol.build_frames("poweroff", "all")) == ["02 00 00 04 56 5C"]


def test_power_on_single_zone_adds_two():
    # Single zone power-on uses 0x57 (0x55 + 2).
    assert hexes(protocol.build_frames("poweron", "1")) == ["02 00 01 04 57 5E"]


def test_volume_zone2_level20():
    # 0x15 volume cmd, reserved 0x01, data 0xD8 (196 + 20).
    frames = protocol.build_frames("volume", "2", CommandData(volume="20"))
    assert hexes(frames) == ["02 01 02 15 D8 F2"]


def test_volume_checksum_rounds_over_255():
    # Level 59 -> 0xFF; sum 280 -> mod 256 = 0x18.
    frames = protocol.build_frames("volume", "1", CommandData(volume="59"))
    assert hexes(frames) == ["02 01 01 15 FF 18"]


def test_input_zone3_input5():
    frames = protocol.build_frames("input", "3", CommandData(input="5"))
    assert hexes(frames) == ["02 00 03 04 14 1D"]


def test_volume_all_expands_to_six_zones():
    frames = protocol.build_frames("volume", "all", CommandData(volume="20"))
    zone_bytes = [f[2] for f in frames]
    assert zone_bytes == [1, 2, 3, 4, 5, 6]
    assert len(frames) == 6


def test_mp3_forced_to_zone_zero():
    frames = protocol.build_frames("mp3play", "3")
    assert frames[0][2] == 0x00  # zone byte forced to 0


def test_invalid_command_raises():
    with pytest.raises(ProtocolError):
        protocol.build_frames("bogus", "1")


def test_invalid_zone_raises():
    with pytest.raises(ProtocolError):
        protocol.build_frames("poweron", "9")


def test_invalid_volume_raises():
    with pytest.raises(ProtocolError):
        protocol.build_frames("volume", "1", CommandData(volume="99"))


def test_volume_curve_bounds():
    assert protocol.VOLUME_NOS["1"] == 0xC5
    assert protocol.VOLUME_NOS["59"] == 0xFF
    assert protocol.VOLUME_NOS["60"] == 0x00


def test_input_map_bounds():
    assert protocol.INPUT_IDS["1"] == 0x10
    assert protocol.INPUT_IDS["12"] == 0x1B
