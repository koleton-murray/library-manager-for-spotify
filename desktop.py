import subprocess
import sys
import time
import urllib.request
from pathlib import Path

if sys.platform == "darwin":
    try:
        from Foundation import NSBundle

        bundle = NSBundle.mainBundle()
        info = bundle.localizedInfoDictionary() or bundle.infoDictionary()
        if info:
            info["CFBundleName"] = "Spotify Library Manager"
    except ImportError:
        pass

import webview

PORT = 8501
URL = f"http://localhost:{PORT}"
APP_PATH = Path(__file__).parent / "app.py"
STREAMLIT_BIN = Path(sys.executable).parent / "streamlit"


def wait_for_server(url: str, timeout: float = 15.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(f"{url}/_stcore/health", timeout=1):
                return
        except Exception:
            time.sleep(0.2)


def main() -> None:
    proc = subprocess.Popen(
        [
            str(STREAMLIT_BIN),
            "run",
            str(APP_PATH),
            f"--server.port={PORT}",
            "--server.headless=true",
            "--browser.gatherUsageStats=false",
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    try:
        wait_for_server(URL)
        webview.create_window(
            "Spotify Library Manager",
            URL,
            width=1200,
            height=850,
            min_size=(900, 600),
        )
        webview.start()
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            proc.kill()


if __name__ == "__main__":
    main()
