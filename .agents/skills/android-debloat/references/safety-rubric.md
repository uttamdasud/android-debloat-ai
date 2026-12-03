# Safety Classification Rubric

## Five Classification Tiers

1. **`CRITICAL` (Hard-Locked — Never Show as Removable)**
   - Core OS & UI: `android`, `com.android.systemui`, `com.android.settings`, `com.android.shell`, `com.android.packageinstaller`, `com.google.android.packageinstaller`, `com.android.permissioncontroller`, `com.google.android.permissioncontroller`, `com.android.webview`, `com.google.android.webview`, `com.android.providers.media`, `com.android.providers.downloads`, `com.android.captiveportallogin`.
   - Telephony & Emergency: `com.android.phone`, `com.android.server.telecom`, `com.android.providers.telephony`, `com.android.stk`, `com.android.cellbroadcastreceiver`, IMS/RIL/CarrierConfig services, active Dialer, active SMS.
   - Security & Lock Screen: `com.android.keyguard`, biometric/fingerprint/face HALs & enroll services, `com.android.managedprovisioning`, Keychain/Keystore, Gatekeeper.
   - Google Core: `com.google.android.gms`, `com.google.android.gsf`, `com.android.vending` (Play Store).
   - Active User Defaults: Whatever is currently set as default Home/Launcher, Keyboard/IME, Dialer, or SMS app.
   - Sensitive User Apps: Banking, UPI, Password Managers, 2FA Authenticators, Health/Fitness trackers, Clock/Alarms.
   - Dependency Rule: Any package appearing in `dependencies` or `neededBy` for a kept package.
   - OEM Security Cores: `com.miui.securitycenter`, `com.xiaomi.finddevice`, Samsung Knox core (`com.samsung.android.knox.*` core agents), `com.oplus.battery`, `com.coloros.athena`.

2. **`SAFE_REMOVE` (Recommended Safe Bloat)**
   - Lock-screen content feeds (Glance, Wallpaper Carousel, Lock Screen Magazine).
   - Ad daemons, commercial tracking SDKs, partner promo installers (e.g., MSA, Digital Turbine/AppCloud/Aura stubs).
   - Preloaded regional trial/partner apps (short-video apps, games, loan apps, duplicate shopping apps) stored on `/product`, `/vendor`, `/data`, or `/preload`.

3. **`OPTIONAL_DISABLE` (User Choice — Explain Trade-Offs)**
   - Vendor duplicate apps: OEM browsers, music players, video players, weather, notes, calculator, cloud backup, secondary app stores.
   - Prefer `pm disable-user --user 0` when unsure if an OEM companion feature calls into it, and document exact feature loss (e.g., disabling Galaxy Store affects Samsung Pay/Good Lock updates).

4. **`RESTRICT_BG` (Keep Installed, Stop Background Battery Drain)**
   - User-installed (`-3`) non-essential apps (shopping, food delivery, ride-sharing, entertainment) that users want available on demand without constant background wakeups.
   - Never apply to messaging, alarms, banking, email (unless user accepts delayed sync), or health apps.

5. **`REVIEW_NEEDED` (Unknown Packages)**
   - Any package not matched by `CRITICAL` or known safe/optional rules. Never auto-select or guess; inspect APK path, permissions, and dependencies before advising.
