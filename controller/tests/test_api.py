"""End-to-end API smoke test against the mock serial transport (no hardware)."""

import os

import pytest

os.environ["LYNC6_SERIAL_MOCK"] = "true"
os.environ["LYNC6_DB_PATH"] = ":memory:"
os.environ["LYNC6_POLL_INTERVAL"] = "3600"  # keep the poll loop out of the way

from httpx import ASGITransport, AsyncClient  # noqa: E402

from app.main import app  # noqa: E402


@pytest.fixture
async def client():
    transport = ASGITransport(app=app)
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=transport, base_url="http://test") as c:
            yield c


async def test_health(client):
    r = await client.get("/health")
    assert r.status_code == 200


async def test_state_and_zone_commands(client):
    r = await client.get("/api/state")
    assert r.status_code == 200
    assert set(r.json()["zones"].keys()) == {"1", "2", "3", "4", "5", "6"}

    # Power on zone 1, then confirm feedback reflects it.
    r = await client.put("/api/zones/1/power", json={"on": True})
    assert r.status_code == 200
    r = await client.get("/api/state")
    assert r.json()["zones"]["1"]["power"] is True

    # Set source + volume.
    r = await client.put("/api/zones/1/source", json={"source": "7"})
    assert r.status_code == 200
    r = await client.put("/api/zones/1/volume", json={"volume": 25})
    assert r.status_code == 200
    z1 = (await client.get("/api/state")).json()["zones"]["1"]
    assert z1["source"] == "7"
    assert z1["volume"] == 25


async def test_invalid_zone_404(client):
    r = await client.put("/api/zones/9/power", json={"on": True})
    assert r.status_code == 404


async def test_invalid_volume_400(client):
    r = await client.put("/api/zones/1/volume", json={"volume": 99})
    assert r.status_code == 400


async def test_scene_roundtrip(client):
    scene = {
        "name": "Evening",
        "mute_while_applying": True,
        "zones": [{"zone_id": "1", "power": True, "source": "7", "volume": 18}],
        "mp3_play": False,
    }
    r = await client.post("/api/scenes", json=scene)
    assert r.status_code == 200
    sid = r.json()["id"]

    r = await client.get("/api/scenes")
    assert any(s["id"] == sid for s in r.json())

    r = await client.post(f"/api/scenes/{sid}/apply")
    assert r.status_code == 200
    assert r.json()["status"] == "applied"


async def test_config_names(client):
    r = await client.get("/api/config")
    assert r.json()["zones"]["1"] == "Living"
