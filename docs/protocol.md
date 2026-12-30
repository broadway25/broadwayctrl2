# HTD Lync 6 RS232 protocol

Ported to `controller/app/htd/protocol.py` from the proven Scala implementation
(`broadway25/broadwayctrl` → `MediaPlayerActor.scala`) and cross-checked against
the published **Lync V2 Serial Protocol** doc (shipped in the `htd-lync` npm
package: `Lync_V2_Serial_Protocol.pdf`, `HTD LYNC Feedback and Queries.pdf`).

## Frame format

```
0x02 0x00 <zone> <cmdCode> <data> <checksum>
```

| Byte | Meaning                                                        |
|------|---------------------------------------------------------------|
| 0    | `0x02` header (constant)                                       |
| 1    | reserved — `0x00`, except volume uses `0x01`                   |
| 2    | zone: `0x00` all, `0x01`–`0x06` zones 1–6                      |
| 3    | command code: `0x04` common, `0x15` volume, `0x01` mp3 repeat, `0x05` query |
| 4    | data byte (see maps below)                                    |
| 5    | checksum = `sum(bytes 0..4) mod 256`                          |

Each frame is followed by a carriage return (`\r`) on the wire.

## Command / data maps

- **Zones:** `all`→0x00, `1`→0x01 … `6`→0x06
- **Inputs (source):** input `1`→0x10 … `12`→0x1B
- **Party inputs:** `1`→0x36 …
- **Volume curve (user 1–60):** `1`→0xC5 … `59`→0xFF, `60`→0x00
- **Common data bytes:** poweron 0x55 / poweroff 0x56 (per-zone adds 2 → 0x57/0x58),
  muteon 0x1E / muteoff 0x1F, dndon 0x59 / dndoff 0x5A,
  mp3 play 0x0B / stop 0x0D / forward 0x0A / back 0x0C, input 0x32, partyinput 0x33

### Worked examples (verified in `tests/test_protocol.py`)

| Action                  | Frame (hex)            |
|-------------------------|------------------------|
| Query all zones         | `02 00 00 05 00 07`    |
| Power on, all zones     | `02 00 00 04 55 5B`    |
| Power on, zone 1        | `02 00 01 04 57 5E`    |
| Volume zone 2 → 20      | `02 01 02 15 D8 F2`    |
| Volume zone 1 → 59      | `02 01 01 15 FF 18`    |
| Input zone 3 → input 5  | `02 00 03 04 14 1D`    |

A command addressed to `all` (except power/party) expands to one frame per zone.
MP3 transport commands are always addressed to zone 0.

## Feedback (0x05 query response)

The amp replies with one fixed-length record per zone carrying power / source /
volume / mute / DND. The parser (`controller/app/htd/feedback.py`) sync-scans on
`0x02` and validates each record's checksum.

> ⚠️ **Open item:** the exact per-byte layout varies by firmware. The offsets and
> bit masks are isolated as constants at the top of `feedback.py`. Capture the
> real response on your unit with `python -m tools.sniff --port /dev/ttyUSB0` and
> adjust those constants; the parser logic does not change.
