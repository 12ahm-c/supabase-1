"""Tkinter/CLI Initial Setup & Explicit-Consent Linking UI for Windows 11 Agent."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from urllib.parse import parse_qs, urlparse

from config import AgentConfig
from storage.credentials import CredentialStore
from setup_ui.linking import (
    LinkingClient,
    detect_windows_device_info,
)


def _start_service() -> None:
    """Start the monitoring loop only after this Windows user has linked."""
    if CredentialStore().load() is None:
        return
    from service.runner import AgentService

    AgentService(config=AgentConfig.from_env()).run()


def _launch_service_process() -> None:
    if getattr(sys, "frozen", False):
        command = [sys.executable, "--service"]
    else:
        command = [sys.executable, "-m", "service"]
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    subprocess.Popen(command, close_fds=True, creationflags=flags)


def _stop_existing_agent() -> None:
    """Stop older agent processes without terminating this installer process."""
    try:
        import psutil

        for process in psutil.process_iter(["pid", "name"]):
            try:
                if process.info["pid"] != os.getpid() and (process.info["name"] or "").casefold() == "smartpctechnicianagent.exe":
                    process.terminate()
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
    except (ImportError, OSError):
        # New releases use immutable directories, so stopping an old process is
        # optional and must never prevent the installer from registering itself.
        pass


def _replace_with_retry(staged: Path, destination: Path) -> None:
    """Retry Windows replacement briefly while antivirus/process handles settle."""
    for attempt in range(10):
        try:
            staged.replace(destination)
            return
        except PermissionError:
            if attempt == 9:
                raise
            time.sleep(0.25 * (attempt + 1))


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _copy_install_payload(source_exe: Path, bundled_config: Path, install_dir: Path, runtime_dir: Path | None = None) -> Path:
    """Copy the executable and PyInstaller runtime files into the user install dir."""
    installed_exe = install_dir / "SmartPCTechnicianAgent.exe"
    try:
        install_dir.mkdir(parents=True, exist_ok=True)
        if source_exe.resolve() != installed_exe.resolve():
            staged_exe = install_dir / "SmartPCTechnicianAgent.exe.new"
            shutil.copyfile(source_exe, staged_exe)
            _replace_with_retry(staged_exe, installed_exe)
        if runtime_dir is not None and runtime_dir.is_dir():
            shutil.copytree(runtime_dir, install_dir / "_internal", dirs_exist_ok=True)
        staged_config = install_dir / "agent-config.json.new"
        shutil.copyfile(bundled_config, staged_config)
        _replace_with_retry(staged_config, install_dir / "agent-config.json")
    except OSError as exc:
        raise RuntimeError(
            "Ã™ÂÃ˜Â´Ã™â€ž Ã™â€ Ã˜Â³Ã˜Â® Ã™â€¦Ã™â€žÃ™ÂÃ˜Â§Ã˜Âª Ã˜Â§Ã™â€žÃ™â€¦Ã˜Â³Ã˜Â§Ã˜Â¹Ã˜Â¯ Ã˜Â¥Ã™â€žÃ™â€° Ã™â€¦Ã˜Â¬Ã™â€žÃ˜Â¯ Ã˜Â§Ã™â€žÃ˜ÂªÃ˜Â«Ã˜Â¨Ã™Å Ã˜Âª. "
            f"Ã˜Â§Ã™â€žÃ™â€¦Ã˜ÂµÃ˜Â¯Ã˜Â±: {source_exe}; Ã˜Â§Ã™â€žÃ™Ë†Ã˜Â¬Ã™â€¡Ã˜Â©: {install_dir}; Ã˜Â§Ã™â€žÃ˜ÂªÃ™ÂÃ˜Â§Ã˜ÂµÃ™Å Ã™â€ž: {exc}"
        ) from exc
    return installed_exe


def _copy_install_payload_bytes(
    source_exe: Path,
    config_bytes: bytes,
    install_dir: Path,
    runtime_dir: Path | None = None,
) -> Path:
    """Copy the executable and write its compiled configuration on install."""
    installed_exe = install_dir / "SmartPCTechnicianAgent.exe"
    try:
        install_dir.mkdir(parents=True, exist_ok=True)
        if source_exe.resolve() != installed_exe.resolve():
            staged_exe = install_dir / "SmartPCTechnicianAgent.exe.new"
            shutil.copyfile(source_exe, staged_exe)
            _replace_with_retry(staged_exe, installed_exe)
        if runtime_dir is not None and runtime_dir.is_dir():
            shutil.copytree(runtime_dir, install_dir / "_internal", dirs_exist_ok=True)
        staged_config = install_dir / "agent-config.json.new"
        staged_config.write_bytes(config_bytes)
        _replace_with_retry(staged_config, install_dir / "agent-config.json")
    except OSError as exc:
        raise RuntimeError(
            "Ã™ÂÃ˜Â´Ã™â€ž Ã™â€ Ã˜Â³Ã˜Â® Ã™â€¦Ã™â€žÃ™ÂÃ˜Â§Ã˜Âª Ã˜Â§Ã™â€žÃ™â€¦Ã˜Â³Ã˜Â§Ã˜Â¹Ã˜Â¯ Ã˜Â¥Ã™â€žÃ™â€° Ã™â€¦Ã˜Â¬Ã™â€žÃ˜Â¯ Ã˜Â§Ã™â€žÃ˜ÂªÃ˜Â«Ã˜Â¨Ã™Å Ã˜Âª. "
            f"Ã˜Â§Ã™â€žÃ™â€¦Ã˜ÂµÃ˜Â¯Ã˜Â±: {source_exe}; Ã˜Â§Ã™â€žÃ™Ë†Ã˜Â¬Ã™â€¡Ã˜Â©: {install_dir}; Ã˜Â§Ã™â€žÃ˜ÂªÃ™ÂÃ˜Â§Ã˜ÂµÃ™Å Ã™â€ž: {exc}"
        ) from exc
    return installed_exe


def _install_self() -> Path:
    """Install this one-file setup executable for the current Windows user."""
    if not getattr(sys, "frozen", False) or os.name != "nt":
        raise RuntimeError("The one-click installer is available in the packaged Windows release.")

    local_app_data = Path(os.environ.get("LOCALAPPDATA") or (Path.home() / "AppData" / "Local"))
    install_root = local_app_data / "Programs" / "SmartPCTechnician"

    # Windows/PyInstaller can report sys.executable differently when a user
    # launches a downloaded, renamed executable. Prefer the existing path and
    # fall back to argv[0], which is the path Windows used to start this bundle.
    source_candidates = [Path(sys.executable), Path(sys.argv[0])]
    source_exe = next((candidate.resolve() for candidate in source_candidates if candidate.is_file()), None)
    if source_exe is None:
        raise RuntimeError(
            "Ã˜ÂªÃ˜Â¹Ã˜Â°Ã˜Â± Ã˜Â§Ã™â€žÃ˜Â¹Ã˜Â«Ã™Ë†Ã˜Â± Ã˜Â¹Ã™â€žÃ™â€° Ã™â€¦Ã™â€žÃ™Â Ã˜Â§Ã™â€žÃ˜ÂªÃ˜Â«Ã˜Â¨Ã™Å Ã˜Âª Ã˜Â§Ã™â€žÃ˜Â£Ã˜ÂµÃ™â€žÃ™Å . Ã˜Â§Ã™â€ Ã™â€šÃ™â€ž Ã˜Â§Ã™â€žÃ™â€¦Ã™â€žÃ™Â Ã˜Â¥Ã™â€žÃ™â€° Ã™â€¦Ã˜Â¬Ã™â€žÃ˜Â¯ Ã˜Â§Ã™â€žÃ˜ÂªÃ™â€ Ã˜Â²Ã™Å Ã™â€žÃ˜Â§Ã˜ÂªÃ˜Å’ "
            "Ã˜Â«Ã™â€¦ Ã˜Â´Ã˜ÂºÃ™â€˜Ã™â€žÃ™â€¡ Ã™â€¦Ã˜Â¨Ã˜Â§Ã˜Â´Ã˜Â±Ã˜Â©Ã™â€¹ Ã™â€¦Ã™â€  Ã™â€¡Ã™â€ Ã˜Â§Ã™Æ’ Ã™Ë†Ã˜Â£Ã˜Â¹Ã˜Â¯ Ã˜Â§Ã™â€žÃ™â€¦Ã˜Â­Ã˜Â§Ã™Ë†Ã™â€žÃ˜Â©."
        )

    # Every build gets an immutable destination. Windows never has to replace
    # an executable that may still be mapped by an older running process.
    source_digest = _sha256_file(source_exe)
    build_id = source_digest[:16]
    install_dir = install_root / "releases" / build_id
    installed_exe = install_dir / "SmartPCTechnicianAgent.exe"

    bundle_dir = Path(getattr(sys, "_MEIPASS", source_exe.parent))
    bundled_config = bundle_dir / "agent-config.json"
    runtime_dir = source_exe.parent / "_internal"
    existing_release_is_complete = (
        installed_exe.is_file()
        and _sha256_file(installed_exe) == source_digest
        and (install_dir / "agent-config.json").is_file()
        and (install_dir / "_internal" / "base_library.zip").is_file()
    )
    _stop_existing_agent()
    if not existing_release_is_complete:
        if bundled_config.is_file():
            installed_exe = _copy_install_payload(source_exe, bundled_config, install_dir, runtime_dir)
        else:
            # The API endpoint is compiled into the package as Python code.
            config_bytes = json.dumps({"apiBaseUrl": AgentConfig.from_env().api_base_url}).encode("utf-8")
            installed_exe = _copy_install_payload_bytes(source_exe, config_bytes, install_dir, runtime_dir)

    import winreg

    protocol_key = winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\Classes\smartpctechnician")
    with protocol_key:
        winreg.SetValueEx(protocol_key, "", 0, winreg.REG_SZ, "URL:Smart PC Technician Link")
        winreg.SetValueEx(protocol_key, "URL Protocol", 0, winreg.REG_SZ, "")
    command_key = winreg.CreateKey(
        winreg.HKEY_CURRENT_USER,
        r"Software\Classes\smartpctechnician\shell\open\command",
    )
    with command_key:
        winreg.SetValueEx(command_key, "", 0, winreg.REG_SZ, f'"{installed_exe}" --uri "%1"')

    run_key = winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run")
    with run_key:
        winreg.SetValueEx(run_key, "SmartPCTechnicianAgent", 0, winreg.REG_SZ, f'"{installed_exe}" --service')

    programs = Path(os.environ.get("APPDATA", Path.home())) / "Microsoft" / "Windows" / "Start Menu" / "Programs"
    programs.mkdir(parents=True, exist_ok=True)
    shortcut = programs / "Smart PC Technician Agent.cmd"
    shortcut.write_text(f'@echo off\r\nstart "" "{installed_exe}"\r\n', encoding="utf-8")

    uninstaller = programs / "Uninstall Smart PC Technician Agent.cmd"
    uninstall_key_path = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\SmartPCTechnicianAgent"
    uninstall_key = winreg.CreateKey(winreg.HKEY_CURRENT_USER, uninstall_key_path)
    with uninstall_key:
        winreg.SetValueEx(uninstall_key, "DisplayName", 0, winreg.REG_SZ, "Smart PC Technician Agent")
        winreg.SetValueEx(uninstall_key, "DisplayVersion", 0, winreg.REG_SZ, AgentConfig.from_env().agent_version)
        winreg.SetValueEx(uninstall_key, "Publisher", 0, winreg.REG_SZ, "Smart PC Technician")
        winreg.SetValueEx(uninstall_key, "UninstallString", 0, winreg.REG_SZ, f'"{uninstaller}"')
    quoted_install_dir = str(install_root).replace("'", "''")
    quoted_shortcut = str(shortcut).replace("'", "''")
    uninstall_script = "\r\n".join((
        "@echo off",
        'reg delete "HKCU\\Software\\Classes\\smartpctechnician" /f >nul 2>&1',
        'reg delete "HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Run" /v "SmartPCTechnicianAgent" /f >nul 2>&1',
        'taskkill /IM "SmartPCTechnicianAgent.exe" /F >nul 2>&1',
        "timeout /t 2 /nobreak >nul",
        f"powershell -NoProfile -Command \"Remove-Item -LiteralPath '{quoted_install_dir}' -Recurse -Force -ErrorAction SilentlyContinue; Remove-Item -LiteralPath '{quoted_shortcut}' -Force -ErrorAction SilentlyContinue; Remove-Item -LiteralPath '{str(uninstaller).replace(chr(39), chr(39)*2)}' -Force -ErrorAction SilentlyContinue; Remove-Item -Path 'HKCU:\\{uninstall_key_path}' -Recurse -Force -ErrorAction SilentlyContinue\"",
    )) + "\r\n"
    uninstaller.write_text(uninstall_script, encoding="utf-8")
    return installed_exe


def _code_from_uri(value: str | None) -> str | None:
    if not value:
        return None
    parsed = urlparse(value)
    if parsed.scheme.lower() != "smartpctechnician" or parsed.netloc.lower() != "link":
        return None
    code = parse_qs(parsed.query).get("code", [None])[0]
    return code.strip().upper() if code else None


def run_gui(initial_code: str | None = None) -> None:
    """Show the explicit, branded computer-link confirmation window."""
    import tkinter as tk
    from tkinter import messagebox

    # Show a responsive window before initializing local metadata and the HTTP client.
    root = tk.Tk()
    root.title("Smart PC Technician")
    root.geometry("420x150")
    root.resizable(False, False)
    root.configure(bg="#0d1422")
    tk.Label(
        root,
        text="Starting Smart PC Technician...",
        bg="#0d1422",
        fg="#f7f8fc",
        font=("Segoe UI", 14, "bold"),
    ).pack(expand=True)
    root.update_idletasks()

    config = AgentConfig.from_env()
    client = LinkingClient(config=config)
    info = detect_windows_device_info(config.agent_version)
    for child in root.winfo_children():
        child.destroy()

    root.title("TECH - Smart PC Technician")
    root.geometry("760x820")
    root.minsize(560, 600)
    root.configure(bg="#0d1422")

    bg = "#0d1422"
    fg = "#f7f8fc"
    muted = "#bdc6d5"
    mint = "#58dfc5"
    card_bg = "#1c2b40"
    font = "Segoe UI"

    viewport = tk.Frame(root, bg=bg)
    viewport.pack(fill="both", expand=True)
    canvas = tk.Canvas(viewport, bg=bg, highlightthickness=0)
    scrollbar = tk.Scrollbar(viewport, orient="vertical", command=canvas.yview)
    canvas.configure(yscrollcommand=scrollbar.set)
    canvas.pack(side="left", fill="both", expand=True)
    shell = tk.Frame(canvas, bg=bg, padx=34, pady=22)
    shell_window = canvas.create_window((0, 0), window=shell, anchor="nw")

    def update_scroll_region(_event=None) -> None:
        canvas.configure(scrollregion=canvas.bbox("all"))
        bounds = canvas.bbox("all")
        needs_scroll = bool(bounds and bounds[3] > canvas.winfo_height() + 2)
        if needs_scroll and not scrollbar.winfo_ismapped():
            scrollbar.pack(side="right", fill="y")
        elif not needs_scroll and scrollbar.winfo_ismapped():
            scrollbar.pack_forget()

    shell.bind("<Configure>", update_scroll_region)
    canvas.bind("<Configure>", lambda event: canvas.itemconfigure(shell_window, width=event.width))
    canvas.bind_all("<MouseWheel>", lambda event: canvas.yview_scroll(int(-event.delta / 120), "units"))
    canvas.after_idle(update_scroll_region)

    tk.Label(shell, text="T E C H", bg=bg, fg=fg, font=(font, 28, "bold")).pack(pady=(0, 1))
    tk.Label(shell, text="Smart PC Technician", bg=bg, fg=muted, font=(font, 12)).pack()

    # Native Canvas artwork keeps the packaged installer self-contained.
    artwork = tk.Canvas(shell, width=230, height=130, bg=bg, highlightthickness=0)
    artwork.pack(pady=(20, 10))
    artwork.create_oval(46, 27, 184, 128, fill="#122332", outline="", stipple="gray50")
    artwork.create_rectangle(65, 49, 165, 113, fill="#101b2a", outline="#7fa5bb", width=3)
    artwork.create_line(58, 117, 172, 117, fill="#80c9d1", width=5)
    artwork.create_line(85, 122, 145, 122, fill="#69869d", width=3)
    artwork.create_polygon(
        115, 9, 151, 23, 147, 60, 115, 83, 83, 60, 79, 23,
        fill="#218b91", outline="#91f4e0", width=3,
    )
    artwork.create_line(99, 44, 111, 56, 133, 33, fill="#e2fff9", width=5, capstyle="round", joinstyle="round")

    tk.Label(
        shell, text="COMPUTER SETUP | FINAL STEP", bg=bg, fg=muted,
        font=(font, 10, "bold"),
    ).pack(pady=(3, 8))
    tk.Label(
        shell, text="Confirm computer connection", bg=bg, fg=fg,
        font=(font, 24, "bold"), wraplength=680, justify="center",
    ).pack(pady=(0, 8))
    tk.Label(
        shell, text="Would you like to connect this computer to your account?",
        bg=bg, fg=muted, font=(font, 13), wraplength=650, justify="left",
    ).pack(fill="x", pady=(0, 18))

    device_card = tk.Frame(
        shell, bg=card_bg, highlightbackground="#40536c", highlightthickness=1, padx=20, pady=15,
    )
    device_card.pack(fill="x", pady=(0, 14))
    tk.Label(device_card, text="PC", bg=card_bg, fg=mint, font=(font, 15, "bold")).grid(
        row=0, column=0, rowspan=2, padx=(0, 14),
    )
    tk.Label(
        device_card, text=f"Computer name: {info.deviceName}", bg=card_bg, fg=fg,
        font=(font, 13, "bold"), anchor="w",
    ).grid(row=0, column=1, sticky="w")
    tk.Label(
        device_card, text=f"System: {info.osName} ({info.osVersion})", bg=card_bg, fg=muted,
        font=(font, 11), anchor="w",
    ).grid(row=1, column=1, sticky="w", pady=(3, 0))
    device_card.columnconfigure(1, weight=1)

    tk.Label(
        shell,
        text="Sync includes performance readings, Windows events, and software and update history. "
             "Personal files and passwords are never collected.",
        bg=bg, fg=muted, font=(font, 10), wraplength=680, justify="left", anchor="w",
    ).pack(fill="x", pady=(0, 12))

    if initial_code:
        code_entry = tk.Entry(shell)
        code_entry.insert(0, initial_code)
    else:
        code_row = tk.Frame(shell, bg=bg)
        code_row.pack(fill="x", pady=(0, 12))
        tk.Label(
            code_row, text="Pairing code", bg=bg, fg=fg, font=(font, 10, "bold"),
        ).pack(anchor="w", pady=(0, 5))
        code_entry = tk.Entry(
            code_row, font=("Consolas", 14), justify="center", relief="flat",
            bg="#172235", fg=fg, insertbackground=fg,
        )
        code_entry.pack(fill="x", ipady=9)

    tk.Label(
        shell,
        text="After connecting, you can monitor this computer's status and metrics. "
             "No repairs or changes will be made without your approval.",
        bg=bg, fg=muted, font=(font, 10), wraplength=680, justify="left", anchor="w",
    ).pack(fill="x", pady=(0, 12))

    consent_var = tk.BooleanVar(value=False)
    tk.Checkbutton(
        shell,
        text="I agree to connect this computer to my account and sync its data.",
        variable=consent_var,
        wraplength=640,
        justify="left",
        anchor="w",
        bg=bg,
        fg=fg,
        activebackground=bg,
        activeforeground=fg,
        selectcolor="#172235",
        font=(font, 11),
        padx=0,
        pady=8,
    ).pack(fill="x", pady=(0, 10))

    status_label = tk.Label(
        shell, text="", bg=bg, fg="#ff9ca5", font=(font, 10), wraplength=680, justify="left",
    )
    status_label.pack(fill="x")
    actions = tk.Frame(shell, bg=bg)
    actions.pack(fill="x", pady=(8, 0))

    def on_submit() -> None:
        if not consent_var.get():
            status_label.configure(text="Please check the box to confirm your consent.")
            return
        submit_btn.configure(state="disabled", text="Connecting...")
        status_label.configure(text="")
        root.update_idletasks()
        try:
            creds = client.complete_link(
                linking_code=code_entry.get(),
                explicit_consent_accepted=True,
                device_info=info,
            )
            messagebox.showinfo(
                "Computer connected",
                f"This computer is now linked to your account.\n\nDevice ID: {creds.device_id}",
                parent=root,
            )
            _launch_service_process()
            root.destroy()
        except Exception as exc:
            status_label.configure(text=str(exc))
            submit_btn.configure(state="normal", text="Confirm connection")

    submit_btn = tk.Button(
        actions,
        text="Confirm connection",
        command=on_submit,
        state="disabled",
        bg="#168a91",
        activebackground="#26ad9b",
        fg="white",
        activeforeground="white",
        disabledforeground="#aab4c1",
        relief="flat",
        font=(font, 13, "bold"),
        padx=18,
        pady=12,
        cursor="hand2",
    )
    submit_btn.pack(fill="x")
    consent_var.trace_add(
        "write",
        lambda *_args: submit_btn.configure(state="normal" if consent_var.get() else "disabled"),
    )
    tk.Button(
        actions, text="Cancel", command=root.destroy, bg=bg, fg=fg, activebackground=bg,
        activeforeground=mint, relief="flat", font=(font, 11), cursor="hand2",
    ).pack(pady=(8, 2))
    tk.Label(
        shell, text="You can disconnect it later from Settings.", bg=bg, fg=muted,
        font=(font, 9),
    ).pack(pady=(4, 0))

    root.mainloop()

def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Smart PC Technician Windows 11 Agent Setup")
    parser.add_argument("--code", help="Linking code (XXXX-XXXX) for headless CLI linking")
    parser.add_argument("--consent", action="store_true", help="Confirm explicit user consent")
    parser.add_argument("--uri", help="Application link supplied by the browser after installation")
    parser.add_argument("--service", action="store_true", help="Run the background monitoring service")
    parser.add_argument("--install", action="store_true", help="Install this setup bundle for the current Windows user")
    parser.add_argument("--smoke-test", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args(argv)

    if args.smoke_test:
        api_base_url = AgentConfig.from_env().api_base_url
        if not api_base_url.startswith(("https://", "http://localhost", "http://127.0.0.1")):
            raise RuntimeError("Embedded API configuration is invalid.")
        from collectors.metrics import MetricsCollector

        sample = MetricsCollector().collect()
        if sample.ramTotalMb <= 0 or not 0 <= sample.storageUsedPercent <= 100:
            raise RuntimeError("Packaged metric collector returned invalid core readings.")
        print("Smart PC Technician startup and CPU/RAM/storage check passed.")
        return

    if args.install:
        installed_exe = _install_self()
        try:
            already_linked = CredentialStore().load() is not None
        except Exception:  # noqa: BLE001 - an unreadable credential should open the setup UI
            already_linked = False
        launch_args = [str(installed_exe)]
        if already_linked:
            launch_args.append("--service")
        subprocess.Popen(launch_args, cwd=str(installed_exe.parent), close_fds=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if already_linked:
            from tkinter import messagebox

            messagebox.showinfo(
                "Ã˜ÂªÃ™â€¦ Ã˜ÂªÃ˜Â­Ã˜Â¯Ã™Å Ã˜Â« Ã™â€¦Ã˜Â³Ã˜Â§Ã˜Â¹Ã˜Â¯ Ã˜Â§Ã™â€žÃ™ÂÃ™â€ Ã™Å ",
                "Ã˜ÂªÃ™â€¦ Ã˜ÂªÃ˜Â­Ã˜Â¯Ã™Å Ã˜Â« Ã˜Â§Ã™â€žÃ™â€¦Ã˜Â³Ã˜Â§Ã˜Â¹Ã˜Â¯ Ã™Ë†Ã˜ÂªÃ˜Â´Ã˜ÂºÃ™Å Ã™â€ž Ã˜Â¬Ã™â€¦Ã˜Â¹ Ã˜Â§Ã™â€žÃ™â€šÃ™Å Ã˜Â§Ã˜Â³Ã˜Â§Ã˜Âª Ã™ÂÃ™Å  Ã˜Â§Ã™â€žÃ˜Â®Ã™â€žÃ™ÂÃ™Å Ã˜Â©. Ã˜Â¥Ã˜Â°Ã˜Â§ Ã™Æ’Ã™â€ Ã˜Âª Ã™â€šÃ˜Â¯ Ã˜Â³Ã˜Â¬Ã™â€žÃ˜Âª Ã˜Â§Ã™â€žÃ˜Â¯Ã˜Â®Ã™Ë†Ã™â€ž Ã˜Â¨Ã˜Â­Ã˜Â³Ã˜Â§Ã˜Â¨ Ã˜Â¬Ã˜Â¯Ã™Å Ã˜Â¯Ã˜Å’ "
                "Ã˜Â§Ã˜Â±Ã˜Â¬Ã˜Â¹ Ã˜Â¥Ã™â€žÃ™â€° Ã˜ÂµÃ™ÂÃ˜Â­Ã˜Â© Ã˜Â±Ã˜Â¨Ã˜Â· Ã˜Â§Ã™â€žÃ˜Â­Ã˜Â§Ã˜Â³Ã™Ë†Ã˜Â¨ Ã™Ë†Ã˜Â£Ã™â€ Ã˜Â´Ã˜Â¦ Ã˜Â±Ã™â€¦Ã˜Â² Ã˜Â±Ã˜Â¨Ã˜Â· Ã˜Â¬Ã˜Â¯Ã™Å Ã˜Â¯Ã˜Â§Ã™â€¹ Ã™â€žÃ™â€¡Ã˜Â°Ã˜Â§ Ã˜Â§Ã™â€žÃ˜Â­Ã˜Â³Ã˜Â§Ã˜Â¨.",
            )
        return

    if args.service:
        _start_service()
        return

    if args.code:
        client = LinkingClient()
        creds = client.complete_link(args.code, explicit_consent_accepted=args.consent)
        print(f"Linked successfully. deviceId={creds.device_id}")
        return

    run_gui(initial_code=_code_from_uri(args.uri))


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        if getattr(sys, "frozen", False):
            try:
                from tkinter import messagebox
                messagebox.showerror("Smart PC Technician setup", str(error))
            except Exception:
                print(f"Error: {error}", file=sys.stderr)
        else:
            print(f"Error: {error}", file=sys.stderr)
        sys.exit(1)
