# Claude Code Instructions

@AGENTS.md

## Claude Code Guidance

- You can invoke or follow [`.claude/skills/android-debloat/SKILL.md`](.claude/skills/android-debloat/SKILL.md) for the structured step-by-step workflow and brand safety checks.
- Always run `preflight`, `snapshot`, `analyze`, and `build-review` first in read-only mode before requesting user confirmation.
- Never pass `--execute` to `scripts/debloat_toolkit.py apply` until the user explicitly confirms which items to apply.
- Reference [docs/OEM_GUIDE.md](docs/OEM_GUIDE.md) and [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md) when handling brand-specific edge cases (Xiaomi Find Device, Samsung Knox/Galaxy Store, vivo refusal fallbacks, ColorOS Lock Screen Magazine).
