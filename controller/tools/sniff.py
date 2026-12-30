#!/usr/bin/env python3
"""Capture raw HTD feedback to validate the 0x05 status byte layout (plan open item).

Run this on the Pi with the amp connected. It sends a Query-All-Status frame,
dumps the raw reply as hex, and shows how the current feedback constants parse
it. Toggle power/volume on a keypad between runs and diff the output to confirm
which bytes/bits carry power, source, volume, mute, and DND -- then update the
constants at the top of app/htd/feedback.py.

    python -m tools.sniff --port /dev/ttyUSB0 --baud 38400
"""

from __future__ import annotations

import argparse
import asyncio

from app.htd import feedback, protocol


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", default="/dev/ttyUSB0")
    ap.add_argument("--baud", type=int, default=38400)
    args = ap.parse_args()

    import serial_asyncio

    reader, writer = await serial_asyncio.open_serial_connection(
        url=args.port, baudrate=args.baud
    )
    frame = protocol.query_zone_frame("all")
    print("TX:", protocol.to_hex(frame))
    writer.write(bytes(frame) + b"\r")
    await writer.drain()

    await asyncio.sleep(0.5)
    try:
        data = await asyncio.wait_for(reader.read(1024), timeout=2.0)
    except asyncio.TimeoutError:
        data = b""

    print(f"RX ({len(data)} bytes):")
    print(" ".join(f"{b:02X}" for b in data))
    print(f"\nRecord length assumed: {feedback.RECORD_LENGTH}")
    print("Parsed with current constants:")
    for zs in feedback.parse_stream(data):
        print(" ", zs.model_dump(exclude={"updated_at"}))
    writer.close()


if __name__ == "__main__":
    asyncio.run(main())
