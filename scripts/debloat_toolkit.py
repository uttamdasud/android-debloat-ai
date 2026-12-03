#!/usr/bin/env python3
"""Zero-dependency Android ADB debloating, snapshot, review, and rollback toolkit."""

from __future__ import annotations

import argparse
import dataclasses
import datetime as dt
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Set, Tuple

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_RULES_PATH = REPO_ROOT / "data" / "package_rules.json"
DEFAULT_TEMPLATE_PATH = REPO_ROOT / "templates" / "review_template.html"
DEFAULT_SESSIONS_DIR = REPO_ROOT / "sessions"

VALID_PACKAGE_RE = re.compile(r"^[a-zA-Z0-9_]+(?:\.[a-zA-Z0-9_]+)*$")
VALID_SETTING_KEY_RE = re.compile(r"^[a-zA-Z0-9_]+$")
VALID_NAMESPACES = {"global", "system", "secure"}
SAFE_SETTING_VALUES = {"0", "1"}

CommandRunner = Callable[[Sequence[str]], subprocess.CompletedProcess[str]]


class ToolkitError(RuntimeError):
    """Raised on validation, ADB, or missing-session errors."""


@dataclasses.dataclass
class PackageEntry:
    name: str
    apk_path: str = ""
    is_third_party: bool = False
    is_disabled: bool = False


def default_runner(args: Sequence[str]) -> subprocess.CompletedProcess[str]:
    """Run an external command without invoking a shell."""
    return subprocess.run(
        list(args),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )


def validate_package_name(package: str) -> str:
    """Validate that a string is a safe Android package identifier."""
    cleaned = package.strip()
    if not cleaned or not VALID_PACKAGE_RE.fullmatch(cleaned):
        raise ToolkitError(f"Invalid Android package identifier: {package!r}")
    return cleaned


def validate_setting_action(namespace: str, key: str, value: str) -> Tuple[str, str, str]:
    """Validate Android settings put arguments against a strict allowlist."""
    ns = (namespace or "").strip()
    k = (key or "").strip()
    v = str(value).strip()
    if ns not in VALID_NAMESPACES:
        raise ToolkitError(f"Unsupported settings namespace: {namespace!r}")
    if not VALID_SETTING_KEY_RE.fullmatch(k):
        raise ToolkitError(f"Invalid settings key: {key!r}")
    if v not in SAFE_SETTING_VALUES:
        raise ToolkitError(f"Unsupported settings value (only 0/1 allowed): {value!r}")
    return ns, k, v


def run_adb(
    args: Sequence[str],
    serial: Optional[str] = None,
    runner: CommandRunner = default_runner,
) -> subprocess.CompletedProcess[str]:
    """Execute an ADB subcommand targeting an optional device serial."""
    cmd: List[str] = ["adb"]
    if serial:
        cmd.extend(["-s", serial])
    cmd.extend(args)
    return runner(cmd)


def ensure_adb_available(runner: CommandRunner = default_runner) -> None:
    """Ensure `adb` is installed and executable."""
    if runner is default_runner and shutil.which("adb") is None:
        raise ToolkitError(
            "ADB ('adb') was not found in PATH. Install Android Platform-Tools "
            "(see docs/TROUBLESHOOTING.md) and try again."
        )


def parse_adb_devices(output: str) -> List[Dict[str, str]]:
    """Parse `adb devices -l` output into device metadata dicts."""
    devices: List[Dict[str, str]] = []
    for raw_line in output.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("List of devices") or line.startswith("*"):
            continue
        parts = line.split()
        if len(parts) < 2:
            continue
        devices.append(
            {
                "serial": parts[0],
                "state": parts[1],
                "details": " ".join(parts[2:]),
            }
        )
    return devices


def select_device_serial(
    serial: Optional[str],
    runner: CommandRunner = default_runner,
) -> str:
    """Resolve and verify one authorized connected ADB device."""
    ensure_adb_available(runner)
    proc = run_adb(["devices", "-l"], runner=runner)
    if proc.returncode != 0:
        raise ToolkitError(f"Failed to query ADB devices: {proc.stderr.strip() or proc.stdout.strip()}")

    devices = parse_adb_devices(proc.stdout)
    if not devices:
        raise ToolkitError(
            "No Android device detected. Connect via USB, choose File Transfer (MTP), "
            "and enable USB Debugging in Developer Options."
        )

    if serial:
        matches = [d for d in devices if d["serial"] == serial]
        if not matches:
            raise ToolkitError(f"Requested device serial {serial!r} is not connected.")
        target = matches[0]
    else:
        ready = [d for d in devices if d["state"] == "device"]
        if len(ready) > 1:
            ids = ", ".join(d["serial"] for d in ready)
            raise ToolkitError(f"Multiple devices connected ({ids}). Pass --serial <id>.")
        target = ready[0] if ready else devices[0]

    if target["state"] == "unauthorized":
        raise ToolkitError(
            f"Device {target['serial']} is unauthorized. Unlock your phone and accept "
            "the 'Allow USB debugging?' prompt."
        )
    if target["state"] != "device":
        raise ToolkitError(f"Device {target['serial']} is in state {target['state']!r} (expected 'device').")

    return target["serial"]


def parse_battery_level(dumpsys_output: str) -> Optional[int]:
    """Extract battery level percentage from `dumpsys battery`."""
    match = re.search(r"(?m)^\s*level:\s*(\d+)\s*$", dumpsys_output)
    return int(match.group(1)) if match else None


def parse_df_data(df_output: str) -> Dict[str, str]:
    """Parse `df -h /data` output into human-readable metrics."""
    lines = [ln.strip() for ln in df_output.splitlines() if ln.strip()]
    if len(lines) < 2:
        return {}
    cols = lines[-1].split()
    if len(cols) < 5:
        return {}
    return {
        "filesystem": cols[0],
        "size": cols[1],
        "used": cols[2],
        "available": cols[3],
        "use_percent": cols[4],
    }


def parse_meminfo(meminfo_output: str) -> Dict[str, int]:
    """Extract total and available memory in MiB from `/proc/meminfo`."""
    parsed: Dict[str, int] = {}
    for key, out_key in (
        ("MemTotal", "mem_total_mb"),
        ("MemAvailable", "mem_available_mb"),
        ("MemFree", "mem_free_mb"),
    ):
        match = re.search(rf"(?m)^{key}:\s*(\d+)\s*kB", meminfo_output)
        if match:
            parsed[out_key] = round(int(match.group(1)) / 1024)
    return parsed


def parse_package_list(output: str) -> Dict[str, PackageEntry]:
    """Parse lines from `pm list packages [-f] [-u]`."""
    entries: Dict[str, PackageEntry] = {}
    for raw_line in output.splitlines():
        line = raw_line.strip()
        if not line.startswith("package:"):
            continue
        payload = line[len("package:") :]
        apk_path = ""
        pkg_name = payload
        if "=" in payload:
            # Handle APK paths safely by splitting on the last '='
            apk_path, pkg_name = payload.rsplit("=", 1)
        pkg_name = pkg_name.strip()
        if not pkg_name or not VALID_PACKAGE_RE.fullmatch(pkg_name):
            continue
        entries[pkg_name] = PackageEntry(name=pkg_name, apk_path=apk_path.strip())
    return entries


def parse_simple_package_set(output: str) -> Set[str]:
    """Parse package IDs from `pm list packages -d` or `-3`."""
    return set(parse_package_list(output).keys())


def parse_default_ime(settings_output: str) -> Optional[str]:
    """Extract package name from `settings get secure default_input_method`."""
    cleaned = settings_output.strip()
    if not cleaned or cleaned == "null":
        return None
    pkg = cleaned.split("/", 1)[0].strip()
    return pkg if VALID_PACKAGE_RE.fullmatch(pkg) else None


def parse_role_holders(role_output: str) -> Set[str]:
    """Extract package names from `cmd role get-role-holders ...`."""
    holders: Set[str] = set()
    for token in re.split(r"[\s,;]+", role_output.strip()):
        cleaned = token.strip()
        if cleaned and VALID_PACKAGE_RE.fullmatch(cleaned):
            holders.add(cleaned)
    return holders


def parse_package_dependencies(dumpsys_output: str) -> Tuple[Set[str], Set[str]]:
    """Extract `dependencies` and `neededBy` package sets from `dumpsys package <pkg>`."""
    deps: Set[str] = set()
    needed_by: Set[str] = set()
    section: Optional[str] = None
    for raw_line in dumpsys_output.splitlines():
        line = raw_line.strip()
        if line.startswith("dependencies:"):
            section = "deps"
            continue
        if line.startswith("neededBy:"):
            section = "needed"
            continue
        if ":" in line and not line.startswith("[") and not line.startswith("Package "):
            if not VALID_PACKAGE_RE.fullmatch(line.split(":", 1)[0].strip()):
                section = None
        if section and line:
            for candidate in re.findall(r"[a-zA-Z0-9_]+(?:\.[a-zA-Z0-9_]+)+", line):
                if section == "deps":
                    deps.add(candidate)
                else:
                    needed_by.add(candidate)
    return deps, needed_by


def load_rules(rules_path: Path = DEFAULT_RULES_PATH) -> Dict[str, Any]:
    """Load safety classification rules JSON."""
    if not rules_path.exists():
        raise ToolkitError(f"Rules file not found: {rules_path}")
    with rules_path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def check_critical_reason(package: str, rules: Dict[str, Any], active_defaults: Set[str]) -> Optional[str]:
    """Return a non-empty lock reason if a package is critical or an active default."""
    if package in active_defaults:
        return "Active system default (launcher, dialer, SMS, or keyboard)"

    for rule in rules.get("critical_rules", []):
        mtype = rule.get("match_type")
        patterns = rule.get("patterns", [])
        reason = rule.get("reason", "Core system component")
        if mtype == "exact" and package in patterns:
            return reason
        if mtype == "prefix" and any(package.startswith(p) for p in patterns):
            return reason
        if mtype == "regex" and any(re.search(pat, package) for pat in patterns):
            return reason
    return None


def match_package_rule(package: str, rules: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Find the first matching bloat/optional rule for a package."""
    for rule in rules.get("package_rules", []):
        mtype = rule.get("match_type", "exact")
        pattern = rule.get("pattern", "")
        if mtype == "exact" and package == pattern:
            return rule
        if mtype == "prefix" and package.startswith(pattern):
            return rule
        if mtype == "regex" and re.search(pattern, package):
            return rule
    return None


def is_internal_overlay_or_framework(pkg: PackageEntry) -> bool:
    """Identify harmless Android RRO overlays / resource APKs to keep review uncluttered."""
    name = pkg.name
    path = pkg.apk_path
    if ".overlay" in name or ".auto_generated_rro" in name or name.endswith(".res"):
        return True
    if "/overlay/" in path or "/apex/" in path:
        return True
    return False


def collect_device_info(serial: str, runner: CommandRunner = default_runner) -> Dict[str, Any]:
    """Gather read-only device properties and battery status."""
    props = {}
    for key, label in (
        ("ro.product.manufacturer", "manufacturer"),
        ("ro.product.brand", "brand"),
        ("ro.product.model", "model"),
        ("ro.build.version.release", "android_release"),
        ("ro.build.version.sdk", "sdk"),
        ("ro.build.fingerprint", "fingerprint"),
    ):
        proc = run_adb(["shell", "getprop", key], serial=serial, runner=runner)
        props[label] = proc.stdout.strip() if proc.returncode == 0 else ""

    batt_proc = run_adb(["shell", "dumpsys", "battery"], serial=serial, runner=runner)
    battery = parse_battery_level(batt_proc.stdout) if batt_proc.returncode == 0 else None
    return {
        "serial": serial,
        **props,
        "battery_percent": battery,
        "low_battery_warning": battery is not None and battery < 40,
    }


def collect_active_defaults(serial: str, runner: CommandRunner = default_runner) -> Set[str]:
    """Query active Home, Dialer, SMS role holders and default keyboard IME."""
    defaults: Set[str] = set()
    for role in ("android.app.role.HOME", "android.app.role.DIALER", "android.app.role.SMS"):
        proc = run_adb(["shell", "cmd", "role", "get-role-holders", role], serial=serial, runner=runner)
        if proc.returncode == 0:
            defaults.update(parse_role_holders(proc.stdout))

    ime_proc = run_adb(
        ["shell", "settings", "get", "secure", "default_input_method"],
        serial=serial,
        runner=runner,
    )
    if ime_proc.returncode == 0:
        ime_pkg = parse_default_ime(ime_proc.stdout)
        if ime_pkg:
            defaults.add(ime_pkg)
    return defaults


def generate_restore_scripts(
    session_dir: Path,
    undo_entries: List[Dict[str, str]],
) -> None:
    """Write idempotent PowerShell and Bash restore scripts into the session folder."""
    ps_lines = [
        "# Auto-generated restore script — Android Debloat AI",
        "$ErrorActionPreference = 'Continue'",
        "Write-Host 'Restoring packages and settings via ADB...'",
    ]
    sh_lines = [
        "#!/usr/bin/env bash",
        "set +e",
        "echo 'Restoring packages and settings via ADB...'",
    ]
    if not undo_entries:
        ps_lines.append("Write-Host 'Baseline snapshot only: no modifications recorded yet.'")
        sh_lines.append("echo 'Baseline snapshot only: no modifications recorded yet.'")
    else:
        for entry in reversed(undo_entries):
            desc = entry.get("description", entry.get("target", ""))
            ps_cmd = entry["ps_cmd"]
            sh_cmd = entry["sh_cmd"]
            ps_lines.append(f"Write-Host 'Restoring: {desc}'")
            ps_lines.append(ps_cmd)
            sh_lines.append(f"echo {shlex.quote('Restoring: ' + desc)}")
            sh_lines.append(sh_cmd)

    (session_dir / "restore.ps1").write_text("\n".join(ps_lines) + "\n", encoding="utf-8")
    (session_dir / "restore.sh").write_text("\n".join(sh_lines) + "\n", encoding="utf-8")


def make_session_dir(
    sessions_root: Path,
    brand: str,
    model: str,
) -> Path:
    """Create a sanitized timestamped session directory."""
    stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", f"{brand}_{model}".strip("_")) or "device"
    session_dir = sessions_root / f"{stamp}_{slug}"
    session_dir.mkdir(parents=True, exist_ok=True)
    return session_dir


def cmd_preflight(args: argparse.Namespace, runner: CommandRunner = default_runner) -> int:
    serial = select_device_serial(args.serial, runner=runner)
    info = collect_device_info(serial, runner=runner)
    print(json.dumps(info, indent=2))
    return 0


def cmd_snapshot(args: argparse.Namespace, runner: CommandRunner = default_runner) -> int:
    serial = select_device_serial(args.serial, runner=runner)
    info = collect_device_info(serial, runner=runner)

    all_proc = run_adb(["shell", "pm", "list", "packages", "-f"], serial=serial, runner=runner)
    if all_proc.returncode != 0:
        raise ToolkitError("Failed to list installed packages via `pm list packages -f`.")
    packages = parse_package_list(all_proc.stdout)

    disabled_proc = run_adb(["shell", "pm", "list", "packages", "-d"], serial=serial, runner=runner)
    disabled_set = parse_simple_package_set(disabled_proc.stdout) if disabled_proc.returncode == 0 else set()

    third_proc = run_adb(["shell", "pm", "list", "packages", "-3"], serial=serial, runner=runner)
    third_set = parse_simple_package_set(third_proc.stdout) if third_proc.returncode == 0 else set()

    for pkg_name, entry in packages.items():
        entry.is_disabled = pkg_name in disabled_set
        entry.is_third_party = pkg_name in third_set or entry.apk_path.startswith("/data/")

    active_defaults = collect_active_defaults(serial, runner=runner)

    df_proc = run_adb(["shell", "df", "-h", "/data"], serial=serial, runner=runner)
    mem_proc = run_adb(["shell", "cat", "/proc/meminfo"], serial=serial, runner=runner)

    session_dir = make_session_dir(
        Path(args.sessions_dir),
        info.get("brand") or info.get("manufacturer") or "android",
        info.get("model") or serial,
    )

    manifest = {
        "schema_version": 1,
        "session_id": session_dir.name,
        "created_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "device": {
            **info,
            "total_packages": len(packages),
            "third_party_packages": sum(1 for p in packages.values() if p.is_third_party),
            "disabled_packages": len(disabled_set),
        },
        "baseline_metrics": {
            "storage": parse_df_data(df_proc.stdout) if df_proc.returncode == 0 else {},
            "memory": parse_meminfo(mem_proc.stdout) if mem_proc.returncode == 0 else {},
        },
        "active_defaults": sorted(active_defaults),
        "packages": [dataclasses.asdict(p) for p in sorted(packages.values(), key=lambda x: x.name)],
    }

    (session_dir / "baseline_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    (session_dir / "packages_dump.txt").write_text(all_proc.stdout, encoding="utf-8")
    generate_restore_scripts(session_dir, [])

    print(json.dumps({"session_dir": str(session_dir), "device": manifest["device"]}, indent=2))
    return 0


def classify_packages(
    packages: Dict[str, PackageEntry],
    rules: Dict[str, Any],
    active_defaults: Set[str],
    device_meta: Dict[str, Any],
    dependency_protected: Optional[Set[str]] = None,
    include_all_unknowns: bool = False,
) -> Dict[str, Any]:
    """Classify installed packages conservatively without mutating anything."""
    installed_names = set(packages.keys())
    has_play_store = "com.android.vending" in installed_names
    protected_deps = dependency_protected or set()

    items: List[Dict[str, Any]] = []
    critical_locked: List[Dict[str, str]] = []
    counters = {"S": 0, "O": 0, "B": 0, "U": 0}

    for pkg_name in sorted(installed_names):
        entry = packages[pkg_name]
        crit_reason = check_critical_reason(pkg_name, rules, active_defaults)
        if crit_reason:
            critical_locked.append({"package": pkg_name, "reason": crit_reason})
            continue
        if pkg_name in protected_deps:
            critical_locked.append({"package": pkg_name, "reason": "Dependency of a kept/critical package"})
            continue

        rule = match_package_rule(pkg_name, rules)
        if rule:
            tier = rule["tier"]
            action = rule["action"]
            warning = ""
            preselected = bool(rule.get("preselected", False))

            if rule.get("requires_play_store") and not has_play_store:
                warning = (
                    "Google Play Store was not detected on this device; keep this app store "
                    "unless you install an alternate store first."
                )
                action = "restrict"
                preselected = False

            soft_deps = [d for d in rule.get("soft_dependents", []) if d in installed_names]
            if soft_deps:
                warning = (
                    f"Installed companion app(s) ({', '.join(soft_deps)}) may rely on this store; "
                    "downgraded recommendation to background/notification mute."
                )
                action = "restrict"
                preselected = False

            prefix = "S" if tier == "SAFE_REMOVE" else "O"
            counters[prefix] += 1
            items.append(
                {
                    "id": f"{prefix}{counters[prefix]}",
                    "tier": tier,
                    "category": rule.get("category", "bloat"),
                    "action": action,
                    "preselected": preselected,
                    "title": rule.get("title", pkg_name),
                    "package": pkg_name,
                    "description": rule.get("description", ""),
                    "impact": rule.get("impact", ""),
                    "warning": warning,
                    "is_disabled": entry.is_disabled,
                }
            )
            continue

        if entry.is_third_party and any(re.search(pat, pkg_name) for pat in rules.get("restrict_bg_keywords", [])):
            counters["B"] += 1
            items.append(
                {
                    "id": f"B{counters['B']}",
                    "tier": "RESTRICT_BG",
                    "category": "background_battery",
                    "action": "restrict",
                    "preselected": False,
                    "title": pkg_name,
                    "package": pkg_name,
                    "description": "User-installed app matching shopping/food/travel/entertainment pattern.",
                    "impact": "Stays installed and usable on demand, but background wakeups are restricted.",
                    "warning": "",
                    "is_disabled": entry.is_disabled,
                }
            )
            continue

        if include_all_unknowns and not is_internal_overlay_or_framework(entry):
            counters["U"] += 1
            items.append(
                {
                    "id": f"U{counters['U']}",
                    "tier": "REVIEW_NEEDED",
                    "category": "unclassified",
                    "action": "disable",
                    "preselected": False,
                    "title": pkg_name,
                    "package": pkg_name,
                    "description": f"Unclassified package ({entry.apk_path or 'unknown path'}). Inspect before removing.",
                    "impact": "Unknown—inspect via `dumpsys package` before taking action.",
                    "warning": "Unverified package: confirm purpose before approving.",
                    "is_disabled": entry.is_disabled,
                }
            )

    for tweak in rules.get("system_tweaks", []):
        items.append(
            {
                "id": tweak["id"],
                "tier": "TWEAK",
                "category": "system_tweak",
                "action": "setting",
                "preselected": False,
                "title": tweak["title"],
                "namespace": tweak["namespace"],
                "key": tweak["key"],
                "target_value": tweak["target_value"],
                "description": tweak["description"],
                "impact": tweak["impact"],
                "warning": "",
            }
        )

    return {
        "schema_version": 1,
        "device": device_meta,
        "stats": {
            "total_packages": len(packages),
            "critical_locked": len(critical_locked),
            "candidates_found": len(items),
        },
        "critical_locked": critical_locked,
        "items": items,
    }


def cmd_analyze(args: argparse.Namespace, runner: CommandRunner = default_runner) -> int:
    rules = load_rules(Path(args.rules))
    if args.packages_file:
        pkg_path = Path(args.packages_file)
        if not pkg_path.exists():
            raise ToolkitError(f"Packages file not found: {pkg_path}")
        packages = parse_package_list(pkg_path.read_text(encoding="utf-8", errors="replace"))
        for entry in packages.values():
            if entry.apk_path.startswith("/data/"):
                entry.is_third_party = True
        device_meta = {
            "brand": args.brand or "Offline",
            "model": args.model or "Package Dump",
            "total_packages": len(packages),
        }
        session_dir = Path(args.session) if args.session else make_session_dir(
            Path(args.sessions_dir), device_meta["brand"], device_meta["model"]
        )
        active_defaults: Set[str] = set()
        dep_protected: Set[str] = set()
    else:
        if not args.session:
            raise ToolkitError("Provide either --session <dir> or --packages-file <file>.")
        session_dir = Path(args.session)
        manifest_path = session_dir / "baseline_manifest.json"
        if not manifest_path.exists():
            raise ToolkitError(f"baseline_manifest.json not found in {session_dir}")
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        packages = {
            item["name"]: PackageEntry(**item) for item in manifest.get("packages", [])
        }
        active_defaults = set(manifest.get("active_defaults", []))
        device_meta = manifest.get("device", {})
        dep_protected = set()
        if args.check_deps and device_meta.get("serial"):
            serial = device_meta["serial"]
            for pkg_name in list(packages):
                if match_package_rule(pkg_name, rules):
                    proc = run_adb(["shell", "dumpsys", "package", pkg_name], serial=serial, runner=runner)
                    if proc.returncode == 0:
                        _deps, needed = parse_package_dependencies(proc.stdout)
                        # Protect candidate if any kept non-bloat installed package needs it
                        for consumer in needed:
                            if consumer in packages and not match_package_rule(consumer, rules):
                                dep_protected.add(pkg_name)

    analysis = classify_packages(
        packages=packages,
        rules=rules,
        active_defaults=active_defaults,
        device_meta=device_meta,
        dependency_protected=dep_protected,
        include_all_unknowns=bool(args.include_all_unknowns),
    )
    analysis["session_id"] = session_dir.name
    (session_dir / "analysis.json").write_text(json.dumps(analysis, indent=2), encoding="utf-8")
    print(json.dumps({"session_dir": str(session_dir), "stats": analysis["stats"]}, indent=2))
    return 0


def safe_json_for_html(data: Any) -> str:
    """Serialize JSON safely for direct embedding inside a `<script>` block."""
    raw = json.dumps(data, ensure_ascii=False)
    return (
        raw.replace("&", "\\u0026")
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("/", "\\/")
    )


def render_review_markdown(analysis: Dict[str, Any]) -> str:
    """Build a human-readable Markdown review table from analysis output."""
    device = analysis.get("device", {})
    lines = [
        "# Android Debloat AI — Review Plan",
        "",
        f"- **Device**: {device.get('brand', 'Unknown')} {device.get('model', '')}".strip(),
        f"- **Android**: {device.get('android_release', 'N/A')} (SDK {device.get('sdk', 'N/A')})",
        f"- **Total Packages**: {analysis.get('stats', {}).get('total_packages', 0)}",
        f"- **Protected Core Locked**: {analysis.get('stats', {}).get('critical_locked', 0)}",
        "",
        "Nothing has been modified yet. Reply with the exact IDs you approve (e.g., `S1, S2, O1`) or download `approved_plan.json` from `review.html`.",
        "",
        "| ID | Tier | Action | Title | Target | Impact / Notes |",
        "|---|---|---|---|---|---|",
    ]
    for item in analysis.get("items", []):
        target = item.get("package") or item.get("key") or ""
        impact = item.get("warning") or item.get("impact") or item.get("description") or ""
        safe_impact = impact.replace("|", "\\|").replace("\n", " ")
        safe_title = str(item.get("title", "")).replace("|", "\\|")
        lines.append(
            f"| {item['id']} | {item['tier']} | {item['action']} | {safe_title} | `{target}` | {safe_impact} |"
        )
    lines.append("")
    return "\n".join(lines)


def cmd_build_review(args: argparse.Namespace) -> int:
    session_dir = Path(args.session)
    analysis_path = session_dir / "analysis.json"
    if not analysis_path.exists():
        raise ToolkitError(f"analysis.json not found in {session_dir}. Run `analyze` first.")
    analysis = json.loads(analysis_path.read_text(encoding="utf-8"))

    template_path = Path(args.template)
    if not template_path.exists():
        raise ToolkitError(f"Review template not found: {template_path}")
    template_html = template_path.read_text(encoding="utf-8")
    if "__REVIEW_DATA_JSON__" not in template_html:
        raise ToolkitError("Template is missing __REVIEW_DATA_JSON__ placeholder.")

    rendered_html = template_html.replace("__REVIEW_DATA_JSON__", safe_json_for_html(analysis))
    (session_dir / "review.html").write_text(rendered_html, encoding="utf-8")
    (session_dir / "review.md").write_text(render_review_markdown(analysis), encoding="utf-8")

    print(
        json.dumps(
            {
                "review_html": str(session_dir / "review.html"),
                "review_md": str(session_dir / "review.md"),
            },
            indent=2,
        )
    )
    return 0


def resolve_plan_actions(
    session_dir: Path,
    plan_path: Optional[Path],
    ids_arg: Optional[str],
) -> Tuple[List[Dict[str, Any]], str]:
    """Load approved actions from either approved_plan.json or comma-separated IDs."""
    if plan_path:
        if not plan_path.exists():
            raise ToolkitError(f"Plan file not found: {plan_path}")
        plan = json.loads(plan_path.read_text(encoding="utf-8"))
        return list(plan.get("actions", [])), plan.get("refusal_fallback", "disable")

    if ids_arg:
        analysis_path = session_dir / "analysis.json"
        if not analysis_path.exists():
            raise ToolkitError(f"analysis.json not found in {session_dir}")
        analysis = json.loads(analysis_path.read_text(encoding="utf-8"))
        wanted = {tok.strip() for tok in ids_arg.split(",") if tok.strip()}
        matched = [item for item in analysis.get("items", []) if item.get("id") in wanted]
        if not matched:
            raise ToolkitError("None of the supplied IDs matched items in analysis.json.")
        return matched, "disable"

    raise ToolkitError("Provide either --plan <approved_plan.json> or --ids <ID1,ID2,...>.")


def build_undo_entry_for_package(pkg: str, applied_mode: str) -> Dict[str, str]:
    """Generate exact PowerShell and Bash restore commands for a package action."""
    if applied_mode == "uninstall":
        cmd = f"adb shell cmd package install-existing {pkg}"
    elif applied_mode == "disable":
        cmd = f"adb shell pm enable --user 0 {pkg}"
    else:
        cmd = (
            f"adb shell cmd appops set {pkg} RUN_ANY_IN_BACKGROUND allow && "
            f"adb shell cmd appops set {pkg} RUN_IN_BACKGROUND allow && "
            f"adb shell am set-standby-bucket {pkg} active"
        )
    if applied_mode == "restrict":
        ps_cmd = (
            f"adb shell cmd appops set {pkg} RUN_ANY_IN_BACKGROUND allow; "
            f"adb shell cmd appops set {pkg} RUN_IN_BACKGROUND allow; "
            f"adb shell am set-standby-bucket {pkg} active"
        )
    else:
        ps_cmd = cmd
    return {
        "kind": "package",
        "target": pkg,
        "applied_mode": applied_mode,
        "description": f"{pkg} ({applied_mode})",
        "ps_cmd": ps_cmd,
        "sh_cmd": cmd,
    }


def apply_single_package(
    serial: str,
    pkg: str,
    requested_action: str,
    refusal_fallback: str,
    execute: bool,
    runner: CommandRunner,
) -> Dict[str, Any]:
    """Apply or preview one package action using the conservative refusal ladder."""
    if requested_action == "uninstall":
        cmd = ["shell", "pm", "uninstall", "--user", "0", pkg]
        if not execute:
            return {"package": pkg, "status": "dry_run", "planned_action": "uninstall", "cmd": cmd}
        res = run_adb(cmd, serial=serial, runner=runner)
        if res.returncode == 0 and "Success" in res.stdout:
            return {"package": pkg, "status": "applied", "applied_mode": "uninstall"}
        if refusal_fallback == "skip":
            return {"package": pkg, "status": "refused", "detail": (res.stdout + res.stderr).strip()}
        dis = run_adb(["shell", "pm", "disable-user", "--user", "0", pkg], serial=serial, runner=runner)
        if dis.returncode == 0 and "disabled" in (dis.stdout + dis.stderr).lower():
            return {"package": pkg, "status": "fallback_disabled", "applied_mode": "disable"}
        if refusal_fallback == "restrict":
            r1 = run_adb(["shell", "cmd", "appops", "set", pkg, "RUN_ANY_IN_BACKGROUND", "ignore"], serial=serial, runner=runner)
            r2 = run_adb(["shell", "cmd", "appops", "set", pkg, "RUN_IN_BACKGROUND", "ignore"], serial=serial, runner=runner)
            run_adb(["shell", "am", "set-standby-bucket", pkg, "restricted"], serial=serial, runner=runner)
            if r1.returncode == 0 or r2.returncode == 0:
                return {"package": pkg, "status": "fallback_restricted", "applied_mode": "restrict"}
        return {"package": pkg, "status": "refused", "detail": (res.stdout + res.stderr).strip()}

    if requested_action == "disable":
        cmd = ["shell", "pm", "disable-user", "--user", "0", pkg]
        if not execute:
            return {"package": pkg, "status": "dry_run", "planned_action": "disable", "cmd": cmd}
        dis = run_adb(cmd, serial=serial, runner=runner)
        if dis.returncode == 0 and "disabled" in (dis.stdout + dis.stderr).lower():
            return {"package": pkg, "status": "applied", "applied_mode": "disable"}
        if refusal_fallback == "restrict":
            r1 = run_adb(["shell", "cmd", "appops", "set", pkg, "RUN_ANY_IN_BACKGROUND", "ignore"], serial=serial, runner=runner)
            run_adb(["shell", "cmd", "appops", "set", pkg, "RUN_IN_BACKGROUND", "ignore"], serial=serial, runner=runner)
            run_adb(["shell", "am", "set-standby-bucket", pkg, "restricted"], serial=serial, runner=runner)
            if r1.returncode == 0:
                return {"package": pkg, "status": "fallback_restricted", "applied_mode": "restrict"}
        return {"package": pkg, "status": "refused", "detail": (dis.stdout + dis.stderr).strip()}

    if requested_action == "restrict":
        cmds = [
            ["shell", "cmd", "appops", "set", pkg, "RUN_ANY_IN_BACKGROUND", "ignore"],
            ["shell", "cmd", "appops", "set", pkg, "RUN_IN_BACKGROUND", "ignore"],
            ["shell", "am", "set-standby-bucket", pkg, "restricted"],
        ]
        if not execute:
            return {"package": pkg, "status": "dry_run", "planned_action": "restrict", "cmd": cmds}
        ok = True
        for c in cmds:
            r = run_adb(c, serial=serial, runner=runner)
            if r.returncode != 0:
                ok = False
        return {"package": pkg, "status": "applied" if ok else "partial_restrict", "applied_mode": "restrict"}

    raise ToolkitError(f"Unsupported package action: {requested_action!r}")


def cmd_apply(args: argparse.Namespace, runner: CommandRunner = default_runner) -> int:
    session_dir = Path(args.session)
    if not session_dir.exists():
        raise ToolkitError(f"Session directory not found: {session_dir}")

    rules = load_rules(Path(args.rules))
    manifest_path = session_dir / "baseline_manifest.json"
    active_defaults: Set[str] = set()
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        active_defaults = set(manifest.get("active_defaults", []))

    actions, refusal_fallback = resolve_plan_actions(
        session_dir,
        Path(args.plan) if args.plan else None,
        args.ids,
    )
    if args.fallback:
        refusal_fallback = args.fallback

    execute = bool(args.execute)
    serial = select_device_serial(args.serial, runner=runner) if execute else (args.serial or "DRY_RUN")

    results: List[Dict[str, Any]] = []
    undo_entries: List[Dict[str, str]] = []
    applied_file = session_dir / "applied_actions.json"
    if applied_file.exists():
        undo_entries = json.loads(applied_file.read_text(encoding="utf-8")).get("undo_entries", [])

    for action in actions:
        act_type = action.get("action")
        if act_type == "setting":
            ns, key, val = validate_setting_action(
                action.get("namespace", ""), action.get("key", ""), action.get("target_value", "")
            )
            if not execute:
                results.append({"setting": f"{ns}.{key}", "status": "dry_run", "target_value": val})
                continue
            prev_proc = run_adb(["shell", "settings", "get", ns, key], serial=serial, runner=runner)
            prev_val = prev_proc.stdout.strip() if prev_proc.returncode == 0 else "null"
            put_proc = run_adb(["shell", "settings", "put", ns, key, val], serial=serial, runner=runner)
            if put_proc.returncode == 0:
                undo_cmd = (
                    f"adb shell settings delete {ns} {key}"
                    if prev_val in ("", "null")
                    else f"adb shell settings put {ns} {key} {shlex.quote(prev_val)}"
                )
                undo_entries.append(
                    {
                        "kind": "setting",
                        "target": f"{ns}.{key}",
                        "previous_value": prev_val,
                        "description": f"setting {ns} {key} -> {prev_val}",
                        "ps_cmd": undo_cmd,
                        "sh_cmd": undo_cmd,
                    }
                )
                results.append({"setting": f"{ns}.{key}", "status": "applied", "previous_value": prev_val, "new_value": val})
            else:
                results.append({"setting": f"{ns}.{key}", "status": "refused"})
            continue

        pkg = validate_package_name(action.get("package") or "")
        crit_reason = check_critical_reason(pkg, rules, active_defaults)
        if crit_reason:
            results.append({"package": pkg, "status": "blocked_critical", "reason": crit_reason})
            continue

        if execute:
            # Write prospective restore command before touching device state
            prospective_mode = act_type if act_type in ("uninstall", "disable", "restrict") else "disable"
            prospective_entry = build_undo_entry_for_package(pkg, prospective_mode)
            generate_restore_scripts(session_dir, undo_entries + [prospective_entry])

        res = apply_single_package(serial, pkg, act_type, refusal_fallback, execute, runner)
        results.append(res)
        if execute:
            if res.get("applied_mode"):
                undo_entries.append(build_undo_entry_for_package(pkg, res["applied_mode"]))
            generate_restore_scripts(session_dir, undo_entries)

    if execute:
        generate_restore_scripts(session_dir, undo_entries)
        applied_file.write_text(
            json.dumps(
                {
                    "updated_at": dt.datetime.now(dt.timezone.utc).isoformat(),
                    "results": results,
                    "undo_entries": undo_entries,
                },
                indent=2,
            ),
            encoding="utf-8",
        )

    print(json.dumps({"execute": execute, "results": results}, indent=2))
    return 0


def cmd_undo(args: argparse.Namespace, runner: CommandRunner = default_runner) -> int:
    session_dir = Path(args.session)
    applied_file = session_dir / "applied_actions.json"
    if not applied_file.exists():
        raise ToolkitError(f"No applied_actions.json found in {session_dir}; nothing to undo.")

    data = json.loads(applied_file.read_text(encoding="utf-8"))
    undo_entries = list(reversed(data.get("undo_entries", [])))
    execute = bool(args.execute)
    serial = select_device_serial(args.serial, runner=runner) if execute else (args.serial or "DRY_RUN")

    outcomes: List[Dict[str, Any]] = []
    for entry in undo_entries:
        kind = entry.get("kind")
        if kind == "package":
            pkg = validate_package_name(entry["target"])
            mode = entry["applied_mode"]
            if mode == "uninstall":
                cmds = [["shell", "cmd", "package", "install-existing", pkg]]
            elif mode == "disable":
                cmds = [["shell", "pm", "enable", "--user", "0", pkg]]
            else:
                cmds = [
                    ["shell", "cmd", "appops", "set", pkg, "RUN_ANY_IN_BACKGROUND", "allow"],
                    ["shell", "cmd", "appops", "set", pkg, "RUN_IN_BACKGROUND", "allow"],
                    ["shell", "am", "set-standby-bucket", pkg, "active"],
                ]
        elif kind == "setting":
            ns, key = entry["target"].split(".", 1)
            prev = entry.get("previous_value", "null")
            if prev in ("", "null"):
                cmds = [["shell", "settings", "delete", ns, key]]
            else:
                cmds = [["shell", "settings", "put", ns, key, prev]]
        else:
            continue

        if not execute:
            outcomes.append({"target": entry["target"], "status": "dry_run", "cmds": cmds})
            continue

        ok = True
        for cmd in cmds:
            res = run_adb(cmd, serial=serial, runner=runner)
            if res.returncode != 0:
                ok = False
        outcomes.append({"target": entry["target"], "status": "restored" if ok else "failed"})

    print(json.dumps({"execute": execute, "outcomes": outcomes}, indent=2))
    return 0


def cmd_verify(args: argparse.Namespace, runner: CommandRunner = default_runner) -> int:
    session_dir = Path(args.session)
    manifest_path = session_dir / "baseline_manifest.json"
    if not manifest_path.exists():
        raise ToolkitError(f"baseline_manifest.json not found in {session_dir}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    serial = select_device_serial(args.serial or manifest["device"].get("serial"), runner=runner)
    if args.reboot:
        run_adb(["reboot"], serial=serial, runner=runner)
        run_adb(["wait-for-device"], serial=serial, runner=runner)
        for _ in range(45):
            boot = run_adb(["shell", "getprop", "sys.boot_completed"], serial=serial, runner=runner)
            if boot.stdout.strip() == "1":
                break
            time.sleep(2)

    all_proc = run_adb(["shell", "pm", "list", "packages", "-f"], serial=serial, runner=runner)
    disabled_proc = run_adb(["shell", "pm", "list", "packages", "-d"], serial=serial, runner=runner)
    df_proc = run_adb(["shell", "df", "-h", "/data"], serial=serial, runner=runner)
    mem_proc = run_adb(["shell", "cat", "/proc/meminfo"], serial=serial, runner=runner)

    after_pkgs = parse_package_list(all_proc.stdout) if all_proc.returncode == 0 else {}
    after_disabled = parse_simple_package_set(disabled_proc.stdout) if disabled_proc.returncode == 0 else set()
    after_storage = parse_df_data(df_proc.stdout) if df_proc.returncode == 0 else {}
    after_mem = parse_meminfo(mem_proc.stdout) if mem_proc.returncode == 0 else {}

    re_enabled: List[str] = []
    applied_file = session_dir / "applied_actions.json"
    if applied_file.exists():
        applied_data = json.loads(applied_file.read_text(encoding="utf-8"))
        for item in applied_data.get("results", []):
            pkg = item.get("package")
            mode = item.get("applied_mode")
            if not pkg:
                continue
            if mode == "disable" and pkg in after_pkgs and pkg not in after_disabled:
                re_enabled.append(pkg)
            elif mode == "uninstall" and pkg in after_pkgs:
                re_enabled.append(pkg)

    before_storage = manifest.get("baseline_metrics", {}).get("storage", {})
    before_mem = manifest.get("baseline_metrics", {}).get("memory", {})
    report_lines = [
        "# Android Debloat AI — Verification Report",
        "",
        f"- **Device**: {manifest['device'].get('brand', '')} {manifest['device'].get('model', '')}",
        f"- **Baseline Packages**: {manifest['device'].get('total_packages', 'N/A')}",
        f"- **Baseline Disabled**: {manifest['device'].get('disabled_packages', 'N/A')}",
        f"- **Post-Check Disabled**: {len(after_disabled)}",
        f"- **Storage Available (Before -> After)**: {before_storage.get('available', 'N/A')} -> {after_storage.get('available', 'N/A')}",
        f"- **Free/Available RAM (Before -> After)**: {before_mem.get('mem_available_mb', 'N/A')} MB -> {after_mem.get('mem_available_mb', 'N/A')} MB",
        f"- **Packages Re-Enabled After Reboot**: {', '.join(re_enabled) if re_enabled else 'None'}",
        "",
        "## Manual Sanity Checklist",
        "- [ ] Screen unlock (PIN / fingerprint / face unlock)",
        "- [ ] Outgoing/incoming calls and SMS",
        "- [ ] Mobile data, Wi-Fi, and Bluetooth",
        "- [ ] Camera & notifications",
        "- [ ] Turn **USB debugging** OFF in Developer options",
    ]
    report_path = session_dir / "report.md"
    report_path.write_text("\n".join(report_lines) + "\n", encoding="utf-8")
    print(json.dumps({"report_md": str(report_path), "re_enabled": re_enabled}, indent=2))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="debloat_toolkit",
        description="Safe, reversible Android ADB debloating & offline review toolkit.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_pre = sub.add_parser("preflight", help="Check ADB connection, device info, and battery.")
    p_pre.add_argument("--serial", help="Target ADB device serial.")

    p_snap = sub.add_parser("snapshot", help="Save read-only baseline metrics and auto-undo scripts.")
    p_snap.add_argument("--serial", help="Target ADB device serial.")
    p_snap.add_argument("--sessions-dir", default=str(DEFAULT_SESSIONS_DIR))

    p_ana = sub.add_parser("analyze", help="Classify packages conservatively.")
    p_ana.add_argument("--session", help="Session directory containing baseline_manifest.json.")
    p_ana.add_argument("--packages-file", help="Offline `pm list packages` dump file.")
    p_ana.add_argument("--brand", help="Brand label when using --packages-file.")
    p_ana.add_argument("--model", help="Model label when using --packages-file.")
    p_ana.add_argument("--rules", default=str(DEFAULT_RULES_PATH))
    p_ana.add_argument("--sessions-dir", default=str(DEFAULT_SESSIONS_DIR))
    p_ana.add_argument("--check-deps", action="store_true", help="Inspect live `dumpsys package` dependencies via ADB.")
    p_ana.add_argument("--include-all-unknowns", action="store_true", help="Include unclassified non-overlay apps in REVIEW_NEEDED.")

    p_rev = sub.add_parser("build-review", help="Render review.html and review.md for a session.")
    p_rev.add_argument("--session", required=True)
    p_rev.add_argument("--template", default=str(DEFAULT_TEMPLATE_PATH))

    p_app = sub.add_parser("apply", help="Preview (default) or execute an approved plan.")
    p_app.add_argument("--session", required=True)
    p_app.add_argument("--plan", help="Path to approved_plan.json exported from review.html.")
    p_app.add_argument("--ids", help="Comma-separated approved IDs from analysis.json.")
    p_app.add_argument("--fallback", choices=("disable", "restrict", "skip"))
    p_app.add_argument("--rules", default=str(DEFAULT_RULES_PATH))
    p_app.add_argument("--serial")
    p_app.add_argument("--execute", action="store_true", help="Actually execute ADB mutations (omit for dry-run).")

    p_undo = sub.add_parser("undo", help="Preview (default) or execute rollback of applied changes.")
    p_undo.add_argument("--session", required=True)
    p_undo.add_argument("--serial")
    p_undo.add_argument("--execute", action="store_true", help="Actually execute ADB restore commands.")

    p_ver = sub.add_parser("verify", help="Optionally reboot, verify persistence, and write report.md.")
    p_ver.add_argument("--session", required=True)
    p_ver.add_argument("--serial")
    p_ver.add_argument("--reboot", action="store_true", help="Reboot device once and wait for sys.boot_completed=1.")

    return parser


def main(argv: Optional[Sequence[str]] = None, runner: CommandRunner = default_runner) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    handlers = {
        "preflight": lambda a: cmd_preflight(a, runner=runner),
        "snapshot": lambda a: cmd_snapshot(a, runner=runner),
        "analyze": lambda a: cmd_analyze(a, runner=runner),
        "build-review": cmd_build_review,
        "apply": lambda a: cmd_apply(a, runner=runner),
        "undo": lambda a: cmd_undo(a, runner=runner),
        "verify": lambda a: cmd_verify(a, runner=runner),
    }
    try:
        return handlers[args.command](args)
    except ToolkitError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
