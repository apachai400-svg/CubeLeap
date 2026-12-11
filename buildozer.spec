[app]
title = CubeLeap
package.name = cubeleap
package.domain = org.tomsk.cubeleap
source.dir = .
source.include_exts = py,png,jpg,txt
version = 0.7
requirements = python3,pygame
icon.filename = %(source.dir)s/icon.png
orientation = landscape
fullscreen = 1
android.permissions = INTERNET,ACCESS_NETWORK_STATE
android.api = 33
android.minapi = 21
android.archs = arm64-v8a
android.allow_backup = True

[buildozer]
log_level = 2
warn_on_root = 0
