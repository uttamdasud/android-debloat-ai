# GitHub Copilot Instructions — Android Debloat AI

This repository provides a safe, reversible Android bloatware cleanup toolkit (`scripts/debloat_toolkit.py`), curated conservative safety rules (`data/package_rules.json`), an interactive offline review UI (`templates/review_template.html`), and cross-AI workflow prompts (`prompts/`).

## When Assisting Users with Android Devices
- Follow `AGENTS.md` and `docs/WORKFLOW_SPEC.md` strictly.
- Keep Phases 0–3 read-only; generate `restore.ps1` and `restore.sh` before changing any package or setting.
- Never propose removing or disabling critical Android, telephony, biometrics, GMS, active launcher/IME/dialer/SMS, or OEM security packages.
- Recommend `--dry-run` (default) before `--execute` when using `scripts/debloat_toolkit.py apply`.

## When Editing Code or Rules in This Repo
- Keep `scripts/debloat_toolkit.py` zero-dependency (Python 3.8+ standard library only).
- Escape any device/package strings injected into HTML templates cleanly (never allow unescaped HTML injection).
- Update `tests/test_debloat_toolkit.py` and run `python -m unittest discover -s tests -v` after every change.
