[app]
title = Kolinje
package.name = piggy
package.domain = hr.gsostarko
source.dir = .
source.include_exts = py,png,jpg,kv,atlas,json
source.exclude_dirs = tests,.buildozer,bin
version = 1.2.2
icon.filename = %(source.dir)s/assets/logo.png
presplash.filename = %(source.dir)s/assets/presplash.png
android.presplash_color = #FFFFFF
requirements = python3==3.14.2,hostpython3==3.14.2,kivy==2.3.1,pyjnius,charset-normalizer==3.5.3
orientation = portrait
fullscreen = 1
android.api = 36
android.ndk = 29
android.minapi = 24
android.ndk_api = 24
android.archs = arm64-v8a, armeabi-v7a
android.accept_sdk_license = True
# Upstream fixes #3360 and #3366; never build from a floating HEAD.
p4a.branch = develop
p4a.commit = 9205f9f4ba8596f55dd2842750b42f3b5729ca2f

[buildozer]
log_level = 2
warn_on_root = 1
