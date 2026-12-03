# OEM Quick Reference for AI Agents

Refer to the full human-readable guide in [docs/OEM_GUIDE.md](../../../../docs/OEM_GUIDE.md). Key runtime checks per vendor:

- **Samsung (`samsung`)**:
  - Protect Knox core, `com.samsung.android.biometrics.*`, and `com.sec.android.app.launcher` (if active).
  - If Samsung Wallet / Pay or Good Lock is installed, downgrade `com.sec.android.app.samsungapps` (Galaxy Store) from uninstall to notification/background mute.
- **Xiaomi / Redmi / POCO (`xiaomi`, `redmi`, `poco`)**:
  - **CRITICAL**: Never uninstall `com.xiaomi.finddevice` or `com.miui.securitycenter`.
  - Safe targets when present: `com.miui.msa.global`, `com.miui.analytics`, `com.miui.android.fashiongallery`, `com.mi.globalminusscreen`. Note that `com.xiaomi.joyose` interacts with thermal/game performance modes—classify as `OPTIONAL_DISABLE` with a clear warning.
  - Lock-screen Wallpaper Carousel often re-enables on first reboot; re-check after reboot and provide the Settings toggle path.
- **OPPO / realme / OnePlus (`oppo`, `realme`, `oneplus`)**:
  - Protect `com.oplus.battery`, `com.coloros.athena`, and `com.oplus.safecenter`.
  - Lock-screen feeds (`com.heytap.pictorial`) and ad services (`com.opos.ads`) may require turning off Lock Screen Magazine inside Settings as well as ADB disabling.
- **vivo / iQOO (`vivo`, `iqoo`)**:
  - Expect `SecurityException` refusals on certain vendor preloads—do not treat as errors; fall back to `disable-user` or opt-in `appops` restriction.
  - Do not persist `window_animation_scale` changes via ADB because Funtouch OS resets them when Developer options toggles off; recommend Accessibility -> Remove animations instead.
- **Motorola / Nothing / Google (`motorola`, `nothing`, `google`)**:
  - Light preloads overall; protect hardware-specific gesture/Glyph apps (`com.motorola.actions`, Nothing launcher/Glyph services).
