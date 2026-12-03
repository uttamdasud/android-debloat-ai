# Android Debloat AI

**A safe, reversible, multi-AI toolkit and prompt suite for cleaning bloatware, ad services, and lock-screen feeds from Android phones over ADB — no root required.**

Works seamlessly with **Antigravity**, **Claude Code**, **Codex CLI**, **Gemini CLI**, **Cursor**, **GitHub Copilot**, **web AI chats** (ChatGPT, Claude.ai, Gemini, DeepSeek, Perplexity — even without terminal access), and directly via the included zero-dependency **Python 3 CLI**.

---

## Why Use Android Debloat AI?

- **Reversible by Design (`--user 0`)**: Uses standard Android Debug Bridge (ADB) user-space uninstall/disable commands. Your system partition stays untouched, factory reset is never needed to recover, and an exact **undo script** (`restore.ps1` & `restore.sh`) is generated **before** a single package is modified.
- **Hard Safety Guardrails**: Automatically detects and locks critical Android packages (`SystemUI`, `Framework`, `Telephony/IMS`, `Keyguard/Biometrics`, `Google Play Services`, `WebView`, active launcher/keyboard/dialer/SMS, Xiaomi `Find Device` / `Security Center`, Samsung `Knox` core, and `dependencies`/`neededBy` links).
- **Interactive Offline Review UI**: Inspect every candidate app in plain English inside a self-contained browser checklist (`review.html`) or Markdown summary (`review.md`) before approving anything.
- **Universal AI Compatibility**: Built-in instructions and skills (`AGENTS.md`, `GEMINI.md`, `CLAUDE.md`, `.agents/skills/`, `.claude/skills/`, `.cursor/rules/`, `.github/copilot-instructions.md`) plus standalone copy-paste prompts for web chats.
- **Privacy First**: All device scans, package dumps, session logs, and restore scripts stay strictly local inside `sessions/` (ignored by `.gitignore`). Nothing leaves your machine unless you paste output into a web AI chat.

---

## Quick Start — Choose Your AI or Workflow

### 1. Antigravity / Gemini CLI / Codex CLI / OpenCode
Clone the repo, open the folder in your agent, and type:
```text
Connect to my Android phone and run the android-debloat workflow.
```
These tools automatically discover [`AGENTS.md`](AGENTS.md), [`GEMINI.md`](GEMINI.md), and [`.agents/skills/android-debloat/SKILL.md`](.agents/skills/android-debloat/SKILL.md).

### 2. Claude Code
Open the repo folder in Claude Code and run:
```text
/android-debloat
```
Or ask Claude to follow [`CLAUDE.md`](CLAUDE.md) and [`.claude/skills/android-debloat/SKILL.md`](.claude/skills/android-debloat/SKILL.md).

### 3. Cursor / GitHub Copilot
Open this repository as your workspace. Cursor loads [`.cursor/rules/android-debloat.mdc`](.cursor/rules/android-debloat.mdc) and Copilot loads [`.github/copilot-instructions.md`](.github/copilot-instructions.md), both enforcing the canonical safety rules.

### 4. Web AI Chat (ChatGPT, Claude.ai, Gemini Web — Terminal or No-Terminal)
- **If your assistant can run terminal commands**: copy [`prompts/AGENT_PROMPT.md`](prompts/AGENT_PROMPT.md) (or [`prompts/QUICK_PROMPT.md`](prompts/QUICK_PROMPT.md) for fast/compact sessions).
- **If using a browser chat with NO terminal access**: copy [`prompts/CHAT_ONLY_PROMPT.md`](prompts/CHAT_ONLY_PROMPT.md). The AI will guide you with simple read-only copy-paste commands and generate your undo + cleanup scripts.

### 5. Standalone Python CLI (No AI Required)
Requires **Python 3.8+** (standard library only, zero `pip install` needed) and **ADB**:
```bash
# 1. Check ADB & device readiness (read-only)
python scripts/debloat_toolkit.py preflight

# 2. Save baseline metrics, package inventory, and restore scripts (read-only)
python scripts/debloat_toolkit.py snapshot

# 3. Classify packages & generate interactive review.html + review.md (read-only)
python scripts/debloat_toolkit.py analyze --session sessions/<session_id>
python scripts/debloat_toolkit.py build-review --session sessions/<session_id>

# 4. Open sessions/<session_id>/review.html in your browser, pick items, export approved_plan.json
# 5. Dry-run first, then execute explicitly
python scripts/debloat_toolkit.py apply --session sessions/<session_id> --plan approved_plan.json
python scripts/debloat_toolkit.py apply --session sessions/<session_id> --plan approved_plan.json --execute

# 6. Reboot and generate a before/after report
python scripts/debloat_toolkit.py verify --session sessions/<session_id> --reboot
```

> **Tip**: You can also test classification completely offline from a saved package list (`adb shell pm list packages -f -u > packages.txt`):
> `python scripts/debloat_toolkit.py analyze --packages-file packages.txt --brand xiaomi`

---

## Phone Preparation (Takes ~3 Minutes)

1. **Back up important data** (photos, 2FA authenticator keys, chats) and charge above **50%**.
2. **Install ADB**:
   - **Windows**: `winget install Google.PlatformTools`
   - **macOS**: `brew install android-platform-tools`
   - **Linux (Ubuntu/Debian)**: `sudo apt install -y adb`
3. **Enable USB Debugging**:
   - Open **Settings → About phone** and tap **Build number** (or OS version) **7 times**.
   - Open **Settings → System → Developer options** (or **Additional settings → Developer options**) and enable **USB debugging**.
4. **Connect via USB cable**, select **File Transfer (MTP)**, and tap **Allow** on the *"Allow USB debugging?"* prompt.
5. Verify with `adb devices` — your device should appear as `device` (not `unauthorized`).

For detailed OS-specific instructions and error fixes, see [`docs/TROUBLESHOOTING.md`](docs/TROUBLESHOOTING.md).

---

## What It Helps Clean & Optimize

| Category | Examples | Strategy |
|---|---|---|
| **Lock-Screen Feeds** | Glance, Lock Screen Magazine, Wallpaper Carousel | Uninstall or disable for user `0`, plus Settings toggle guidance so it stays off after reboots |
| **Ad & Telemetry Agents** | OEM ad SDKs, system ad daemons, usage analytics | Safe user-`0` uninstall or disable |
| **Partner / Preinstalled Stubs** | Preloaded shopping, short-video, loan, game, or social installer stubs | Safe user-`0` uninstall |
| **Duplicate OEM Apps** | Extra browsers, music/video players, weather, secondary app stores | Optional disable/uninstall with dependency warnings (e.g., Galaxy Store vs Samsung Pay) |
| **Background Battery Drainers** | Rarely used user apps (shopping, food, travel) | Never uninstalled — kept usable while restricted via `appops` + standby bucket |
| **Safe System Tweaks** | Background Wi-Fi/BLE scanning toggles & manual `bg-dexopt-job` trigger | Optional opt-in only |

---

## How to Undo Everything

Every session writes ready-to-run rollback scripts inside `sessions/<timestamp>_<device>/` **before** applying any changes:

- **Windows PowerShell**: `.\sessions\<session>\restore.ps1`
- **macOS / Linux / Git Bash**: `bash ./sessions/<session>/restore.sh`
- **CLI**: `python scripts/debloat_toolkit.py undo --session sessions/<session>`

Or manually restore any individual app:
```bash
adb shell cmd package install-existing <package_name>   # Restore user-0 uninstalled app
adb shell pm enable --user 0 <package_name>             # Re-enable disabled app
```

---

## Repository Layout

```text
├── AGENTS.md                        # Universal agent rules (Antigravity, Codex, OpenCode, etc.)
├── GEMINI.md                        # Antigravity / Gemini CLI entrypoint
├── CLAUDE.md                        # Claude Code entrypoint
├── .agents/skills/android-debloat/  # Antigravity & cross-agent skill + modular references
├── .claude/skills/android-debloat/  # Claude Code /android-debloat skill
├── .cursor/rules/                   # Cursor IDE rules
├── .github/                         # Copilot instructions & device compatibility template
├── prompts/                         # Copy-paste prompts (Agent, Chat-Only Web, Quick)
├── scripts/debloat_toolkit.py       # Zero-dependency Python ADB & offline analysis toolkit
├── data/package_rules.json          # Conservative safety rules & critical package locks
├── templates/review_template.html   # Interactive offline browser review sheet
├── docs/                            # Workflow spec, OEM guide, troubleshooting, contributing
└── tests/                           # Unit tests using synthetic multi-OEM fixtures
```

---

## After You Finish

Once you confirm calls, SMS, Wi-Fi, Bluetooth, mobile data, camera, and push notifications work normally, remember to toggle **USB debugging** back **OFF** in **Developer options**.

## License

Released under the [MIT License](LICENSE) — Copyright (c) 2026 uttamdasud.
