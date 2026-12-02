"""Quick launcher and maintenance actions for Xiaoyu Desktop Monitor."""
from __future__ import annotations

import os
import subprocess
import threading
import time
import webbrowser

import psutil

import config

DETACHED_FLAGS = 0x00000008 | 0x00000200  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP


def open_url(url: str) -> None:
    webbrowser.open(url)


def open_astrbot_webui() -> None:
    open_url(config.URL_ASTRBOT_WEBUI)


def open_neronet_webui() -> None:
    open_url(config.URL_NERONET_WEBUI)


def open_lan_dashboard() -> None:
    open_url(f"http://127.0.0.1:{config.MONITOR_HTTP_PORT}")


def open_ai_studio_billing() -> None:
    open_url(config.URL_AI_STUDIO_BILLING)


def open_bailian_billing() -> None:
    open_url(config.URL_BAILIAN_BILLING)


def open_logs_dir() -> None:
    if config.LOGS_DIR.exists():
        os.startfile(str(config.LOGS_DIR))


def launch_antigravity() -> bool:
    if config.ANTIGRAVITY_EXE.exists():
        subprocess.Popen(
            [str(config.ANTIGRAVITY_EXE)],
            creationflags=DETACHED_FLAGS,
            close_fds=True,
        )
        return True
    return False


def restart_astrbot_async(on_done=None) -> None:
    """Stop headless AstrBot backend and relaunch via start_xiaoyu_stack.bat."""

    def _worker() -> None:
        for proc in psutil.process_iter(["pid", "name", "cmdline"]):
            try:
                name = (proc.info["name"] or "").lower()
                cmd = " ".join(proc.info["cmdline"] or []).lower()
                if name == "python.exe" and "launch_backend.py" in cmd:
                    proc.terminate()
                    try:
                        proc.wait(timeout=5)
                    except psutil.TimeoutExpired:
                        proc.kill()
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue

        time.sleep(1.5)
        if config.STACK_BAT.exists():
            subprocess.Popen(
                ["explorer.exe", str(config.STACK_BAT)],
                creationflags=DETACHED_FLAGS,
                close_fds=True,
            )
        if on_done:
            on_done()

    threading.Thread(target=_worker, daemon=True).start()
