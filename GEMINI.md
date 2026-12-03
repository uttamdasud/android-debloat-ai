# Antigravity & Gemini CLI Instructions

Use [AGENTS.md](AGENTS.md) as the mandatory baseline ruleset for all Android ADB operations.

## Antigravity-Specific Guidance

- Activate the workspace skill [`.agents/skills/android-debloat/SKILL.md`](.agents/skills/android-debloat/SKILL.md) whenever the user asks to inspect, clean, optimize, or restore an Android phone.
- During **Phase 3 (Review Gate)**, generate `review.html` and `review.md` via `python scripts/debloat_toolkit.py build-review --session <dir>`, present the clickable file link (or copy a clean preview into an Artifact if helpful), and **wait for explicit confirmation** before invoking `--execute`.
- Keep all session artifacts under `sessions/` (gitignored) so personal device serials and package dumps are never staged or committed.
