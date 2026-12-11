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


def allow_microphone() -> None:
    """Let the page use the microphone, with the macOS permission prompt.

    An embedded WKWebView hides navigator.mediaDevices unless its media
    preferences are switched on, and pywebview has no media-capture handler.
    With both in place the page's getUserMedia() goes to macOS, which shows its
    own "LexiMed would like to access the microphone" prompt the first time.
    """
    if sys.platform != "darwin":
        return
    import objc
    from webview.platforms import cocoa

    Base = cocoa.BrowserView.BrowserDelegate

    def enable_media(webview) -> None:
        prefs = webview.configuration().preferences()
        for key in ("mediaDevicesEnabled", "mediaStreamEnabled"):
            try:
                prefs.setValue_forKey_(True, key)
            except Exception:
                pass

    class LexiDelegate(Base):
        # Runs before every page load, so the preferences are on before the page starts.
        def webView_decidePolicyForNavigationAction_decisionHandler_(self, webview, action, handler):
            enable_media(webview)
            objc.super(LexiDelegate, self).webView_decidePolicyForNavigationAction_decisionHandler_(
                webview, action, handler)

        def webView_requestMediaCapturePermissionForOrigin_initiatedByFrame_type_decisionHandler_(
            self, webview, origin, frame, media_type, handler
        ):
            handler(1)  # WKPermissionDecisionGrant: macOS still asks the user

    cocoa.BrowserView.BrowserDelegate = LexiDelegate


def fetch_pdf(src) -> tuple[bytes, str]:
    """A PDF from the local server, and its suggested file name.

    src is one document's path (/api/consultations/<cid>/docs/<key>), or a list
    of {cid, key} to get them all in one PDF.
    """
    import json
    import re
    from urllib.parse import unquote

    if isinstance(src, list):
        req = urllib.request.Request(
            URL.rstrip("/") + "/api/bundle/pdf", data=json.dumps({"items": src}).encode(),
            headers={"Content-Type": "application/json"}, method="POST")
    elif isinstance(src, str) and src.startswith("/api/"):
        req = urllib.request.Request(URL.rstrip("/") + src + "/pdf")
    else:
        raise ValueError("bad document path")
    with urllib.request.urlopen(req, timeout=300) as r:
        cd = r.headers.get("content-disposition") or ""
        m = re.search(r'filename\*?=(?:UTF-8\'\')?"?([^";]+)', cd, re.I)
        return r.read(), unquote(m.group(1)) if m else "document.pdf"


class Bridge:
    """Called from the page as window.pywebview.api.*

    WKWebView cannot print an iframe or save a blob download on its own, so the
    document buttons go through macOS directly: the native print panel and the
    native Save dialog.
    """

    def print_doc(self, src) -> bool:
        import Quartz
        from AppKit import NSPrintInfo
        from Foundation import NSData
        from PyObjCTools import AppHelper
        from webview.platforms import cocoa

        data, _ = fetch_pdf(src)

        def run() -> None:
            doc = Quartz.PDFDocument.alloc().initWithData_(NSData.dataWithBytes_length_(data, len(data)))
            info = NSPrintInfo.sharedPrintInfo().copy()
            op = doc.printOperationForPrintInfo_scalingMode_autoRotate_(info, Quartz.kPDFPrintPageScaleToFit, True)
            window = next(iter(cocoa.BrowserView.instances.values())).window
            op.runOperationModalForWindow_delegate_didRunSelector_contextInfo_(window, None, None, None)

        AppHelper.callAfter(run)
        return True

    def save_pdf(self, src) -> str:
        import webview

        data, name = fetch_pdf(src)
        win = webview.windows[0]
        chosen = win.create_file_dialog(
            webview.FileDialog.SAVE, directory=str(Path.home() / "Downloads"), save_filename=name,
        )
        if not chosen:
            return ""
        path = Path(chosen if isinstance(chosen, str) else chosen[0])
        if path.suffix.lower() != ".pdf":
            path = path.with_suffix(".pdf")
        path.write_bytes(data)
        return str(path)

    def open_mic_settings(self) -> None:
        # Only needed if the microphone was refused once: macOS will not ask again.
        import subprocess
        subprocess.Popen(["open", "x-apple.systempreferences:com.apple.preference.security?Privacy_Microphone"])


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
    allow_microphone()
    webview.create_window(
        "LexiMed", URL,
        width=1360, height=880, min_size=(980, 640),
        background_color="#ffffff", text_select=True, js_api=Bridge(),
    )
    webview.start(private_mode=False, storage_path=str(Path.home() / "Library" / "Application Support" / "LexiMed"))


if __name__ == "__main__":
    main()
