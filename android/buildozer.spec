[app]
title = Kolinje
package.name = piggy
package.domain = hr.gsostarko
source.dir = .
source.include_exts = py,png,jpg,kv,atlas,json
source.exclude_dirs = tests,.buildozer,bin
version = 1.1.1
icon.filename = %(source.dir)s/assets/logo.png
requirements = python3,kivy==2.3.1,pyjnius
orientation = portrait
fullscreen = 0
android.api = 35
android.minapi = 24
android.ndk_api = 24
android.archs = arm64-v8a, armeabi-v7a
android.accept_sdk_license = True

[buildozer]
log_level = 2
warn_on_root = 1
