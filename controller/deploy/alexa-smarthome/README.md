# Lync6 — Alexa **Smart Home** skill (name-free voice control)

Say **"Alexa, turn on Devotional"** / **"Alexa, turn off Amp"** — no invocation
phrase, and it is never hijacked by Amazon Music (the "turn on *name*" pattern is
owned by the smart-home framework, unlike bare "play").

Each curated folder becomes a WeMo-style switch:

| Say | Happens |
|---|---|
| "Alexa, turn on **Devotional**" | amp powers on (restores zones) + plays the Devotional folder |
| "Alexa, turn off **Devotional**" | pauses playback |
| "Alexa, turn on **Amp**" | powers the amp on (restores zones), no playback |
| "Alexa, turn off **Amp**" | zeros all zones, waits, cuts mains (graceful) |

Folders are curated in the controller's `voice_folders` config (keep it to ~10–15).
Add one there, say "Alexa, discover devices", and it appears — no Lambda change.

```
"Alexa, turn on Devotional"
  -> Alexa Cloud  (matches registered device "Devotional")
  -> AWS Lambda  lync6-alexa-smarthome   (Smart Home API v3)
  -> HTTPS  https://lync6.kongu.org  (Cloudflare Tunnel -> Pi, no port-forward)
  -> controller  POST /api/voice/play?folder=Devotional
```

---

## Prerequisites

- Controller running on the Pi on port 8000, with **`LYNC6_VOICE_API_TOKEN` set**
  in `/home/pi/lync6/controller/.env` (required — you're exposing it to the
  internet). The same value goes in the Lambda as `LYNC6_VOICE_TOKEN`.
- `voice_folders` set to the folders you want by voice (config.py default:
  `["Devotional", "Tamil"]`; override with `LYNC6_VOICE_FOLDERS` JSON in `.env`).
- AWS CLI configured for your personal account (profile `VENKAT`, us-east-1).
- The domain **kongu.org**, which we'll put on Cloudflare.

---

## Part A — Permanent HTTPS URL via Cloudflare Tunnel

### A1. Put kongu.org on Cloudflare (one time)
1. Create a free account at https://dash.cloudflare.com and **Add a site → `kongu.org`** (Free plan).
2. Cloudflare scans and imports your existing DNS records. **Verify them** — if
   kongu.org serves a website or email, confirm the `A`/`CNAME`/**`MX`** records
   were imported correctly *before* the next step.
3. At your **registrar**, change kongu.org's nameservers to the two Cloudflare
   gives you. Propagation is usually minutes to a couple of hours; Cloudflare
   emails you when the zone is Active.

### A2. Authorize + create the tunnel on the Pi
```bash
# On the Pi:
cd /home/pi/lync6/controller

# Authorize cloudflared for kongu.org (opens a browser link — pick kongu.org):
cloudflared tunnel login        # if cloudflared isn't installed yet, run setup.sh
                                #  once first; it installs it then tells you to log in.

# Create the tunnel, route lync6.kongu.org to it, write config, install the service:
./deploy/smarthome-tunnel/setup.sh lync6.kongu.org
```
`setup.sh` is idempotent — it installs `cloudflared` if missing, creates the
`lync6` tunnel, points `lync6.kongu.org` at it, writes `~/.cloudflared/config.yml`,
and installs/starts `lync6-tunnel.service`.

### A3. Verify (from anywhere, even off your LAN / phone on cellular)
```bash
curl -s https://lync6.kongu.org/api/system/version
# Auth'd endpoint check:
curl -s -H "X-Voice-Token: <your token>" https://lync6.kongu.org/api/voice/folders
# -> {"folders":["Devotional","Tamil"],"amp_device_name":"Amp"}
```
If those work, the public URL is live. **`LYNC6_API_BASE` = `https://lync6.kongu.org`.**

---

## Part B — "Login with Amazon" security profile (for account linking)

Smart Home skills **require** account linking. We use Login with Amazon (LWA) as
the OAuth provider so you don't have to run your own OAuth server.

1. Go to https://developer.amazon.com/settings/console/securityprofile (Login with Amazon).
2. **Create a new Security Profile**:
   - Name: `Lync6`  ·  Description: `Lync6 audio`  ·  Consent Privacy URL: any valid URL (e.g. `https://kongu.org`).
3. Open the profile → **Web Settings** → note the **Client ID** and **Client Secret**.
   (You'll paste *Allowed Return URLs* here in Part C4, after the skill gives them to you.)

---

## Part C — Create the Smart Home skill

1. https://developer.amazon.com/alexa/console/ask → **Create Skill**.
2. Name `Lync6`; **Model = Smart Home**; hosting = *Provision your own*. Create.
3. On the skill's build page, copy the **Skill ID** (`amzn1.ask.skill.…`) — you need it in Part D.
4. **Account Linking** (left nav):
   - Auth Code Grant.
   - **Authorization URI:** `https://www.amazon.com/ap/oa`
   - **Access Token URI:** `https://api.amazon.com/auth/o2/token`
   - **Client ID / Client Secret:** from the LWA profile (Part B3).
   - **Authentication Scheme:** HTTP Basic (Recommended).
   - **Scope:** add **`profile:user_id`** (type it, don't paste). Note: plain
     `profile` is often rejected by LWA at link time with
     `errorMsg=lwa-invalid-parameter-bad-scope` (400) — `profile:user_id` works.
   - Save. Alexa now shows **Redirect URLs** (3 of them). Copy all three.
   - Back in the **LWA Security Profile → Web Settings → Allowed Return URLs**,
     paste all three redirect URLs. Save.
5. Leave the **Default endpoint** (Lambda ARN) blank for now — set it in Part D5.

---

## Part D — Deploy the Lambda (us-east-1)

Separate function from the custom-skill `lync6-alexa`, so both can coexist.

```bash
cd /path/to/lync6/controller/deploy/alexa-smarthome
zip -j function.zip lambda_function.py

# Create the function (reuse the existing role):
aws lambda create-function --profile VENKAT --region us-east-1 \
  --function-name lync6-alexa-smarthome \
  --runtime python3.12 --handler lambda_function.handler \
  --role arn:aws:iam::659551386596:role/lync6-alexa-role \
  --timeout 15 --zip-file fileb://function.zip

# Environment (your real token + the tunnel URL):
aws lambda update-function-configuration --profile VENKAT --region us-east-1 \
  --function-name lync6-alexa-smarthome \
  --environment "Variables={LYNC6_API_BASE=https://lync6.kongu.org,LYNC6_VOICE_TOKEN=<your token>}"

# Let the Smart Home skill invoke it (scope to YOUR skill id from Part C3):
aws lambda add-permission --profile VENKAT --region us-east-1 \
  --function-name lync6-alexa-smarthome \
  --statement-id alexa-smarthome \
  --action lambda:InvokeFunction \
  --principal alexa-connectedhome.amazon.com \
  --event-source-token amzn1.ask.skill.XXXXXXXX-XXXX-XXXX-XXXX-XXXXXXXXXXXX
```
Grab the function ARN:
```bash
aws lambda get-function --profile VENKAT --region us-east-1 \
  --function-name lync6-alexa-smarthome --query 'Configuration.FunctionArn' --output text
```
Then in the skill's **Smart Home → Default endpoint**, paste that ARN (the
**Americas / North America** slot) and **Save**.

**To update the Lambda code later:**
```bash
zip -j function.zip lambda_function.py
aws lambda update-function-code --profile VENKAT --region us-east-1 \
  --function-name lync6-alexa-smarthome --zip-file fileb://function.zip
```

---

## Part E — Link + discover + test

1. Open the **Alexa app** (phone) → **More → Skills & Games → Your Skills → Dev**
   → **Lync6** → **Enable / Settings → Link Account** → sign in with your Amazon
   account. You should see "Successfully linked."
2. The app will prompt **Discover Devices** (or say **"Alexa, discover devices"**).
   After ~20 s you should see **Devotional**, **Tamil**, and **Amp**.
3. Test:
   - "Alexa, **turn on Devotional**" → plays on the Pi (not Amazon Music!).
   - "Alexa, **turn off Devotional**" → pauses.
   - "Alexa, **turn on Amp**" / "**turn off Amp**".

---

## Adding / removing voice folders

1. On the Pi, edit `voice_folders` — either in `.env`:
   ```
   LYNC6_VOICE_FOLDERS=["Devotional","Tamil","Bhajans","Classical"]
   ```
   (or the default list in `app/config.py`), then restart the controller
   (or use the app's **Update & Restart**).
2. Say **"Alexa, discover devices"**. New folders appear; removed ones drop off
   (you may need to delete stale devices in the Alexa app).

No Lambda change is ever needed — it reads `/api/voice/folders` live at discovery.

---

## Troubleshooting

- **"turn on Devotional" still plays Amazon Music** → the device isn't registered.
  Confirm the skill is **enabled + account linked**, and that discovery actually
  added "Devotional" (Alexa app → Devices). Re-run discovery.
- **Discovery finds nothing** → check the Lambda ran: CloudWatch logs for
  `lync6-alexa-smarthome`. A `Discover` with an empty endpoints list means the
  Lambda couldn't reach `/api/voice/folders` — test the curl in A3, check
  `LYNC6_API_BASE` and the token.
- **Device found but "doesn't respond"** → Lambda reached Alexa but couldn't reach
  the Pi. Check `lync6-tunnel.service` is active, and the A3 curl works.
- **401 from the controller** → `LYNC6_VOICE_TOKEN` (Lambda) ≠ `LYNC6_VOICE_API_TOKEN` (Pi `.env`).
- **403 from Cloudflare (not the controller)** → Browser Integrity Check / Bot Fight
  Mode blocking the Lambda's client. The Lambda already sends a real `User-Agent`;
  if it recurs, relax those under Cloudflare → Security for `lync6.kongu.org`.
- **Account linking fails with `lwa-invalid-parameter-bad-scope` (400)** → the
  Account Linking **Scope** is wrong. Use **`profile:user_id`** (typed, not pasted);
  plain `profile` is frequently rejected.
- **Tunnel down** → `sudo systemctl status lync6-tunnel` ; `journalctl -u lync6-tunnel -f`.

## Security notes
- The controller is now reachable on the public internet at `https://lync6.kongu.org`.
  `LYNC6_VOICE_API_TOKEN` **must** be set — it gates every `/api/voice/*` action.
- Cloudflare terminates TLS and proxies; no inbound ports are open on your router.
- The token is a secret: it lives in the Pi `.env` and the Lambda env only — never commit it.
