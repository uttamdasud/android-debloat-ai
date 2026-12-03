"""Unit tests for Android Debloat AI toolkit (zero external dependencies)."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Dict, List, Sequence

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import debloat_toolkit as dt  # noqa: E402


class FakeAdbEnvironment:
    """Deterministic fake ADB runner simulating multi-brand Android responses."""

    def __init__(self, packages_stdout: str, props: Dict[str, str] | None = None) -> None:
        self.commands: List[List[str]] = []
        self.packages_stdout = packages_stdout
        self.disabled: set[str] = set()
        self.uninstalled: set[str] = set()
        self.refuse_uninstall: set[str] = set()
        self.refuse_disable: set[str] = set()
        self.settings: Dict[tuple[str, str], str] = {
            ("secure", "default_input_method"): "com.google.android.inputmethod.latin/.LatinIME",
            ("global", "wifi_scan_always_enabled"): "1",
        }
        self.props = props or {
            "ro.product.manufacturer": "Xiaomi",
            "ro.product.brand": "Redmi",
            "ro.product.model": "Note Test",
            "ro.build.version.release": "15",
            "ro.build.version.sdk": "35",
            "ro.build.fingerprint": "Redmi/test/35",
        }

    def __call__(self, args: Sequence[str]) -> subprocess.CompletedProcess[str]:
        cmd = list(args)
        self.commands.append(cmd)

        def ok(stdout: str = "") -> subprocess.CompletedProcess[str]:
            return subprocess.CompletedProcess(cmd, 0, stdout=stdout, stderr="")

        def fail(stderr: str = "Error") -> subprocess.CompletedProcess[str]:
            return subprocess.CompletedProcess(cmd, 1, stdout="", stderr=stderr)

        if cmd == ["adb", "devices", "-l"]:
            return ok("List of devices attached\nFAKE123456\tdevice product:test model:Note_Test\n")

        # Strip ['adb', '-s', serial]
        sub = cmd[3:] if len(cmd) >= 3 and cmd[1] == "-s" else cmd[1:]

        if sub == ["reboot"] or sub == ["wait-for-device"]:
            return ok("")
        if sub[:2] == ["shell", "getprop"]:
            key = sub[2]
            if key == "sys.boot_completed":
                return ok("1\n")
            return ok(self.props.get(key, "") + "\n")
        if sub == ["shell", "dumpsys", "battery"]:
            return ok("Current Battery Service state:\n  level: 82\n")
        if sub == ["shell", "df", "-h", "/data"]:
            return ok("Filesystem Size Used Avail Use% Mounted on\n/dev/block/dm-5 110G 42G 68G 38% /data\n")
        if sub == ["shell", "cat", "/proc/meminfo"]:
            return ok("MemTotal:        8192000 kB\nMemFree:         1024000 kB\nMemAvailable:    3584000 kB\n")
        if sub == ["shell", "pm", "list", "packages", "-f"]:
            lines = [
                ln for ln in self.packages_stdout.splitlines()
                if ln.strip() and ln.rsplit("=", 1)[-1].strip() not in self.uninstalled
            ]
            return ok("\n".join(lines) + "\n")
        if sub == ["shell", "pm", "list", "packages", "-d"]:
            return ok("".join(f"package:{p}\n" for p in sorted(self.disabled)))
        if sub == ["shell", "pm", "list", "packages", "-3"]:
            return ok("package:com.amazon.mShop.android.shopping\npackage:com.whatsapp\n")
        if sub[:4] == ["shell", "cmd", "role", "get-role-holders"]:
            role = sub[4]
            if role.endswith("HOME"):
                return ok("com.miui.home\n")
            if role.endswith("DIALER"):
                return ok("com.google.android.dialer\n")
            if role.endswith("SMS"):
                return ok("com.google.android.apps.messaging\n")
            return ok("")
        if sub[:4] == ["shell", "settings", "get", "secure"] and sub[4] == "default_input_method":
            return ok(self.settings.get(("secure", "default_input_method"), "null") + "\n")
        if sub[:3] == ["shell", "settings", "get"]:
            return ok(self.settings.get((sub[3], sub[4]), "null") + "\n")
        if sub[:3] == ["shell", "settings", "put"]:
            self.settings[(sub[3], sub[4])] = sub[5]
            return ok("")
        if sub[:3] == ["shell", "settings", "delete"]:
            self.settings.pop((sub[3], sub[4]), None)
            return ok("")
        if sub[:5] == ["shell", "pm", "uninstall", "--user", "0"]:
            pkg = sub[5]
            if pkg in self.refuse_uninstall:
                return fail("Failure [DELETE_FAILED_INTERNAL_ERROR]")
            self.uninstalled.add(pkg)
            return ok("Success\n")
        if sub[:5] == ["shell", "pm", "disable-user", "--user", "0"]:
            pkg = sub[5]
            if pkg in self.refuse_disable:
                return fail("SecurityException: Cannot disable package")
            self.disabled.add(pkg)
            return ok(f"Package {pkg} new state: disabled-user\n")
        if sub[:5] == ["shell", "pm", "enable", "--user", "0"]:
            self.disabled.discard(sub[5])
            return ok(f"Package {sub[5]} new state: enabled\n")
        if sub[:4] == ["shell", "cmd", "package", "install-existing"]:
            self.uninstalled.discard(sub[4])
            return ok(f"Package {sub[4]} installed for user: 0\n")
        if sub[:3] == ["shell", "cmd", "appops"] or sub[:3] == ["shell", "am", "set-standby-bucket"]:
            return ok("")
        if sub[:3] == ["shell", "dumpsys", "package"]:
            return ok("Package [test]\n  dependencies:\n  neededBy:\n")
        return fail(f"Unhandled fake cmd: {cmd}")


class ValidationAndParserTests(unittest.TestCase):
    def test_validate_package_name_blocks_injection(self) -> None:
        self.assertEqual(dt.validate_package_name("com.miui.msa.global"), "com.miui.msa.global")
        self.assertEqual(dt.validate_package_name("android"), "android")
        for bad in ("com.foo; rm -rf /", "com.foo && id", "../etc/passwd", "", "foo bar"):
            with self.assertRaises(dt.ToolkitError):
                dt.validate_package_name(bad)

    def test_validate_setting_action_allowlist(self) -> None:
        self.assertEqual(
            dt.validate_setting_action("global", "wifi_scan_always_enabled", "0"),
            ("global", "wifi_scan_always_enabled", "0"),
        )
        with self.assertRaises(dt.ToolkitError):
            dt.validate_setting_action("invalid_ns", "wifi_scan_always_enabled", "0")
        with self.assertRaises(dt.ToolkitError):
            dt.validate_setting_action("global", "wifi_scan_always_enabled", "99; reboot")

    def test_parsers(self) -> None:
        devs = dt.parse_adb_devices("List of devices attached\nABC123\tdevice model:Pixel\nXYZ\tunauthorized\n")
        self.assertEqual(len(devs), 2)
        self.assertEqual(devs[0]["serial"], "ABC123")
        self.assertEqual(devs[1]["state"], "unauthorized")

        pkgs = dt.parse_package_list(
            "package:/system/priv-app/SystemUI/SystemUI.apk=com.android.systemui\n"
            "package:/data/app/==/com.foo-1/base.apk=com.example.foo\n"
        )
        self.assertIn("com.android.systemui", pkgs)
        self.assertEqual(pkgs["com.example.foo"].apk_path, "/data/app/==/com.foo-1/base.apk")
        self.assertEqual(dt.parse_battery_level("  scale: 100\n  level: 67\n"), 67)
        self.assertEqual(dt.parse_default_ime("com.google.android.inputmethod.latin/.LatinIME\n"),
                         "com.google.android.inputmethod.latin")

        deps, needed = dt.parse_package_dependencies(
            "Package [com.example.foo]\n  dependencies:\n    com.core.lib\n  neededBy:\n    com.android.settings\n"
        )
        self.assertEqual(deps, {"com.core.lib"})
        self.assertEqual(needed, {"com.android.settings"})


class ClassificationSafetyTests(unittest.TestCase):
    def setUp(self) -> None:
        self.rules = dt.load_rules(dt.DEFAULT_RULES_PATH)

    def test_critical_packages_never_removable(self) -> None:
        raw = "\n".join([
            "package:/system/app/framework-res.apk=android",
            "package:/system/priv-app/SystemUI.apk=com.android.systemui",
            "package:/system/priv-app/GmsCore.apk=com.google.android.gms",
            "package:/system/priv-app/FindDevice.apk=com.xiaomi.finddevice",
            "package:/system/priv-app/SecurityCenter.apk=com.miui.securitycenter",
            "package:/system/priv-app/Knox.apk=com.samsung.android.knox.containercore",
            "package:/data/app/bank.apk=com.hdfc.mobilebanking",
            "package:/product/app/MSA.apk=com.miui.msa.global",
            "package:/product/app/Glance.apk=com.glance.internet",
        ])
        pkgs = dt.parse_package_list(raw)
        pkgs["com.hdfc.mobilebanking"].is_third_party = True

        result = dt.classify_packages(
            packages=pkgs,
            rules=self.rules,
            active_defaults={"com.miui.home"},
            device_meta={"brand": "Redmi", "model": "Test"},
        )
        candidate_pkgs = {item.get("package") for item in result["items"] if item.get("package")}
        for must_lock in (
            "android",
            "com.android.systemui",
            "com.google.android.gms",
            "com.xiaomi.finddevice",
            "com.miui.securitycenter",
            "com.samsung.android.knox.containercore",
            "com.hdfc.mobilebanking",
        ):
            self.assertNotIn(must_lock, candidate_pkgs)
        self.assertIn("com.miui.msa.global", candidate_pkgs)
        self.assertIn("com.glance.internet", candidate_pkgs)

    def test_samsung_pay_downgrades_galaxy_store(self) -> None:
        pkgs = dt.parse_package_list(
            "package:/system/priv-app/Play.apk=com.android.vending\n"
            "package:/system/priv-app/GalaxyStore.apk=com.sec.android.app.samsungapps\n"
            "package:/system/priv-app/SamsungPay.apk=com.samsung.android.spay\n"
        )
        res = dt.classify_packages(pkgs, self.rules, set(), {"brand": "samsung"})
        galaxy = next(i for i in res["items"] if i.get("package") == "com.sec.android.app.samsungapps")
        self.assertEqual(galaxy["action"], "restrict")
        self.assertFalse(galaxy["preselected"])
        self.assertIn("com.samsung.android.spay", galaxy["warning"])

    def test_missing_play_store_warns_before_touching_oem_store(self) -> None:
        pkgs = dt.parse_package_list(
            "package:/system/priv-app/GetApps.apk=com.xiaomi.mipicks\n"
        )
        res = dt.classify_packages(pkgs, self.rules, set(), {"brand": "xiaomi"})
        getapps = next(i for i in res["items"] if i.get("package") == "com.xiaomi.mipicks")
        self.assertEqual(getapps["action"], "restrict")
        self.assertIn("Google Play Store was not detected", getapps["warning"])

    def test_dependency_protection_locks_candidate(self) -> None:
        pkgs = dt.parse_package_list(
            "package:/system/priv-app/Gallery.apk=com.miui.player\n"
        )
        res = dt.classify_packages(
            pkgs,
            self.rules,
            set(),
            {"brand": "xiaomi"},
            dependency_protected={"com.miui.player"},
        )
        candidate_pkgs = {i.get("package") for i in res["items"]}
        self.assertNotIn("com.miui.player", candidate_pkgs)
        self.assertTrue(any(c["package"] == "com.miui.player" for c in res["critical_locked"]))


class EndToEndToolkitFlowTests(unittest.TestCase):
    def test_full_snapshot_analyze_review_apply_undo_verify(self) -> None:
        sample_packages = "\n".join([
            "package:/system/priv-app/SystemUI.apk=com.android.systemui",
            "package:/system/priv-app/Play.apk=com.android.vending",
            "package:/system/priv-app/MSA.apk=com.miui.msa.global",
            "package:/product/app/Glance.apk=com.glance.internet",
            "package:/product/app/Carousel.apk=com.miui.android.fashiongallery",
            "package:/data/app/amazon/base.apk=com.amazon.mShop.android.shopping",
            "package:/data/app/wa/base.apk=com.whatsapp",
        ])
        fake_adb = FakeAdbEnvironment(sample_packages)
        # Simulate refusal on uninstall for Carousel so fallback to disable-user is tested,
        # and refusal on both uninstall+disable for Glance so restrict fallback is tested.
        fake_adb.refuse_uninstall.update({"com.miui.android.fashiongallery", "com.glance.internet"})
        fake_adb.refuse_disable.add("com.glance.internet")

        with tempfile.TemporaryDirectory() as tmp:
            sessions_dir = Path(tmp) / "sessions"
            rc = dt.main(["snapshot", "--sessions-dir", str(sessions_dir)], runner=fake_adb)
            self.assertEqual(rc, 0)

            session_dirs = list(sessions_dir.iterdir())
            self.assertEqual(len(session_dirs), 1)
            session_dir = session_dirs[0]
            self.assertTrue((session_dir / "baseline_manifest.json").exists())
            self.assertTrue((session_dir / "restore.ps1").exists())
            self.assertTrue((session_dir / "restore.sh").exists())

            rc = dt.main(["analyze", "--session", str(session_dir)], runner=fake_adb)
            self.assertEqual(rc, 0)
            analysis = json.loads((session_dir / "analysis.json").read_text(encoding="utf-8"))
            # Inject XSS-like device model to verify HTML escaping in build-review
            analysis["device"]["model"] = "Evil</script><img src=x onerror=alert(1)>"
            (session_dir / "analysis.json").write_text(json.dumps(analysis), encoding="utf-8")

            rc = dt.main(["build-review", "--session", str(session_dir)], runner=fake_adb)
            self.assertEqual(rc, 0)
            review_html = (session_dir / "review.html").read_text(encoding="utf-8")
            self.assertNotIn("</script><img", review_html)
            self.assertTrue((session_dir / "review.md").exists())

            # Build approved plan including one forbidden critical package to prove guardrails block it
            plan_path = session_dir / "approved_plan.json"
            plan = {
                "schema_version": 1,
                "refusal_fallback": "restrict",
                "actions": [
                    {"id": "S1", "action": "uninstall", "package": "com.miui.msa.global"},
                    {"id": "S2", "action": "uninstall", "package": "com.miui.android.fashiongallery"},
                    {"id": "S3", "action": "uninstall", "package": "com.glance.internet"},
                    {"id": "T1", "action": "setting", "namespace": "global", "key": "wifi_scan_always_enabled", "target_value": "0"},
                    {"id": "BAD", "action": "uninstall", "package": "com.android.systemui"},
                ],
            }
            plan_path.write_text(json.dumps(plan), encoding="utf-8")

            # Dry run first: zero mutations
            cmd_count_before = len(fake_adb.commands)
            rc = dt.main(["apply", "--session", str(session_dir), "--plan", str(plan_path)], runner=fake_adb)
            self.assertEqual(rc, 0)
            self.assertEqual(len(fake_adb.commands), cmd_count_before)
            self.assertNotIn("com.miui.msa.global", fake_adb.uninstalled)

            # Execute
            rc = dt.main(
                ["apply", "--session", str(session_dir), "--plan", str(plan_path), "--execute"],
                runner=fake_adb,
            )
            self.assertEqual(rc, 0)
            self.assertIn("com.miui.msa.global", fake_adb.uninstalled)
            self.assertIn("com.miui.android.fashiongallery", fake_adb.disabled)
            self.assertNotIn("com.android.systemui", fake_adb.uninstalled)
            self.assertEqual(fake_adb.settings[("global", "wifi_scan_always_enabled")], "0")

            restore_ps1 = (session_dir / "restore.ps1").read_text(encoding="utf-8")
            self.assertIn("cmd package install-existing com.miui.msa.global", restore_ps1)
            self.assertIn("pm enable --user 0 com.miui.android.fashiongallery", restore_ps1)

            # Verify post-reboot
            rc = dt.main(["verify", "--session", str(session_dir), "--reboot"], runner=fake_adb)
            self.assertEqual(rc, 0)
            report_md = (session_dir / "report.md").read_text(encoding="utf-8")
            self.assertIn("**Packages Re-Enabled After Reboot**: None", report_md)

            # Undo --execute restores everything cleanly
            rc = dt.main(["undo", "--session", str(session_dir), "--execute"], runner=fake_adb)
            self.assertEqual(rc, 0)
            self.assertNotIn("com.miui.msa.global", fake_adb.uninstalled)
            self.assertNotIn("com.miui.android.fashiongallery", fake_adb.disabled)
            self.assertEqual(fake_adb.settings[("global", "wifi_scan_always_enabled")], "1")

    def test_offline_packages_file_and_skip_fallback(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            pkg_file = Path(tmp) / "packages.txt"
            pkg_file.write_text(
                "package:/product/app/MSA.apk=com.miui.msa.global\n"
                "package:/system/priv-app/SystemUI.apk=com.android.systemui\n",
                encoding="utf-8",
            )
            sessions_dir = Path(tmp) / "sessions"
            rc = dt.main(
                [
                    "analyze",
                    "--packages-file",
                    str(pkg_file),
                    "--brand",
                    "Xiaomi",
                    "--model",
                    "OfflineTest",
                    "--sessions-dir",
                    str(sessions_dir),
                ]
            )
            self.assertEqual(rc, 0)
            session_dir = next(sessions_dir.iterdir())
            analysis = json.loads((session_dir / "analysis.json").read_text(encoding="utf-8"))
            self.assertEqual(analysis["device"]["brand"], "Xiaomi")
            self.assertTrue(any(i.get("package") == "com.miui.msa.global" for i in analysis["items"]))

            # Verify fallback='skip' does not invoke disable-user when uninstall fails
            fake_adb = FakeAdbEnvironment("package:/product/app/MSA.apk=com.miui.msa.global\n")
            fake_adb.refuse_uninstall.add("com.miui.msa.global")
            plan_path = session_dir / "skip_plan.json"
            plan_path.write_text(
                json.dumps(
                    {
                        "schema_version": 1,
                        "refusal_fallback": "skip",
                        "actions": [{"id": "S1", "action": "uninstall", "package": "com.miui.msa.global"}],
                    }
                ),
                encoding="utf-8",
            )
            rc = dt.main(["apply", "--session", str(session_dir), "--plan", str(plan_path), "--execute"], runner=fake_adb)
            self.assertEqual(rc, 0)
            self.assertNotIn("com.miui.msa.global", fake_adb.disabled)


if __name__ == "__main__":
    unittest.main()
