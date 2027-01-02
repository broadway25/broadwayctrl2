"""AWS Lambda for the Lync6 Alexa **Smart Home** skill.

This is the name-free path: "Alexa, turn on Devotional" / "Alexa, turn off Amp".
Unlike a custom skill, there is no invocation phrase -- each folder is registered
as a WeMo-style switch, and "turn on <name>" is owned by the smart-home framework
(so it is never hijacked by Amazon Music the way bare "play" is).

It speaks the Alexa Smart Home API v3 (directives/events), not the custom-skill
format. Deliberately thin (stdlib only) -- the controller does the real work.

Flow:
  Alexa Cloud --(directive)--> this Lambda --HTTPS--> Pi controller /api/voice/*

Discovery: GET /api/voice/folders on the Pi -> one SWITCH endpoint per folder,
plus one for the amp. Add a folder to LYNC6_VOICE_FOLDERS on the Pi, then say
"Alexa, discover devices" -- no Lambda change needed.

  folder switch ON  -> POST /api/voice/play?folder=<name>   (power on + restore + play)
  folder switch OFF -> POST /api/voice/pause
  amp switch    ON  -> POST /api/voice/on                    (power on + restore)
  amp switch    OFF -> POST /api/voice/off                   (zero zones, wait, cut mains)

Lambda environment variables:
  LYNC6_API_BASE    stable HTTPS URL of the controller (Cloudflare Tunnel / reverse proxy)
  LYNC6_VOICE_TOKEN shared secret; must equal the controller's LYNC6_VOICE_API_TOKEN

Handler: lambda_function.handler
Region:  must be us-east-1 (English) for an Alexa Smart Home skill.
"""

import base64
import json
import os
import time
import urllib.request
import uuid

API_BASE = os.environ.get("LYNC6_API_BASE", "").rstrip("/")
TOKEN = os.environ.get("LYNC6_VOICE_TOKEN", "")

FOLDER_PREFIX = "lync6-folder:"
AMP_ENDPOINT_ID = "lync6-amp"
MUSIC_ENDPOINT_ID = "lync6-music"  # on=resume, off=pause (no folder name needed)
MUSIC_DEVICE_NAME = "Music"


# --------------------------------------------------------------------------- #
# Controller HTTP helpers
# --------------------------------------------------------------------------- #

def _headers():
    # A real User-Agent + Accept so Cloudflare's Browser Integrity Check / Bot
    # Fight Mode doesn't 403 the request before it reaches the controller.
    h = {
        "Content-Type": "application/json",
        "Accept": "application/json",
        "User-Agent": "Lync6-Alexa/1.0",
    }
    if TOKEN:
        h["X-Voice-Token"] = TOKEN
    return h


def _get(path):
    req = urllib.request.Request(API_BASE + path, method="GET", headers=_headers())
    with urllib.request.urlopen(req, timeout=8) as r:
        return json.loads(r.read() or b"{}")


def _post(path, body=None):
    data = json.dumps(body or {}).encode()
    req = urllib.request.Request(
        API_BASE + path, data=data, method="POST", headers=_headers()
    )
    with urllib.request.urlopen(req, timeout=8) as r:
        return json.loads(r.read() or b"{}")


# --------------------------------------------------------------------------- #
# endpointId <-> folder name (endpointId has a restricted charset, folders don't)
# --------------------------------------------------------------------------- #

def _folder_endpoint_id(folder):
    enc = base64.urlsafe_b64encode(folder.encode()).decode().rstrip("=")
    return FOLDER_PREFIX + enc


def _folder_from_endpoint(endpoint_id, cookie):
    # Prefer the cookie (carries the exact folder name); fall back to decoding.
    if cookie and cookie.get("folder"):
        return cookie["folder"]
    if endpoint_id.startswith(FOLDER_PREFIX):
        enc = endpoint_id[len(FOLDER_PREFIX):]
        pad = "=" * (-len(enc) % 4)
        try:
            return base64.urlsafe_b64decode(enc + pad).decode()
        except Exception:  # noqa: BLE001
            return None
    return None


# --------------------------------------------------------------------------- #
# Event/response builders
# --------------------------------------------------------------------------- #

def _header(namespace, name, correlation_token=None):
    h = {
        "namespace": namespace,
        "name": name,
        "payloadVersion": "3",
        "messageId": str(uuid.uuid4()),
    }
    if correlation_token:
        h["correlationToken"] = correlation_token
    return h


def _switch_endpoint(endpoint_id, friendly_name, cookie):
    return {
        "endpointId": endpoint_id,
        "manufacturerName": "Lync6",
        "friendlyName": friendly_name,
        "description": "Lync6 whole-house audio",
        "displayCategories": ["SWITCH"],
        "cookie": cookie or {},
        "capabilities": [
            {"type": "AlexaInterface", "interface": "Alexa", "version": "3"},
            {
                "type": "AlexaInterface",
                "interface": "Alexa.PowerController",
                "version": "3",
                "properties": {
                    "supported": [{"name": "powerState"}],
                    "proactivelyReported": False,
                    "retrievable": False,
                },
            },
            {
                # Lets Alexa see the device as online (otherwise it shows the
                # "offline" triangle). We answer ReportState with connectivity OK.
                "type": "AlexaInterface",
                "interface": "Alexa.EndpointHealth",
                "version": "3",
                "properties": {
                    "supported": [{"name": "connectivity"}],
                    "proactivelyReported": False,
                    "retrievable": True,
                },
            },
        ],
    }


def _discover_response():
    endpoints = []
    try:
        data = _get("/api/voice/folders")
    except Exception as exc:  # noqa: BLE001
        print("discovery: /api/voice/folders failed: %r (API_BASE=%r)" % (exc, API_BASE))
        data = {"folders": [], "amp_device_name": "Amp"}

    for folder in data.get("folders", []):
        endpoints.append(
            _switch_endpoint(
                _folder_endpoint_id(folder), folder, {"folder": folder}
            )
        )
    amp_name = data.get("amp_device_name") or "Amp"
    endpoints.append(_switch_endpoint(AMP_ENDPOINT_ID, amp_name, {}))
    # Generic pause/resume without naming a folder: off=pause, on=resume.
    endpoints.append(_switch_endpoint(MUSIC_ENDPOINT_ID, MUSIC_DEVICE_NAME, {}))

    return {
        "event": {
            "header": _header("Alexa.Discovery", "Discover.Response"),
            "payload": {"endpoints": endpoints},
        }
    }


def _now():
    return time.strftime("%Y-%m-%dT%H:%M:%S.00Z", time.gmtime())


def _health_prop():
    return {
        "namespace": "Alexa.EndpointHealth",
        "name": "connectivity",
        "value": {"value": "OK"},
        "timeOfSample": _now(),
        "uncertaintyInMilliseconds": 0,
    }


def _power_response(endpoint_id, correlation_token, state):
    return {
        "event": {
            "header": _header("Alexa", "Response", correlation_token),
            "endpoint": {"endpointId": endpoint_id},
            "payload": {},
        },
        "context": {
            "properties": [
                {
                    "namespace": "Alexa.PowerController",
                    "name": "powerState",
                    "value": state,
                    "timeOfSample": _now(),
                    "uncertaintyInMilliseconds": 500,
                },
                _health_prop(),
            ]
        },
    }


def _state_report(endpoint_id, correlation_token):
    # Answers Alexa.ReportState (sent because EndpointHealth is retrievable) so
    # the device shows as online rather than offline.
    return {
        "event": {
            "header": _header("Alexa", "StateReport", correlation_token),
            "endpoint": {"endpointId": endpoint_id},
            "payload": {},
        },
        "context": {"properties": [_health_prop()]},
    }


def _error_response(endpoint_id, correlation_token, etype, message):
    return {
        "event": {
            "header": _header("Alexa", "ErrorResponse", correlation_token),
            "endpoint": {"endpointId": endpoint_id},
            "payload": {"type": etype, "message": message},
        }
    }


# --------------------------------------------------------------------------- #
# Handler
# --------------------------------------------------------------------------- #

def handler(event, context):
    directive = event.get("directive", {})
    header = directive.get("header", {})
    namespace = header.get("namespace")
    name = header.get("name")
    _ep = directive.get("endpoint", {}).get("endpointId", "")
    print("directive: %s/%s endpoint=%r" % (namespace, name, _ep))

    # Discovery
    if namespace == "Alexa.Discovery" and name == "Discover":
        return _discover_response()

    # Account-linking grant (sent once when the user links the skill).
    if namespace == "Alexa.Authorization" and name == "AcceptGrant":
        return {
            "event": {
                "header": _header("Alexa.Authorization", "AcceptGrant.Response"),
                "payload": {},
            }
        }

    # Power control
    if namespace == "Alexa.PowerController":
        endpoint = directive.get("endpoint", {})
        endpoint_id = endpoint.get("endpointId", "")
        cookie = endpoint.get("cookie", {}) or {}
        correlation_token = header.get("correlationToken")
        turn_on = name == "TurnOn"

        try:
            if endpoint_id == AMP_ENDPOINT_ID:
                _post("/api/voice/on" if turn_on else "/api/voice/off")
            elif endpoint_id == MUSIC_ENDPOINT_ID:
                _post("/api/voice/resume" if turn_on else "/api/voice/pause")
            else:
                folder = _folder_from_endpoint(endpoint_id, cookie)
                if not folder:
                    return _error_response(
                        endpoint_id, correlation_token,
                        "NO_SUCH_ENDPOINT", "Unknown folder",
                    )
                if turn_on:
                    # Folder in the JSON body (matches the PlayBody model);
                    # sending it only as a query param with an empty {} body
                    # makes FastAPI 422 on the missing body field.
                    _post("/api/voice/play", {"folder": folder})
                else:
                    _post("/api/voice/pause")
        except Exception as exc:  # noqa: BLE001
            return _error_response(
                endpoint_id, correlation_token,
                "ENDPOINT_UNREACHABLE", "Could not reach the music system: %s" % exc,
            )

        return _power_response(endpoint_id, correlation_token, "ON" if turn_on else "OFF")

    # ReportState -> StateReport (Alexa uses this to mark the device online).
    if namespace == "Alexa" and name == "ReportState":
        endpoint = directive.get("endpoint", {})
        return _state_report(
            endpoint.get("endpointId", ""),
            header.get("correlationToken"),
        )

    return _error_response(
        directive.get("endpoint", {}).get("endpointId", ""),
        header.get("correlationToken"),
        "INVALID_DIRECTIVE",
        "Unsupported directive %s/%s" % (namespace, name),
    )
