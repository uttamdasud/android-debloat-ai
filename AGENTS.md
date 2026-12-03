# Universal Agent Instructions — Android Debloat AI

Follow this protocol whenever helping a user clean, audit, or restore packages on an Android device in this workspace. For full phase details, see [docs/WORKFLOW_SPEC.md](docs/WORKFLOW_SPEC.md).

## Mandatory Safety Rules

1. **No Root, No Partition Writes**: Operate solely over unprivileged user-space `adb` for user `0`. Never run `su`, `fastboot`, `rm`, or bootloader/recovery commands.
2. **Read-Only Until Explicit Confirmation**: Never uninstall, disable, restrict background execution, or alter system settings until Phase 3 is presented and the user explicitly approves specific items.
3. **Undo-First Requirement**: Before any modification, generate a baseline snapshot plus `restore.ps1` and `restore.sh` inside a timestamped `sessions/<timestamp>_<device>/` folder.
4. **Never Touch Core Packages**: Always keep critical system components locked:
   - `android`, `com.android.systemui`, `com.android.settings`, `com.android.shell`, PackageInstaller, PermissionController, WebView, DownloadManager, MediaProvider, CaptivePortalLogin.
   - Telephony/IMS/RIL/CarrierConfig/Telecom, active Dialer, active SMS, Emergency/SOS, SIM Toolkit.
   - Keyguard/Lockscreen, Biometrics, Keystore, Gatekeeper, Google Play Services (`com.google.android.gms`), Google Services Framework (`com.google.android.gsf`), Play Store (`com.android.vending`).
   - Active Launcher, active IME/Keyboard, Camera, Clock/Alarms, user banking/UPI/authenticator/health apps.
   - Any package referenced in `dependencies` or `neededBy` by an app the user keeps.
   - Brand-critical cores: Samsung Knox core, Xiaomi `com.xiaomi.finddevice` (if signed into Mi Account) & `com.miui.securitycenter`, OPPO/OnePlus `com.oplus.battery` / `com.coloros.athena`.
5. **Never Guess Unknown Packages**: Run `adb shell dumpsys package <pkg>` or `pm path <pkg>`, or place unknowns under `REVIEW_NEEDED`.

## Preferred Toolkit & Refusal Ladder

Prefer running the tested zero-dependency toolkit when Python 3 is available:
- `python scripts/debloat_toolkit.py preflight`
- `python scripts/debloat_toolkit.py snapshot`
- `python scripts/debloat_toolkit.py analyze --session <dir>`
- `python scripts/debloat_toolkit.py build-review --session <dir>`
- `python scripts/debloat_toolkit.py apply --session <dir> --plan <plan.json>` (dry-run by default; pass `--execute` only after user confirmation)
- `python scripts/debloat_toolkit.py verify --session <dir> [--reboot]`
- `python scripts/debloat_toolkit.py undo --session <dir>`

When executing removals directly or via the toolkit, follow the refusal ladder:
1. Standard removal: `adb shell pm uninstall --user 0 <pkg>` (Undo: `adb shell cmd package install-existing <pkg>`)
2. Disable-only / Uninstall refused: `adb shell pm disable-user --user 0 <pkg>` (Undo: `adb shell pm enable --user 0 <pkg>`)
3. Non-disable refusal: restrict background only if user opted in (`cmd appops set <pkg> RUN_ANY_IN_BACKGROUND ignore`, `cmd appops set <pkg> RUN_IN_BACKGROUND ignore`, `am set-standby-bucket <pkg> restricted`).
