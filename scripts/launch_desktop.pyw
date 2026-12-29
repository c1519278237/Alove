"""Click-to-open GUIYIN, with one persistent local backend shared by the web app."""

import ctypes
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PORT = 8018
URL = f"http://127.0.0.1:{PORT}"


def healthy():
    try:
        with urllib.request.urlopen(URL + "/health", timeout=1) as response:
            body = json.load(response)
        with urllib.request.urlopen(
            URL + "/api/v1/portal/status", timeout=1
        ) as response:
            portal = json.load(response)
        return body.get("status") == "ok" and portal.get("version") == "2.0"
    except Exception:
        return False


def main():
    os.chdir(ROOT)
    logs = ROOT / "data" / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    if not healthy():
        env = os.environ.copy()
        # An absolute path prevents a different working directory from creating a new database.
        env["DATABASE_URL"] = "sqlite:///" + (ROOT / "guiyin.db").as_posix()
        env["MEDIA_STORAGE_DIR"] = str(ROOT / "data" / "media")
        with (logs / "desktop-api.log").open("ab") as output:
            subprocess.Popen(
                [
                    str(ROOT / ".venv/Scripts/python.exe"),
                    "-m",
                    "uvicorn",
                    "app.main:app",
                    "--app-dir",
                    str(ROOT / "services/api"),
                    "--host",
                    "127.0.0.1",
                    "--port",
                    str(PORT),
                ],
                cwd=ROOT,
                env=env,
                stdout=output,
                stderr=output,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
        for _ in range(80):
            if healthy():
                break
            time.sleep(0.25)
        else:
            raise RuntimeError(
                "归音未能启动，请查看 data/logs/desktop-api.log。端口 8018 可能被占用。"
            )
    if "--server-only" in sys.argv:
        print(URL)
        return
    if "--web" in sys.argv:
        import webbrowser

        webbrowser.open(URL)
        return
    try:
        import webview

        webview.create_window(
            "归音 · 让牵挂，有回应",
            URL,
            width=1380,
            height=900,
            min_size=(760, 600),
            background_color="#11274b",
        )
        webview.start(
            gui="edgechromium",
            private_mode=False,
            storage_path=str(ROOT / "data" / "desktop-profile"),
        )
    except Exception:
        import webbrowser

        webbrowser.open(URL)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        ctypes.windll.user32.MessageBoxW(0, str(exc), "归音启动提示", 0x10)
