"""LexiMed in its own window, like a desktop app (no browser tab).

Starts the local server in the background and shows the page in a native
window (WKWebView on macOS, through pywebview). Closing the window quits.

    scripts/mac.sh window        or        python desktop.py
"""
from __future__ import annotations

import os
import sys
import threading
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
HOST = os.environ.get("LEXIMED_HOST", "127.0.0.1")
PORT = int(os.environ.get("LEXIMED_PORT", "8000"))
URL = f"http://{HOST}:{PORT}/"


def server_up() -> bool:
    try:
        with urllib.request.urlopen(URL, timeout=0.5):
            return True
    except Exception:
        return False


def start_server() -> None:
    import uvicorn

    import server

    uvicorn.run(server.app, host=HOST, port=PORT, log_level="warning")


def mac_branding() -> None:
    """Name the menu bar entry and Dock icon LexiMed instead of Python."""
    if sys.platform != "darwin":
        return
    try:
        from AppKit import NSApplication, NSImage
        from Foundation import NSBundle

        info = NSBundle.mainBundle().infoDictionary()
        info["CFBundleName"] = "LexiMed"
        icon = ROOT / "assets" / "macos" / "LexiMed.icns"
        if icon.exists():
            img = NSImage.alloc().initWithContentsOfFile_(str(icon))
            NSApplication.sharedApplication().setApplicationIconImage_(img)
    except Exception:
        pass


def main() -> None:
    import webview

    os.chdir(ROOT)
    sys.path.insert(0, str(ROOT))
    if not server_up():
        threading.Thread(target=start_server, daemon=True).start()
        for _ in range(300):  # first start loads Whisper bits, give it time
            if server_up():
                break
            time.sleep(0.1)

    webview.settings["ALLOW_DOWNLOADS"] = True
    webview.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"] = True
    mac_branding()
    webview.create_window(
        "LexiMed", URL,
        width=1360, height=880, min_size=(980, 640),
        background_color="#ffffff", text_select=True,
    )
    webview.start(private_mode=False, storage_path=str(Path.home() / "Library" / "Application Support" / "LexiMed"))


if __name__ == "__main__":
    main()
