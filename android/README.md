# Piggy for Android (Kivy)

Offline Croatian-language companion for kolinje. The existing Flask application remains at the repository root; the mobile app is isolated in android/.

## Features
- No accounts, login, backend, MongoDB, or network dependency.
- Create, edit, delete recipes with five percentage-based ingredients (grams per 100 g meat).
- Add up to 20 weight entries in kg; calculate ingredients in grams and the total mixture.
- Save individual weighings to named events, review event totals and delete records.
- Historical weighings retain their recipe snapshot after edits.
- Export PDF, UTF-8 CSV and JSON backup with Android's system document picker. The lightweight PDF uses ASCII transliteration; CSV and JSON preserve Croatian characters.
- Local versioned JSON (piggy.json) in the app-private data folder, atomically replaced on successful writes. Uninstalling or clearing app data may erase it. JSON backup export is included; in-app restore/import is not included.
- No existing server data is imported; enter your recipes again. No example recipes are preloaded.

## Desktop preview
```sh
cd android
python -m pip install -r requirements.txt
python main.py
```
For testing without Kivy: python -m unittest discover -s tests -v (from android/).

## Android build (Linux/WSL2)
Install Buildozer and its Linux dependencies using https://buildozer.readthedocs.io/en/latest/installation.html .
```sh
cd android
buildozer android debug
```
The APK is written to bin/. Install with adb install -r path-to.apk or transfer it to your device and allow installation from the chosen source. The debug build is for testing, not Play Store distribution. The project targets API 35, min API 23 (Android 6), ARM64 and ARMv7. Samsung S23/S24/A54 are ARM64 devices. Actual installation and layout on these devices must be verified; x86 Android devices are not included.

## Notes
The source is a first Kivy port, not a certified Android build. Android system export, keyboard, layout and lifecycle need physical-device testing. Formula matches the old app (meat grams × recipe percentage / 100), with explicit half-up rounding to 0.1 g. Users supply their own appropriate recipes. No food-safety claims.
