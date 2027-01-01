"""AWS Lambda for the Lync6 Alexa skill.

Maps Alexa intents to the controller's /api/voice/* endpoints. Deliberately thin
(no ASK SDK, stdlib only) -- all the real logic lives in the controller.

Lambda environment variables:
  LYNC6_API_BASE    e.g. https://xxxx.ngrok-free.app   (controller, reachable from AWS)
  LYNC6_VOICE_TOKEN shared secret; must equal the controller's LYNC6_VOICE_API_TOKEN

Handler: lambda_function.handler
"""

import json
import os
import urllib.request

API_BASE = os.environ.get("LYNC6_API_BASE", "").rstrip("/")
TOKEN = os.environ.get("LYNC6_VOICE_TOKEN", "")


def _call(path, body=None):
    data = json.dumps(body or {}).encode()
    headers = {"Content-Type": "application/json"}
    if TOKEN:
        headers["X-Voice-Token"] = TOKEN
    req = urllib.request.Request(API_BASE + path, data=data, method="POST", headers=headers)
    with urllib.request.urlopen(req, timeout=5) as r:
        return json.loads(r.read() or b"{}")


def _speak(text, end=True):
    return {
        "version": "1.0",
        "response": {
            "outputSpeech": {"type": "PlainText", "text": text},
            "shouldEndSession": end,
        },
    }


def _amount(slots):
    v = (slots.get("amount") or {}).get("value")
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def handler(event, context):
    req = event.get("request", {})
    rtype = req.get("type")

    if rtype == "LaunchRequest":
        return _speak("Music system ready. Say play and a folder name.", end=False)
    if rtype == "SessionEndedRequest":
        return _speak("", end=True)
    if rtype != "IntentRequest":
        return _speak("Sorry, I didn't catch that.")

    intent = req.get("intent", {})
    name = intent.get("name", "")
    slots = intent.get("slots", {}) or {}

    try:
        if name == "PlayFolderIntent":
            folder = ((slots.get("folder") or {}).get("value") or "").strip()
            if not folder:
                return _speak("Which folder should I play?", end=False)
            _call("/api/voice/play", {"folder": folder})
            return _speak("Playing %s." % folder)

        if name in ("AMAZON.PauseIntent", "AMAZON.StopIntent", "AMAZON.CancelIntent"):
            _call("/api/voice/pause")
            return _speak("Paused.")

        if name == "AMAZON.ResumeIntent":
            _call("/api/voice/resume")
            return _speak("Resuming.")

        if name == "VolumeUpIntent":
            amt = _amount(slots)
            body = {"direction": "up"}
            if amt:
                body["step"] = amt
            _call("/api/voice/volume", body)
            return _speak("Turned it up.")

        if name == "VolumeDownIntent":
            amt = _amount(slots)
            body = {"direction": "down"}
            if amt:
                body["step"] = amt
            _call("/api/voice/volume", body)
            return _speak("Turned it down.")

        if name == "TurnOffIntent":
            _call("/api/voice/off")
            return _speak("Turning everything off.")

        if name == "AMAZON.HelpIntent":
            return _speak(
                "Say play and a folder name, volume up or down, pause, or turn off.",
                end=False,
            )
    except Exception:  # noqa: BLE001
        return _speak("Sorry, I couldn't reach the music system.")

    return _speak("Sorry, I didn't understand that.")
