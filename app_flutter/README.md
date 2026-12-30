# Lync6 app (Flutter)

One codebase → Android + iPhone. Talks to the Pi controller over REST (commands)
and WebSocket (live state).

## Run
```bash
cd app_flutter
flutter create .            # generate android/ ios/ platform folders (first time)
flutter pub get
flutter run                 # on a connected device/emulator
```
Set the controller URL in-app (gear icon), e.g. `http://lync6.local:5000` or the
Pi's IP. For development against the mock backend, use your laptop's LAN IP.

## Structure
- `lib/models.dart` — JSON models mirroring the controller.
- `lib/api.dart` — REST client + WebSocket state stream (handles the 429 power lockout).
- `lib/state.dart` — Riverpod providers (base URL, config, live state, scenes).
- `lib/screens/` — Zones, Scenes, Music, Power.

The Zones screen shows live power/source/volume/mute from amp feedback; the Power
screen surfaces the debounce lockout as a countdown.
