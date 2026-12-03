# ADB Command Reference & Refusal Ladder

## Allowed Read-Only Inspection Commands
- `adb devices -l`
- `adb shell getprop ro.product.manufacturer` / `ro.product.brand` / `ro.product.model` / `ro.build.version.release` / `ro.build.version.sdk` / `ro.build.fingerprint`
- `adb shell dumpsys battery`
- `adb shell df -h /data`
- `adb shell cat /proc/meminfo`
- `adb shell pm list packages -f -u`
- `adb shell pm list packages -d`
- `adb shell pm list packages -3`
- `adb shell pm path <pkg>`
- `adb shell dumpsys package <pkg>`
- `adb shell cmd role get-role-holders android.app.role.HOME` (and `DIALER`, `SMS`)
- `adb shell settings get secure default_input_method`

## Allowed Reversible Mutation Commands (After User Confirmation Only)

1. **User-0 Uninstall** (Tier `SAFE_REMOVE` / `OPTIONAL_DISABLE` when user approves removal):
   - Apply: `adb shell pm uninstall --user 0 <pkg>`
   - Undo: `adb shell cmd package install-existing <pkg>` (or `--user 0` on modern Android builds)
2. **User-0 Disable** (Tier `OPTIONAL_DISABLE` / `CAUTION`, or uninstall refusal fallback):
   - Apply: `adb shell pm disable-user --user 0 <pkg>`
   - Undo: `adb shell pm enable --user 0 <pkg>`
3. **Background Restriction** (Tier `RESTRICT_BG`, or opt-in fallback when uninstall & disable are both refused):
   - Apply:
     - `adb shell cmd appops set <pkg> RUN_ANY_IN_BACKGROUND ignore`
     - `adb shell cmd appops set <pkg> RUN_IN_BACKGROUND ignore`
     - `adb shell am set-standby-bucket <pkg> restricted`
   - Undo:
     - `adb shell cmd appops set <pkg> RUN_ANY_IN_BACKGROUND allow`
     - `adb shell cmd appops set <pkg> RUN_IN_BACKGROUND allow`
     - `adb shell am set-standby-bucket <pkg> active`
4. **Optional System Tweaks & Optimization**:
   - Disable background Wi-Fi scanning: `adb shell settings put global wifi_scan_always_enabled 0`
   - Disable background BLE scanning: `adb shell settings put global ble_scan_always_enabled 0`
   - Run Android's native background dex optimizer now: `adb shell cmd package bg-dexopt-job`

## Forbidden Commands (Never Run)
- Any root command (`su`, `magisk`, `mount -o remount`)
- Bootloader/flashing commands (`adb reboot bootloader`, `fastboot ...`, `sideload`)
- Direct filesystem deletion (`rm`, `rmdir`) on system or app data paths
- Removing `com.android.systemui`, `android`, `com.google.android.gms`, or any active default role holder
- `pm compile -m speed -a` (bloats storage/RAM unnecessarily and gets overwritten by overnight ART jobs)
