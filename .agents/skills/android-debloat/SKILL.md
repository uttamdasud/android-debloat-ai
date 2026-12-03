---
name: android-debloat
description: >-
  Guides safe, reversible, no-root Android bloatware removal, background app
  restriction, and restore workflows over ADB. Use when the user asks to
  debloat, speed up, clean preinstalled apps/ads/lock-screen feeds on an
  Android phone, inspect installed Android packages, or undo prior ADB removals.
---

# Android Debloat Skill

Follow a strict **read-only -> snapshot + undo -> single review stop -> controlled execution -> reboot verification** pipeline over user-space `adb` (`--user 0`).

## Progressive Reference Guides

Load these references only as needed:
- Allowed & forbidden ADB commands and refusal fallback ladder: [adb-commands.md](./references/adb-commands.md)
- Classification tiers, core locks, and dependency safeguards: [safety-rubric.md](./references/safety-rubric.md)
- Manufacturer quirks (Samsung, Xiaomi, OPPO/realme/OnePlus, vivo, Motorola, Nothing): [oem-notes.md](./references/oem-notes.md)

## Workflow Steps

1. **Preflight (Read-Only)**
   Run `python scripts/debloat_toolkit.py preflight` to verify `adb`, device authorization, battery level (warn below 40%), brand, model, and Android version.
   If the user has no USB connection and wants offline analysis from a pasted package dump, pass `--packages-file <path>` in Step 3.

2. **Snapshot & Auto-Undo (Read-Only)**
   Run `python scripts/debloat_toolkit.py snapshot` to capture baseline storage, RAM, active default roles (launcher, keyboard, dialer, SMS), and full package inventory, and automatically write `restore.ps1`, `restore.sh`, and `baseline_manifest.json` inside `sessions/<session_id>/`.

3. **Analyze & Build Review Screen (Read-Only)**
   - Run `python scripts/debloat_toolkit.py analyze --session sessions/<session_id>`
   - Run `python scripts/debloat_toolkit.py build-review --session sessions/<session_id>`
   - For any `REVIEW_NEEDED` package the user expresses interest in, inspect `adb shell dumpsys package <pkg>` (`dependencies`, `neededBy`, `uses-permission`, APK path) before proposing removal.

4. **Single Review Gate (STOP AND WAIT)**
   Present the generated `review.html` and `review.md` (or concise categorized numbered text summary in chat). Stop completely and wait for explicit user approval (`approved_plan.json`, copied approval code, or explicit IDs).

5. **Dry-Run & Execute Approved Plan**
   - Preview exact commands first:
     `python scripts/debloat_toolkit.py apply --session sessions/<session_id> --plan <approved_plan.json>`
   - Execute only after confirmation:
     `python scripts/debloat_toolkit.py apply --session sessions/<session_id> --plan <approved_plan.json> --execute`
   - Verify exit code and log output for every item (`applied`, `fallback_disabled`, `fallback_restricted`, or `refused`).

6. **Reboot, Verify & Remind**
   - Run `python scripts/debloat_toolkit.py verify --session sessions/<session_id> --reboot`
   - Confirm lock-screen feeds or ad services stayed off post-reboot; if one auto-restarted, re-disable once and provide the exact Settings menu path.
   - Ask the user to verify screen unlock, calls/SMS, Wi-Fi/Bluetooth/mobile data, camera, and push notifications, and remind them to turn **USB debugging** off when finished.

## Rollback / Undo

To restore every change from a session:
`python scripts/debloat_toolkit.py undo --session sessions/<session_id>`
