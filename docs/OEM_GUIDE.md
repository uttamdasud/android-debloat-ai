# Brand & OEM Behavior Guide

Different Android manufacturers organize system services, ad frameworks, and lock-screen feeds differently. Always check device-specific dependencies before removing vendor packages.

## Samsung (One UI)
- **Samsung Account & Knox**: Keep core Knox, Workspace, and Enterprise components untouched—removing Knox triggers or core security providers can break Secure Folder, Samsung Pass, or Work profiles.
- **Galaxy Store (`com.sec.android.app.samsungapps`)**: Samsung Wallet/Pay and Good Lock modules often rely on Galaxy Store for updates. If you rely on those features, restrict notifications/background activity instead of uninstalling.
- **Link to Windows / Continuity**: Keep `com.microsoft.appmanager` and Samsung Continuity packages if you sync calls or notifications with a PC.
- **Bixby & AR Zone**: Bixby Voice/Vision/Routines and AR Emoji/Zone components can usually be removed or disabled safely if unused, though side-button remapping may need reconfiguring in Advanced Features.

## Xiaomi / Redmi / POCO (MIUI & HyperOS)
- **Ad & Analytics Services**: Look for `com.miui.msa.global` (MIUI System Ads), `com.miui.analytics`, `com.xiaomi.joyose` (note: Joyose also manages game thermal/FPS throttling on some models—disable only if you do not rely on Game Turbo), and `com.mi.globalminusscreen` (App Vault).
- **Lock-Screen Carousel**: `com.miui.android.fashiongallery` (Wallpaper Carousel) often re-activates after OS updates or restarts; disable it in Lock Screen settings as well as via ADB.
- **Find Device & Mi Account (`com.xiaomi.finddevice`, `com.xiaomi.account`)**: **NEVER remove** if signed into a Mi Account or using Find Device—removing Find Device while logged in can trigger a recovery bootloop on Xiaomi devices.
- **MIUI Security & Cleaner**: Keep `com.miui.securitycenter` untouched! On MIUI/HyperOS it controls app permissions, autostart, battery management, and USB debugging prompts. Removing it can lock up Settings or cause boot failures.

## OPPO / realme / OnePlus (ColorOS / realme UI / OxygenOS)
- **Lock-Screen Magazine**: Packages such as `com.heytap.pictorial` or `com.opos.ads` power lock-screen stories and ad placements. On newer builds, disabling via Settings (`Home screen & Lock screen -> Lock Screen Magazine`) alongside ADB prevents re-enabling after reboots.
- **HeyTap Cloud & App Market**: Safe to disable or mute if you only use Google Play and Google Drive, unless you use HeyTap cloud backups or theme store purchases.
- **Safe Core Services**: Keep `com.coloros.athena` / battery optimization and `com.oplus.battery` / `com.oplus.safecenter` intact so notifications and background execution remain stable.

## vivo / iQOO (Funtouch OS / OriginOS)
- **Refusal Behavior**: vivo firmware blocks `pm uninstall --user 0` and sometimes `pm disable-user` on certain preloaded system apps with security exceptions. When ADB refuses removal, fall back to background/appops restriction (`RUN_ANY_IN_BACKGROUND ignore`) + revoking `POST_NOTIFICATIONS` if the user wants it muted.
- **Animation Scale Reset**: Funtouch OS frequently resets Developer Options animation scales back to `1x` once USB debugging/Developer Options is turned off. Use `Settings -> Accessibility -> Color and motion -> Remove animations` for persistent animation reduction.
- **vivo App Store & Browser**: Safe to disable/mute when using Google Play and another browser.

## Motorola / Nothing / Pixel (Near-Stock Android)
- **Very Light Bloat**: These devices ship few duplicate apps. Focus mainly on carrier stubs (if carrier-locked), partner promo installers, optional preinstalled Facebook/Meta app managers (`com.facebook.services`, `com.facebook.system`, `com.facebook.appmanager`), or optional demo/tips apps.
- **Essential Moto / Nothing Services**: Keep `com.motorola.actions` (chop-flashlight/twist-camera gestures), Moto Display, and Nothing Glyph/Widgets services if you use those hardware features!

## Carrier & Regional Partner Stubs (All Brands)
- **Meta App Installer / App Manager / Services**: Background updaters for Facebook/Instagram (`com.facebook.system`, `com.facebook.appmanager`, `com.facebook.services`). Safe to uninstall for user `0` or disable if you update apps solely via Play Store.
- **Carrier / Ad Installers**: Packages containing `ironsource`, `aura`, `digitalturbine`, `ignite`, `dti`, or carrier-branded promo managers can typically be safely removed for user `0` (verify against active carrier eSIM/Visual Voicemail/Wi-Fi Calling packages first!).
