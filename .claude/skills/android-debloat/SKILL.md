---
name: android-debloat
description: Safe, reversible, no-root Android bloatware cleanup and ADB optimization workflow. Trigger when the user wants to audit, debloat, background-restrict, or restore packages on an Android phone over USB/ADB.
---

# Android Debloat (Claude Code Skill)

Follow the canonical workflow in [docs/WORKFLOW_SPEC.md](../../../docs/WORKFLOW_SPEC.md) and the mandatory safety rules in [AGENTS.md](../../../AGENTS.md).

## Execution Checklist

1. **Preflight (Read-Only)**:
   ```bash
   python scripts/debloat_toolkit.py preflight
   ```
   Confirm `adb` works, device is authorized, battery is adequate, and record OEM/model/Android version.

2. **Snapshot & Auto-Undo (Read-Only)**:
   ```bash
   python scripts/debloat_toolkit.py snapshot
   ```
   Verify `baseline_manifest.json`, `restore.ps1`, and `restore.sh` were created inside `sessions/<session_id>/`.

3. **Analyze & Build Interactive Review (Read-Only)**:
   ```bash
   python scripts/debloat_toolkit.py analyze --session sessions/<session_id>
   python scripts/debloat_toolkit.py build-review --session sessions/<session_id>
   ```
   Inspect any `REVIEW_NEEDED` packages via `adb shell dumpsys package <pkg>` if the user asks about them. Never guess unknown packages.

4. **Single Confirmation Gate (STOP)**:
   Share the categorized summary (`review.md` / `review.html`) and wait for explicit approval of exact item IDs or an `approved_plan.json` file.

5. **Dry-Run -> Execute**:
   Always preview first:
   ```bash
   python scripts/debloat_toolkit.py apply --session sessions/<session_id> --plan <approved_plan.json>
   ```
   Execute only after confirmation with `--execute`.

6. **Reboot Verification & Cleanup**:
   ```bash
   python scripts/debloat_toolkit.py verify --session sessions/<session_id> --reboot
   ```
   Present before/after metrics, ask the user to verify core phone functions (unlock, calls, SMS, Wi-Fi/BT/data, camera, notifications), and remind them to turn off **USB debugging**.

## References
- Brand edge cases: [docs/OEM_GUIDE.md](../../../docs/OEM_GUIDE.md)
- ADB command & refusal ladder: [.agents/skills/android-debloat/references/adb-commands.md](../../../.agents/skills/android-debloat/references/adb-commands.md)
- Safety tiers: [.agents/skills/android-debloat/references/safety-rubric.md](../../../.agents/skills/android-debloat/references/safety-rubric.md)
