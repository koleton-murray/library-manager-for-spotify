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
            info["CFBundleName"] = "Library Manager for Spotify"
    except ImportError:
        pass

import webview

DEFAULT_PORT = 8501
APP_PATH = Path(__file__).parent / "app.py"
STREAMLIT_BIN = Path(sys.executable).parent / "streamlit"


def is_port_in_use(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.25)
        return sock.connect_ex(("127.0.0.1", port)) == 0


def find_available_port(preferred: int = DEFAULT_PORT) -> int:
    if not is_port_in_use(preferred):
        return preferred
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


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
    port = find_available_port(DEFAULT_PORT)
    url = f"http://localhost:{port}"

    env = os.environ.copy()
    env["SPOTIFY_DESKTOP"] = "1"

    proc = subprocess.Popen(
        [
            str(STREAMLIT_BIN),
            "run",
            str(APP_PATH),
            f"--server.port={port}",
            "--server.headless=true",
            "--browser.gatherUsageStats=false",
        ],
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )

    try:
        wait_for_server(url)
        window = webview.create_window(
            "Library Manager for Spotify",
            url,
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
