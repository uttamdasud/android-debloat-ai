# Contributing to Android Debloat AI

Contributions that improve safety rules, multi-AI compatibility, OEM coverage, and test reliability are warmly welcome!

## Principles
1. **Original Content Only**: Do not copy text, screenshots, or third-party curated databases verbatim into this repository. Author all rules, explanations, and scripts freshly or describe observed package behavior in your own words.
2. **Conservative Safety Default**: When uncertain whether a package affects telephony, lock screen, security, GMS, or OEM hardware features, classify it as `OPTIONAL_DISABLE` or `REVIEW_NEEDED`—never `SAFE_REMOVE`.
3. **Never Commit Personal Device Data**: The `.gitignore` file blocks `sessions/`, `packages_dump*.txt`, `review.html`, and `report.md`. Double-check `git status` before pushing so no personal serial numbers or app inventories leak into git history.

## Running Tests Locally
The toolkit uses only the Python standard library (`Python 3.8+`):

```bash
python -m unittest discover -s tests -v
```

## Adding or Updating Package Rules
1. Edit [data/package_rules.json](../data/package_rules.json).
2. Every rule must include:
   - `pattern` (exact package ID or glob/prefix rule) and `match_type` (`exact`, `prefix`, or `regex`)
   - `tier` (`CRITICAL`, `SAFE_REMOVE`, `OPTIONAL_DISABLE`, `RESTRICT_BG`)
   - `category` (e.g., `lockscreen_feed`, `ad_telemetry`, `oem_store`, `partner_bloat`, `core_system`)
   - `title` and concise `description`
   - `impact` (explicitly state what stops working if removed/disabled)
3. Add a regression test in [tests/test_debloat_toolkit.py](../tests/test_debloat_toolkit.py) verifying your rule and ensuring no critical package is accidentally matched.

## Submitting Device Compatibility Reports
Use the **Device Compatibility Report** issue template when sharing test results from a specific phone and Android version.
