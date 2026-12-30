"""Regression tests for PySerialTransport.read_available.

The amp answers a query-all with a 98-byte status dump streamed back-to-back.
asyncio's StreamReader.read() returns the instant *any* byte is buffered, so a
naive single read grabs only the first fragment (often just the header record,
which the parser skips -> empty state). read_available must accumulate bytes
until an inter-byte idle gap so the whole reply is returned.
"""

from __future__ import annotations

import asyncio

from app.htd.controller import PySerialTransport


async def _feed_fragmented(reader: asyncio.StreamReader, data: bytes, step: int) -> None:
    for i in range(0, len(data), step):
        reader.feed_data(data[i : i + step])
        await asyncio.sleep(0.005)  # well under the 60 ms idle threshold


async def test_read_available_accumulates_fragmented_reply() -> None:
    t = PySerialTransport("mock", 38400)
    reader = asyncio.StreamReader()
    t._reader = reader  # type: ignore[attr-defined]

    full = bytes(i & 0xFF for i in range(98))  # realistic 98-byte dump length
    feeder = asyncio.create_task(_feed_fragmented(reader, full, step=7))
    got = await t.read_available(wait=0.3)
    await feeder

    assert got == full, f"expected whole 98-byte reply, got {len(got)} bytes"


async def test_read_available_times_out_empty_when_silent() -> None:
    t = PySerialTransport("mock", 38400)
    t._reader = asyncio.StreamReader()  # type: ignore[attr-defined]
    got = await t.read_available(wait=0.05)
    assert got == b""
