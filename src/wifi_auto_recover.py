#!/usr/bin/env python3
"""
Wi-Fi Auto Recover

Monitors the active Wi-Fi connection and, when the machine appears connected to
Wi-Fi without usable Internet, exports the current Wi-Fi profile, deletes it,
re-adds the exported profile, and reconnects to the same SSID.

Run from an elevated terminal for the most reliable profile export/re-add flow.
"""

from __future__ import annotations

import argparse
import ctypes
import logging
import os
import re
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
import xml.sax.saxutils
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path


APP_NAME = "WifiAutoRecover"
DEFAULT_CHECK_INTERVAL_SECONDS = 2
DEFAULT_FAILURE_THRESHOLD = 1
DEFAULT_RECOVERY_COOLDOWN_SECONDS = 45
DEFAULT_RECONNECT_WAIT_SECONDS = 8
DEFAULT_PROBE_TIMEOUT_SECONDS = 1.25


@dataclass(frozen=True)
class WifiStatus:
    connected: bool
    ssid: str | None
    profile: str | None
    state: str | None
    raw: str


@dataclass(frozen=True)
class CommandResult:
    args: list[str]
    returncode: int
    stdout: str
    stderr: str


class CommandError(RuntimeError):
    def __init__(self, message: str, result: CommandResult):
        super().__init__(message)
        self.result = result


def app_data_dir() -> Path:
    base = os.environ.get("PROGRAMDATA") or str(Path.home())
    path = Path(base) / APP_NAME
    path.mkdir(parents=True, exist_ok=True)
    return path


def configure_logging(verbose: bool) -> Path:
    log_dir = app_data_dir() / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / "wifi-auto-recover.log"

    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s %(message)s",
        handlers=[
            logging.FileHandler(log_file, encoding="utf-8"),
            logging.StreamHandler(sys.stdout),
        ],
    )
    return log_file


def is_windows() -> bool:
    return os.name == "nt"


def is_admin() -> bool:
    if not is_windows():
        return False
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def run_command(args: list[str], timeout_seconds: int = 30) -> CommandResult:
    logging.debug("Running command: %s", redact_command(args))
    completed = subprocess.run(
        args,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout_seconds,
    )
    result = CommandResult(
        args=args,
        returncode=completed.returncode,
        stdout=completed.stdout,
        stderr=completed.stderr,
    )
    if result.stdout.strip():
        logging.debug("Command stdout: %s", result.stdout.strip())
    if result.stderr.strip():
        logging.debug("Command stderr: %s", result.stderr.strip())
    return result


def require_success(result: CommandResult, action: str) -> CommandResult:
    if result.returncode != 0:
        details = result.stderr.strip() or result.stdout.strip() or "No output"
        raise CommandError(f"{action} failed: {details}", result)
    return result


def redact_command(args: list[str]) -> str:
    return " ".join(args)


class NetshWifi:
    def current_status(self) -> WifiStatus:
        result = require_success(
            run_command(["netsh", "wlan", "show", "interfaces"]),
            "Reading Wi-Fi interface status",
        )
        raw = result.stdout
        state = self._first_match(raw, r"^[ \t]*State[ \t]*:[ \t]*([^\r\n]+)$")
        ssid = self._first_match(raw, r"^[ \t]*SSID[ \t]*:[ \t]*([^\r\n]+)$")
        profile = self._first_match(raw, r"^[ \t]*Profile[ \t]*:[ \t]*([^\r\n]+)$")
        connected = bool(state and state.lower() == "connected" and ssid)
        return WifiStatus(connected=connected, ssid=ssid, profile=profile, state=state, raw=raw)

    def available_networks(self) -> list[str]:
        result = require_success(
            run_command(["netsh", "wlan", "show", "networks", "mode=bssid"]),
            "Reading available Wi-Fi networks",
        )
        names: list[str] = []
        seen: set[str] = set()
        for match in re.finditer(r"^[ \t]*SSID[ \t]+\d+[ \t]*:[ \t]*([^\r\n]*)$", result.stdout, flags=re.MULTILINE):
            ssid = match.group(1).strip()
            if ssid and ssid not in seen:
                seen.add(ssid)
                names.append(ssid)
        return names

    def export_profile(self, profile_name: str, profile_dir: Path) -> Path:
        profile_dir.mkdir(parents=True, exist_ok=True)
        before = {p.resolve() for p in profile_dir.glob("*.xml")}
        result = require_success(
            run_command(
                [
                    "netsh",
                    "wlan",
                    "export",
                    "profile",
                    f"name={profile_name}",
                    f"folder={str(profile_dir)}",
                    "key=clear",
                ],
                timeout_seconds=45,
            ),
            f"Exporting Wi-Fi profile {profile_name}",
        )

        after = sorted(profile_dir.glob("*.xml"), key=lambda p: p.stat().st_mtime, reverse=True)
        candidates = [p for p in after if p.resolve() not in before]
        if not candidates:
            candidates = [p for p in after if self._xml_mentions_profile(p, profile_name)]
        if not candidates:
            raise CommandError(f"Profile export reported success but no XML was found for {profile_name}", result)
        return candidates[0]

    def delete_profile(self, profile_name: str) -> None:
        require_success(
            run_command(["netsh", "wlan", "delete", "profile", f"name={profile_name}"]),
            f"Deleting Wi-Fi profile {profile_name}",
        )

    def add_profile(self, xml_file: Path) -> None:
        require_success(
            run_command(["netsh", "wlan", "add", "profile", f"filename={str(xml_file)}", "user=current"]),
            f"Adding Wi-Fi profile from {xml_file}",
        )

    def connect(self, profile_name: str, ssid: str) -> None:
        require_success(
            run_command(["netsh", "wlan", "connect", f"name={profile_name}", f"ssid={ssid}"]),
            f"Connecting Wi-Fi profile {profile_name} to SSID {ssid}",
        )

    def write_wpa2_personal_profile(self, ssid: str, password: str, profile_dir: Path) -> Path:
        profile_dir.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        safe_name = re.sub(r"[^A-Za-z0-9_.-]+", "_", ssid).strip("_") or "wifi"
        xml_file = profile_dir / f"{safe_name}-{timestamp}.xml"
        ssid_hex = ssid.encode("utf-8").hex().upper()
        ssid_xml = xml.sax.saxutils.escape(ssid)
        password_xml = xml.sax.saxutils.escape(password)
        xml_file.write_text(
            f"""<?xml version="1.0"?>
<WLANProfile xmlns="http://www.microsoft.com/networking/WLAN/profile/v1">
    <name>{ssid_xml}</name>
    <SSIDConfig>
        <SSID>
            <hex>{ssid_hex}</hex>
            <name>{ssid_xml}</name>
        </SSID>
    </SSIDConfig>
    <connectionType>ESS</connectionType>
    <connectionMode>auto</connectionMode>
    <MSM>
        <security>
            <authEncryption>
                <authentication>WPA2PSK</authentication>
                <encryption>AES</encryption>
                <useOneX>false</useOneX>
            </authEncryption>
            <sharedKey>
                <keyType>passPhrase</keyType>
                <protected>false</protected>
                <keyMaterial>{password_xml}</keyMaterial>
            </sharedKey>
        </security>
    </MSM>
</WLANProfile>
""",
            encoding="utf-8",
        )
        return xml_file

    def add_password_profile(self, ssid: str, password: str) -> Path:
        xml_file = self.write_wpa2_personal_profile(ssid, password, app_data_dir() / "profiles" / "generated")
        self.add_profile(xml_file)
        return xml_file

    @staticmethod
    def _first_match(text: str, pattern: str) -> str | None:
        for match in re.finditer(pattern, text, flags=re.IGNORECASE | re.MULTILINE):
            value = match.group(1).strip()
            if value:
                return value
        return None

    @staticmethod
    def _xml_mentions_profile(path: Path, ssid: str) -> bool:
        try:
            return ssid in path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            return False


class InternetProbe:
    def __init__(self, timeout_seconds: float = DEFAULT_PROBE_TIMEOUT_SECONDS):
        self.timeout_seconds = timeout_seconds

    def has_internet(self) -> bool:
        checks = [self._http_msft_connect_test, self._tcp_dns_probe]
        successes = 0
        for check in checks:
            try:
                if check():
                    successes += 1
            except Exception as exc:
                logging.debug("Probe %s failed: %s", check.__name__, exc)
        return successes > 0

    def _http_msft_connect_test(self) -> bool:
        request = urllib.request.Request(
            "http://www.msftconnecttest.com/connecttest.txt",
            headers={"User-Agent": f"{APP_NAME}/1.0"},
        )
        with urllib.request.urlopen(request, timeout=self.timeout_seconds) as response:
            body = response.read(128).decode("utf-8", errors="replace")
        return "Microsoft Connect Test" in body

    def _tcp_dns_probe(self) -> bool:
        for host in ("1.1.1.1", "8.8.8.8"):
            try:
                with socket.create_connection((host, 53), timeout=self.timeout_seconds):
                    return True
            except OSError:
                continue
        return False


class RecoveryService:
    def __init__(
        self,
        wifi: NetshWifi,
        probe: InternetProbe,
        check_interval_seconds: int,
        failure_threshold: int,
        cooldown_seconds: int,
        reconnect_wait_seconds: int,
        dry_run: bool,
        target_ssid: str | None = None,
        target_password: str | None = None,
    ):
        self.wifi = wifi
        self.probe = probe
        self.check_interval_seconds = check_interval_seconds
        self.failure_threshold = failure_threshold
        self.cooldown_seconds = cooldown_seconds
        self.reconnect_wait_seconds = reconnect_wait_seconds
        self.dry_run = dry_run
        self.target_ssid = target_ssid
        self.target_password = target_password
        self.consecutive_failures = 0
        self.last_recovery_at = 0.0

    def run_forever(self) -> None:
        logging.info("Monitoring Wi-Fi. Press Ctrl+C to stop.")
        while True:
            try:
                self.check_once()
            except KeyboardInterrupt:
                raise
            except Exception:
                logging.exception("Unexpected monitor error")
            time.sleep(self.check_interval_seconds)

    def check_once(self) -> None:
        status = self.wifi.current_status()
        if not status.connected:
            self.consecutive_failures = 0
            logging.debug("Wi-Fi is not connected. State=%r", status.state)
            return

        if self.target_ssid and status.ssid != self.target_ssid:
            self.consecutive_failures = 0
            logging.debug("Connected to %s; target is %s. Skipping.", status.ssid, self.target_ssid)
            return

        if self.probe.has_internet():
            if self.consecutive_failures:
                logging.info("Internet access restored on SSID %s", status.ssid)
            self.consecutive_failures = 0
            return

        self.consecutive_failures += 1
        logging.warning(
            "Wi-Fi SSID %s is connected but Internet probes failed (%s/%s)",
            status.ssid,
            self.consecutive_failures,
            self.failure_threshold,
        )

        if self.consecutive_failures < self.failure_threshold:
            return

        now = time.monotonic()
        if now - self.last_recovery_at < self.cooldown_seconds:
            logging.warning("Skipping recovery because cooldown is still active")
            return

        self.last_recovery_at = now
        self.consecutive_failures = 0
        self.recover(status.ssid, status.profile)

    def recover(self, ssid: str | None, profile_name: str | None) -> None:
        if not ssid:
            logging.warning("Recovery skipped because no SSID is available")
            return
        if not profile_name:
            logging.warning("Recovery skipped because no active Wi-Fi profile name is available for SSID %s", ssid)
            return

        logging.warning("Starting Wi-Fi recovery for SSID %s using profile %s", ssid, profile_name)
        profile_dir = app_data_dir() / "profiles" / datetime.now().strftime("%Y%m%d-%H%M%S")

        if self.dry_run:
            logging.info("Dry run: would export, delete, re-add profile %s, and reconnect to %s", profile_name, ssid)
            return

        if self.target_password:
            xml_file = self.wifi.write_wpa2_personal_profile(ssid, self.target_password, profile_dir)
            logging.info("Generated WPA2-Personal profile for %s at %s", ssid, xml_file)
        else:
            xml_file = self.wifi.export_profile(profile_name, profile_dir)
            logging.info("Exported profile %s to %s", profile_name, xml_file)

        self.wifi.delete_profile(profile_name)
        logging.info("Deleted profile %s", profile_name)
        time.sleep(1)

        self.wifi.add_profile(xml_file)
        logging.info("Re-added profile from %s", xml_file)

        self.wifi.connect(profile_name, ssid)
        logging.info("Reconnect requested for %s; waiting %s seconds", ssid, self.reconnect_wait_seconds)
        time.sleep(self.reconnect_wait_seconds)

        status = self.wifi.current_status()
        online = status.connected and status.ssid == ssid and self.probe.has_internet()
        if online:
            logging.info("Recovery succeeded for %s", ssid)
        else:
            logging.warning("Recovery finished, but Internet access is still not confirmed for %s", ssid)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Automatically recover from Wi-Fi connected/no-Internet states.")
    parser.add_argument("--interval", type=int, default=DEFAULT_CHECK_INTERVAL_SECONDS, help="Seconds between checks.")
    parser.add_argument(
        "--failures",
        type=int,
        default=DEFAULT_FAILURE_THRESHOLD,
        help="Consecutive failed checks before recovery.",
    )
    parser.add_argument(
        "--cooldown",
        type=int,
        default=DEFAULT_RECOVERY_COOLDOWN_SECONDS,
        help="Minimum seconds between recovery attempts.",
    )
    parser.add_argument(
        "--reconnect-wait",
        type=int,
        default=DEFAULT_RECONNECT_WAIT_SECONDS,
        help="Seconds to wait after requesting reconnect.",
    )
    parser.add_argument("--probe-timeout", type=float, default=DEFAULT_PROBE_TIMEOUT_SECONDS, help="Seconds to wait for each Internet probe.")
    parser.add_argument("--ssid", help="Only recover when connected to this SSID.")
    parser.add_argument("--password", help="WPA2-Personal password used to re-add the profile instead of exporting it.")
    parser.add_argument("--dry-run", action="store_true", help="Log the actions that would be taken without changing Wi-Fi profiles.")
    parser.add_argument("--once", action="store_true", help="Run one check, then exit.")
    parser.add_argument("--verbose", action="store_true", help="Enable debug logging.")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    log_file = configure_logging(args.verbose)

    if not is_windows():
        logging.error("This utility only works on Windows.")
        return 2

    if shutil.which("netsh") is None:
        logging.error("netsh.exe was not found on PATH.")
        return 2

    logging.info("Log file: %s", log_file)
    if not is_admin():
        logging.warning("Not running as administrator. Profile export with saved keys may fail.")

    service = RecoveryService(
        wifi=NetshWifi(),
        probe=InternetProbe(timeout_seconds=max(0.5, args.probe_timeout)),
        check_interval_seconds=max(1, args.interval),
        failure_threshold=max(1, args.failures),
        cooldown_seconds=max(10, args.cooldown),
        reconnect_wait_seconds=max(3, args.reconnect_wait),
        dry_run=args.dry_run,
        target_ssid=args.ssid,
        target_password=args.password,
    )

    try:
        if args.once:
            service.check_once()
        else:
            service.run_forever()
    except KeyboardInterrupt:
        logging.info("Stopped.")
    except CommandError as exc:
        logging.error("%s", exc)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
