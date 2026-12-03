# Android Debloat AI — Canonical Workflow Specification

This specification defines the end-to-end safety rules and execution phases shared across every AI integration (`AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, Cursor, Copilot, and standalone chat prompts).

## Core Safety Invariants

1. **Zero Root & Zero Destructive Flashing**: Never invoke `su`, `fastboot`, `rm`, partition wipes, or bootloader commands. Operate solely through unprivileged user-space `adb` operations for user `0`.
2. **Read-Only Until Explicit User Approval**: Phases 0 through 3 must never alter packages, app permissions, background buckets, or system settings.
3. **Undo-First Discipline**: Before modifying *any* package or setting, write its exact inverse command into `restore.ps1` and `restore.sh` (plus `baseline_manifest.json`) inside a timestamped local session folder under `sessions/`.
4. **Hard Core-Component Protection**: Never suggest removing or disabling:
   - Android system UI, framework, Settings, Package Installer, WebView, Permission Controller, Shell, Download Manager, MediaProvider, or CaptivePortalLogin.
   - Telephony, RIL, IMS, CarrierConfig, Telecom, active Dialer, active Messages/SMS, Emergency/SOS, or SIM Toolkit services.
   - Lock screen / Keyguard, Biometrics (fingerprint/face), Gatekeeper, Keystore, or Find-My-Device frameworks.
   - Google Play Services (`com.google.android.gms`), Google Services Framework (`com.google.android.gsf`), Google Play Store (`com.android.vending`, unless absent on the device).
   - Active Launcher, active Keyboard/IME, Camera/Gallery (when only one exists), Clock/Alarms, or Banking/Authenticator/Health apps installed by the user.
   - Any package declared in `dependencies` or `neededBy` by a package the user intends to keep.
5. **No Silent Batch Guesses**: Unknown packages must be inspected (`pm path`, `dumpsys package`) or marked `REVIEW_NEEDED`—never auto-classified as safe bloat.
6. **Conservative Execution Ladder**:
   - Standard user-0 removal (`Safe` / `Optional` tiers): `adb shell pm uninstall --user 0 <pkg>` (reversible via `adb shell cmd package install-existing <pkg>`).
   - Disable-only (`Caution` tier or when uninstall is refused): `adb shell pm disable-user --user 0 <pkg>` (reversible via `adb shell pm enable --user 0 <pkg>`).
   - Background-only restriction (`Restrict` tier or optional fallback if disable is refused): `cmd appops set <pkg> RUN_ANY_IN_BACKGROUND ignore`, `cmd appops set <pkg> RUN_IN_BACKGROUND ignore`, and `am set-standby-bucket <pkg> restricted`.

---

## Execution Phases

### Phase 0 — Environment & Device Preflight (Read-Only)
- Confirm `adb` is installed and exactly one device is `device` (not `unauthorized` or `offline`).
- Check battery percentage (warn below 40%; suggest plugging in before running `bg-dexopt-job`).
- Record manufacturer, brand, market model, Android release, SDK API level, ABI, and build fingerprint.

### Phase 1 — Baseline Snapshot & Auto-Undo Generation (Read-Only)
- Export full package list (`pm list packages -f -u`), currently disabled packages (`pm list packages -d`), user-installed packages (`pm list packages -3`), and uninstalled-for-user-0 packages if supported.
- Capture baseline available storage (`/data`), free memory (`/proc/meminfo`), and installed package counts.
- Persist `baseline_manifest.json`, `restore.ps1`, and `restore.sh` before moving forward.

### Phase 2 — Dependency Inspection & Classification (Read-Only)
- Detect active critical roles (`cmd role`, default dialer/SMS/launcher/IME) so active defaults are always protected even on heavily customized OEM ROMs.
- Classify remaining packages into five buckets:
  1. `CRITICAL` (Locked / Hidden from removal)
  2. `SAFE_REMOVE` (Ad daemons, lock-screen content feeds, telemetry agents, partner trial stubs)
  3. `OPTIONAL_DISABLE` (Duplicate vendor browsers, media players, weather/notes, non-Play app stores—highlighting feature trade-offs)
  4. `RESTRICT_BG` (User-installed shopping, food, travel, or entertainment apps that wake up unnecessarily in background)
  5. `REVIEW_NEEDED` (Unknown vendor packages requiring user input or `dumpsys package` inspection)
- Include safe optional setting toggles (such as disabling background Wi-Fi/BLE scanning when desired) and optional `cmd package bg-dexopt-job` optimization.

### Phase 3 — Single Interactive Review Gate (Hard Stop)
- Present one consolidated review plan:
  - If running with file/browser tools, generate `review.html` (via `scripts/debloat_toolkit.py build-review` using `templates/review_template.html`) AND `review.md`.
  - In terminal/chat-only mode, also output a concise categorized numbered summary in chat.
- **Stop and wait** for explicit user confirmation (for example: an approval code from `review.html`, `approved_plan.json`, or explicit item IDs in chat).

### Phase 4 — Controlled Application
- Execute only user-approved items in deterministic order: Remove -> Disable -> Restrict -> Settings.
- Log every action and verification read-back in the session log.
- If a package refuses uninstall (`DELETE_FAILED_INTERNAL_ERROR` / security refusal), follow the refusal ladder (`disable-user`, or `restrict` only if user opted in; otherwise record as refused).

### Phase 5 — Reboot & Persistence Check
- Offer one clean reboot (`adb reboot` -> `adb wait-for-device` -> poll `getprop sys.boot_completed` until `1`).
- Re-verify removed/disabled packages stayed off (some lock-screen feeds re-enable once on first boot; re-apply or show the exact Settings toggle if persistent).
- Ask the user to verify core phone functions: screen unlock, calls/SMS, mobile data/Wi-Fi/Bluetooth, camera, and push notifications.

### Phase 6 — Before/After Report & Security Cleanup
- Compare post-reboot storage, memory, and active package counts against the Phase 1 baseline.
- Write `report.md` inside the session folder with exact restore instructions.
- Remind the user to disable **USB Debugging** in Developer Options once they are satisfied.
