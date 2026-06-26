#!/usr/bin/env python3
"""
Small Tkinter UI for Wi-Fi Auto Recover.
"""

from __future__ import annotations

import logging
import queue
import threading
import time
import tkinter as tk
from tkinter import messagebox, ttk

import wifi_auto_recover as core


class QueueLogHandler(logging.Handler):
    def __init__(self, messages: queue.Queue[str]):
        super().__init__()
        self.messages = messages

    def emit(self, record: logging.LogRecord) -> None:
        self.messages.put(self.format(record))


class StopAwareRecoveryService(core.RecoveryService):
    def __init__(self, *args, stop_event: threading.Event, **kwargs):
        super().__init__(*args, **kwargs)
        self.stop_event = stop_event

    def run_until_stopped(self) -> None:
        logging.info("Gaming monitor started.")
        while not self.stop_event.is_set():
            try:
                self.check_once()
            except Exception:
                logging.exception("Monitor error")
            self.stop_event.wait(self.check_interval_seconds)
        logging.info("Gaming monitor stopped.")


class WifiRecoverApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Wi-Fi Auto Recover")
        self.geometry("760x560")
        self.minsize(680, 500)

        self.wifi = core.NetshWifi()
        self.log_messages: queue.Queue[str] = queue.Queue()
        self.stop_event: threading.Event | None = None
        self.worker: threading.Thread | None = None

        self.ssid_var = tk.StringVar()
        self.password_var = tk.StringVar()
        self.status_var = tk.StringVar(value="Ready")
        self.interval_var = tk.IntVar(value=2)
        self.failures_var = tk.IntVar(value=1)
        self.cooldown_var = tk.IntVar(value=45)
        self.reconnect_wait_var = tk.IntVar(value=8)
        self.show_password_var = tk.BooleanVar(value=False)

        self._configure_logging()
        self._build_ui()
        self.after(200, self._drain_logs)
        self.after(300, self.refresh_status)
        self.after(500, self.refresh_networks)

    def _configure_logging(self) -> None:
        log_file = core.configure_logging(verbose=True)
        handler = QueueLogHandler(self.log_messages)
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s", "%H:%M:%S"))
        logging.getLogger().addHandler(handler)
        logging.info("UI started. Log file: %s", log_file)
        if not core.is_admin():
            logging.warning("Run as Administrator for the most reliable profile changes.")

    def _build_ui(self) -> None:
        self.columnconfigure(0, weight=1)
        self.rowconfigure(3, weight=1)

        header = ttk.Frame(self, padding=(16, 14, 16, 8))
        header.grid(row=0, column=0, sticky="ew")
        header.columnconfigure(1, weight=1)

        ttk.Label(header, text="Network").grid(row=0, column=0, sticky="w")
        self.network_combo = ttk.Combobox(header, textvariable=self.ssid_var, width=42)
        self.network_combo.grid(row=0, column=1, sticky="ew", padx=(10, 8))
        ttk.Button(header, text="Refresh", command=self.refresh_networks).grid(row=0, column=2)

        ttk.Label(header, text="Password").grid(row=1, column=0, sticky="w", pady=(10, 0))
        self.password_entry = ttk.Entry(header, textvariable=self.password_var, show="*", width=42)
        self.password_entry.grid(row=1, column=1, sticky="ew", padx=(10, 8), pady=(10, 0))
        ttk.Checkbutton(header, text="Show", variable=self.show_password_var, command=self.toggle_password).grid(row=1, column=2, sticky="w", pady=(10, 0))

        controls = ttk.Frame(self, padding=(16, 6, 16, 8))
        controls.grid(row=1, column=0, sticky="ew")
        for index in range(8):
            controls.columnconfigure(index, weight=1)

        ttk.Label(controls, text="Check seconds").grid(row=0, column=0, sticky="w")
        ttk.Spinbox(controls, from_=1, to=30, textvariable=self.interval_var, width=6).grid(row=0, column=1, sticky="w")
        ttk.Label(controls, text="Failures").grid(row=0, column=2, sticky="w")
        ttk.Spinbox(controls, from_=1, to=5, textvariable=self.failures_var, width=6).grid(row=0, column=3, sticky="w")
        ttk.Label(controls, text="Cooldown").grid(row=0, column=4, sticky="w")
        ttk.Spinbox(controls, from_=10, to=300, textvariable=self.cooldown_var, width=6).grid(row=0, column=5, sticky="w")
        ttk.Label(controls, text="Reconnect wait").grid(row=0, column=6, sticky="w")
        ttk.Spinbox(controls, from_=3, to=60, textvariable=self.reconnect_wait_var, width=6).grid(row=0, column=7, sticky="w")

        buttons = ttk.Frame(self, padding=(16, 4, 16, 10))
        buttons.grid(row=2, column=0, sticky="ew")
        buttons.columnconfigure(5, weight=1)
        self.start_button = ttk.Button(buttons, text="Start Gaming Monitor", command=self.start_monitor)
        self.start_button.grid(row=0, column=0, padx=(0, 8))
        self.stop_button = ttk.Button(buttons, text="Stop", command=self.stop_monitor, state="disabled")
        self.stop_button.grid(row=0, column=1, padx=(0, 8))
        ttk.Button(buttons, text="Save Profile", command=self.save_profile).grid(row=0, column=2, padx=(0, 8))
        ttk.Button(buttons, text="Recover Now", command=self.recover_now).grid(row=0, column=3, padx=(0, 8))
        ttk.Button(buttons, text="Check Now", command=self.refresh_status).grid(row=0, column=4, padx=(0, 8))
        ttk.Label(buttons, textvariable=self.status_var).grid(row=0, column=5, sticky="e")

        log_frame = ttk.Frame(self, padding=(16, 0, 16, 16))
        log_frame.grid(row=3, column=0, sticky="nsew")
        log_frame.columnconfigure(0, weight=1)
        log_frame.rowconfigure(0, weight=1)
        self.log_text = tk.Text(log_frame, height=16, wrap="word", state="disabled")
        self.log_text.grid(row=0, column=0, sticky="nsew")
        scroll = ttk.Scrollbar(log_frame, command=self.log_text.yview)
        scroll.grid(row=0, column=1, sticky="ns")
        self.log_text.configure(yscrollcommand=scroll.set)

    def toggle_password(self) -> None:
        self.password_entry.configure(show="" if self.show_password_var.get() else "*")

    def refresh_networks(self) -> None:
        def work() -> None:
            try:
                networks = self.wifi.available_networks()
                status = self.wifi.current_status()
                self.after(0, lambda: self._set_networks(networks, status.ssid))
            except Exception:
                logging.exception("Could not refresh networks")

        threading.Thread(target=work, daemon=True).start()

    def _set_networks(self, networks: list[str], current_ssid: str | None) -> None:
        self.network_combo["values"] = networks
        if current_ssid and not self.ssid_var.get():
            self.ssid_var.set(current_ssid)
        self.status_var.set(f"Connected: {current_ssid}" if current_ssid else "No Wi-Fi connected")

    def refresh_status(self) -> None:
        def work() -> None:
            try:
                status = self.wifi.current_status()
                online = core.InternetProbe(timeout_seconds=1.0).has_internet() if status.connected else False
                label = f"{status.ssid}: {'Internet OK' if online else 'No Internet'}" if status.connected else "No Wi-Fi connected"
                self.after(0, self.status_var.set, label)
            except Exception:
                logging.exception("Could not read Wi-Fi status")

        threading.Thread(target=work, daemon=True).start()

    def save_profile(self) -> None:
        ssid = self.ssid_var.get().strip()
        password = self.password_var.get()
        if not ssid or not password:
            messagebox.showerror("Missing Info", "Choose a network and enter the Wi-Fi password.")
            return

        def work() -> None:
            try:
                xml_file = self.wifi.add_password_profile(ssid, password)
                self.wifi.connect(ssid, ssid)
                logging.info("Saved Windows Wi-Fi profile for %s using %s", ssid, xml_file)
            except Exception:
                logging.exception("Could not save Wi-Fi profile")

        threading.Thread(target=work, daemon=True).start()

    def recover_now(self) -> None:
        ssid = self.ssid_var.get().strip()
        if not ssid:
            messagebox.showerror("Missing Network", "Choose a network first.")
            return

        def work() -> None:
            try:
                password = self.password_var.get() or None
                service = self._make_service(password=password)
                service.recover(ssid, ssid)
            except Exception:
                logging.exception("Manual recovery failed")

        threading.Thread(target=work, daemon=True).start()

    def start_monitor(self) -> None:
        if self.worker and self.worker.is_alive():
            return
        ssid = self.ssid_var.get().strip()
        if not ssid:
            messagebox.showerror("Missing Network", "Choose the network to protect.")
            return
        self.stop_event = threading.Event()
        service = self._make_service(password=self.password_var.get() or None, stop_event=self.stop_event)
        self.worker = threading.Thread(target=service.run_until_stopped, daemon=True)
        self.worker.start()
        self.start_button.configure(state="disabled")
        self.stop_button.configure(state="normal")

    def stop_monitor(self) -> None:
        if self.stop_event:
            self.stop_event.set()
        self.start_button.configure(state="normal")
        self.stop_button.configure(state="disabled")

    def _make_service(self, password: str | None, stop_event: threading.Event | None = None) -> StopAwareRecoveryService:
        return StopAwareRecoveryService(
            wifi=self.wifi,
            probe=core.InternetProbe(timeout_seconds=1.0),
            check_interval_seconds=max(1, self.interval_var.get()),
            failure_threshold=max(1, self.failures_var.get()),
            cooldown_seconds=max(10, self.cooldown_var.get()),
            reconnect_wait_seconds=max(3, self.reconnect_wait_var.get()),
            dry_run=False,
            target_ssid=self.ssid_var.get().strip(),
            target_password=password,
            stop_event=stop_event or threading.Event(),
        )

    def _drain_logs(self) -> None:
        while True:
            try:
                message = self.log_messages.get_nowait()
            except queue.Empty:
                break
            self.log_text.configure(state="normal")
            self.log_text.insert("end", message + "\n")
            self.log_text.see("end")
            self.log_text.configure(state="disabled")
        self.after(200, self._drain_logs)


def main() -> int:
    if not core.is_windows():
        print("This utility only works on Windows.")
        return 2
    app = WifiRecoverApp()
    app.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
