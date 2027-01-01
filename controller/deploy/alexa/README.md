# Alexa skill — Lync6 voice control

A custom Alexa skill whose intents map to the controller's `/api/voice/*`
endpoints. The controller does all the work; the Lambda (`lambda_function.py`)
just forwards.

## Voice commands
| Say (after the invocation name) | Does |
|---|---|
| "play **Jazz**" | Powers the amp on if off (**restoring each zone's saved power/volume**), then plays the `Jazz` folder |
| "pause" / "stop" | Pauses playback |
| "resume" / "continue" | Continues from where you paused (does **not** restart the folder) |
| "volume up" / "louder" (opt. "by 3") | Nudges **every active zone** up 1 (or N) points |
| "volume down" / "quieter" | Nudges every active zone down |
| "turn off" / "shut down" | Drops **every** zone to volume 0, waits `voice_off_delay_seconds` (default 60s), then cuts Kasa mains |

Invocation name is **"music system"**, so: *"Alexa, ask music system to play Jazz"*,
*"Alexa, tell music system to turn off"*. (A custom skill always needs its
invocation name; for shorter phrases, create Alexa **Routines** that trigger these.)

## The endpoints it calls (controller side, already built)
- `POST /api/voice/play   {folder}`
- `POST /api/voice/pause`
- `POST /api/voice/resume`
- `POST /api/voice/volume {direction:"up"|"down", step?}`
- `POST /api/voice/off`

## Prerequisites
1. **Reachability.** Alexa runs in AWS, so the controller API must be reachable
   from the internet. Expose it with your ngrok tunnel (or any HTTPS tunnel/reverse
   proxy) and note the base URL, e.g. `https://xxxx.ngrok-free.app`.
2. **Auth.** Set a shared secret on the controller so only your skill can call it:
   put `LYNC6_VOICE_API_TOKEN=<random-secret>` in the controller's environment
   (systemd unit or `.env`) and restart. Use the SAME value as the Lambda's
   `LYNC6_VOICE_TOKEN`. (Without a token the voice endpoints are open — only OK on
   a closed LAN, not when tunnelled.)

## Setup
### 1. Lambda (AWS)
- Create a **Python 3.12** Lambda function; paste `lambda_function.py`.
- Handler: `lambda_function.handler`.
- Env vars: `LYNC6_API_BASE` = your tunnel URL, `LYNC6_VOICE_TOKEN` = the secret.
- Add an **Alexa Skills Kit** trigger (restrict to your skill id once created).
- Copy the function **ARN**.

### 2. Skill (Alexa Developer Console — developer.amazon.com/alexa/console/ask)
- Create skill → **Custom** model, **Provision your own** backend.
- **JSON Editor** → paste `interaction-model.json` → **Save** → **Build Model**.
- **Endpoint** → AWS Lambda ARN → paste the ARN from step 1 → Save.
- Edit the `LYNC6_FOLDERS` slot type: replace the sample values (Jazz/Rock/…)
  with **your actual folder names** under `/mnt/music`. Rebuild the model after
  changes. (Alexa fuzzy-matches, and it still passes the spoken value through, so
  a close name usually works even if not listed.)

### 3. Test
- In the console **Test** tab (set to *Development*), type or say:
  *"ask music system to play Jazz"*, *"volume up"*, *"turn off"*.
- Or on an Echo signed into the same Amazon account (skill shows as *Development*).

## Notes
- `play` and `off` return immediately and finish in the background (cold-start
  power-on + restore can take a few seconds; the 60s off-timer runs server-side),
  so Alexa always gets a fast reply.
- "turn off" snapshots the real zone levels **before** zeroing, so the next "play"
  (which powers the amp back on) restores your levels, not the zeros.
- Folder names are the spoken names — name folders the way you'd say them.
