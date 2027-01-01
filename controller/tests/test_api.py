"""End-to-end API smoke test against the mock serial transport (no hardware)."""

import os

import pytest

os.environ["LYNC6_SERIAL_MOCK"] = "true"
os.environ["LYNC6_DB_PATH"] = ":memory:"
os.environ["LYNC6_POLL_INTERVAL"] = "3600"  # keep the poll loop out of the way
os.environ["LYNC6_KASA_HOST"] = ""  # no Kasa in tests (voice play/off skip mains)
os.environ["LYNC6_VOICE_OFF_DELAY_SECONDS"] = "0"  # don't linger on the off timer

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


# --- Voice (Alexa) intents --------------------------------------------------


async def test_voice_volume_up_down_active_zones_only(client):
    # Zone 1 ON @ 20, zone 2 OFF @ 20.
    await client.put("/api/zones/1/power", json={"on": True})
    await client.put("/api/zones/1/volume", json={"volume": 20})
    await client.put("/api/zones/2/power", json={"on": False})

    r = await client.post("/api/voice/volume", json={"direction": "up", "step": 1})
    assert r.status_code == 200
    zones = (await client.get("/api/state")).json()["zones"]
    assert zones["1"]["volume"] == 21          # active zone nudged up
    assert zones["2"]["power"] is False        # inactive zone untouched

    r = await client.post("/api/voice/volume", json={"direction": "down", "step": 1})
    assert r.status_code == 200
    assert (await client.get("/api/state")).json()["zones"]["1"]["volume"] == 20


async def test_voice_volume_clamps_and_validates(client):
    await client.put("/api/zones/1/power", json={"on": True})
    await client.put("/api/zones/1/volume", json={"volume": 59})
    r = await client.post("/api/voice/volume", json={"direction": "up", "step": 5})
    assert r.status_code == 200
    assert (await client.get("/api/state")).json()["zones"]["1"]["volume"] == 60  # clamped

    r = await client.post("/api/voice/volume", json={"direction": "sideways"})
    assert r.status_code == 400


async def test_voice_play_and_off_respond_immediately(client):
    r = await client.post("/api/voice/play", json={"folder": "Jazz"})
    assert r.status_code == 200
    assert r.json()["action"] == "play" and r.json()["folder"] == "Jazz"

    r = await client.post("/api/voice/off")
    assert r.status_code == 200
    assert r.json()["action"] == "off"
    assert "power_off_in_seconds" in r.json()


def test_volume_zero_is_valid_protocol_level():
    from app.htd import protocol

    assert protocol.VOLUME_NOS["0"] == 0xC4
    frames = protocol.build_frames("volume", "1", protocol.CommandData(volume="0"))
    assert frames  # builds without raising


async def test_voice_on_responds_immediately(client):
    r = await client.post("/api/voice/on")
    assert r.status_code == 200
    assert r.json()["action"] == "on"


async def test_voice_folders_lists_curated_devices(client):
    r = await client.get("/api/voice/folders")
    assert r.status_code == 200
    body = r.json()
    assert body["folders"] == ["Devotional", "Tamil"]  # config default
    assert body["amp_device_name"] == "Amp"
