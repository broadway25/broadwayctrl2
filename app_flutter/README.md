# Lync6 app (Flutter)

One codebase → Android + iPhone. Talks to the Pi controller over REST (commands)
and WebSocket (live state). Default controller URL is `http://10.101.9.141:8000`
(change in-app via the gear icon; mDNS alt: `http://RASP-SER01.local:8000`).

## Prerequisites
- Flutter SDK (stable) — https://docs.flutter.dev/get-started/install
  `flutter doctor` should be green for your target (Android toolchain / Xcode).
- An Android phone in developer mode (USB debugging) or an iPhone + Mac/Xcode.

## Build & run
This repo tracks only `lib/` + `pubspec.yaml`. Generate the platform folders once:

```bash
cd app_flutter
# Adds android/ and ios/ WITHOUT clobbering lib/ or pubspec.
flutter create --platforms=android,ios .
flutter pub get
```
> Commit is clean first, so if `flutter create` touches `lib/` or `pubspec.yaml`
> you can `git checkout -- lib pubspec.yaml` to restore. Then commit the generated
> `android/` (and `ios/`) if you want the project buildable without this step next time.

### ⚠️ Android: allow cleartext HTTP (REQUIRED)
The controller is plain `http://` on the LAN. Android 9+ blocks cleartext by
default, so **without this every request fails silently**. After `flutter create`,
edit `android/app/src/main/AndroidManifest.xml` and add `usesCleartextTraffic` to
the `<application>` tag:

```xml
<application
    android:label="lync6"
    android:usesCleartextTraffic="true"
    ... >
```
(The `<uses-permission android:name="android.permission.INTERNET"/>` the Flutter
template already includes is also required — it's there by default.)

### iOS: allow local-network cleartext
Add to `ios/Runner/Info.plist`:
```xml
<key>NSAppTransportSecurity</key>
<dict>
  <key>NSAllowsLocalNetworking</key><true/>
</dict>
```
iOS 14+ also prompts for Local Network permission on first connect — allow it.

### Run
```bash
flutter devices                 # confirm your phone is listed
flutter run                     # debug build onto the connected device
# or a release APK to sideload:
flutter build apk --release     # build/app/outputs/flutter-apk/app-release.apk
```

## Point it at the Pi
Default is `http://10.101.9.141:8000`. If the Pi's IP changes, tap the gear icon
and set the new URL (or use `http://RASP-SER01.local:8000` if your phone resolves
mDNS). The connection dot in the app bar is green when live state is flowing.

## Structure
- `lib/models.dart` — JSON models mirroring the controller (`state/models.py`).
- `lib/api.dart` — REST client + WebSocket state stream (handles the 429 power lockout).
- `lib/state.dart` — Riverpod providers (base URL, config, live state, scenes).
- `lib/screens/` — Zones, Scenes, Music, Power.

Zones shows live power/source/volume/mute from amp feedback; Power surfaces the
debounce lockout as a countdown. Music transport controls the local library (MPD);
Spotify/AirPlay are driven from their own sender apps (Phase 3 on the Pi).

## Troubleshooting
- **"Not connected" / nothing loads** → 99% the Android cleartext fix above, or the
  wrong URL. Verify from the phone's browser: open `http://10.101.9.141:8000/api/state`.
- **Works on Wi-Fi only** → the Pi is LAN-only; the phone must be on the same network
  (or reach it via a tunnel). There is no cloud relay.
- **Volume/source dropdown empty** → `/api/config` didn't load; check the URL/connection.
