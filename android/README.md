# Piggy for Android (Kivy)

Offline Croatian-language companion for kolinje. The existing Flask application remains at the repository root; the mobile app is isolated in android/.

## Features
- Burgundy minimalist UI, original Kolinje logo, 2.5-second in-app splash and ingredient pictograms.
- No accounts, login, backend, MongoDB, or network dependency.
- Create, edit, delete recipes with five percentage-based ingredients (grams per 100 g meat).
- Each weight entry is a separate batch. Automatically calculate ingredients in grams as the weight is entered; save the batch to the selected event and reset the weight while retaining the recipe and event. Event totals are informational.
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
python -m pip install 'pip==25.3'
export PIP_CONSTRAINT="$PWD/build-constraints.txt"
python -m pip install -r build-requirements.txt
buildozer android debug
```
The APK is written to bin/. Install with adb install -r path-to.apk or transfer it to your device and allow installation from the chosen source. The debug build is for testing, not Play Store distribution. The project targets API 36, min API 24 (Android 7), ARM64 and ARMv7. Samsung S23/S24/A54 are ARM64 devices. Actual installation and layout on these devices must be verified; x86 Android devices are not included.

## Build reproducibility
The build pins Buildozer 1.6.0, Python 3.14.2 (target and host recipe), NDK 29 and python-for-android commit 9205f9f4ba8596f55dd2842750b42f3b5729ca2f on develop. This upstream revision includes the fixes for the Android wheel installation and stale pip virtualenv failures (python-for-android issues #3339, #3364, #3366 and #3411). CI uses a clean runner, validates both ABIs and checks APK signatures before upload. The diagnostic artifact includes the build log and configuration. This reduces dependency drift but does not guarantee every external dependency will remain available.

## Notes
The source is a first Kivy port, not a certified Android build. Android system export, keyboard, layout and lifecycle need physical-device testing. Formula matches the old app (meat grams × recipe percentage / 100), with explicit half-up rounding to 0.1 g. Users supply their own appropriate recipes. No food-safety claims.
