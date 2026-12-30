import os
import signal
import socket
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


def is_port_in_use(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.25)
        return sock.connect_ex(("127.0.0.1", port)) == 0


def wait_for_server(url: str, timeout: float = 15.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(f"{url}/_stcore/health", timeout=1):
                return
        except Exception:
            time.sleep(0.2)


def stop_process_group(proc: subprocess.Popen | None) -> None:
    if not proc or proc.poll() is not None:
        return
    try:
        pgid = os.getpgid(proc.pid)
        os.killpg(pgid, signal.SIGTERM)
        proc.wait(timeout=3)
    except ProcessLookupError:
        return
    except subprocess.TimeoutExpired:
        try:
            os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
        except ProcessLookupError:
            pass
    except Exception:
        proc.terminate()
        try:
            proc.wait(timeout=2)
        except subprocess.TimeoutExpired:
            proc.kill()


def main() -> None:
    if is_port_in_use(PORT):
        raise RuntimeError(
            f"Port {PORT} is already in use. Quit the existing Streamlit/desktop instance first."
        )

    env = os.environ.copy()
    env["SPOTIFY_DESKTOP"] = "1"

    proc = subprocess.Popen(
        [
            str(STREAMLIT_BIN),
            "run",
            str(APP_PATH),
            f"--server.port={PORT}",
            "--server.headless=true",
            "--browser.gatherUsageStats=false",
        ],
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )

    try:
        wait_for_server(URL)
        window = webview.create_window(
            "Spotify Library Manager",
            URL,
            width=1200,
            height=850,
            min_size=(900, 600),
        )

        def on_closing() -> None:
            stop_process_group(proc)

        window.events.closing += on_closing
        webview.start()
    finally:
        stop_process_group(proc)


if __name__ == "__main__":
    main()
