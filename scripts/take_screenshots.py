"""
take_screenshots.py
-------------------
Takes a screenshot of every page of the project and saves them in
thesis/screenshots/  (01_dashboard.png, 02_college_overview.png, ...).

It starts the app by itself, opens each page in your installed Google Chrome
(or Microsoft Edge), and stops the app again when it is done. It does NOT send
any report, e-mail or SMS: it only opens pages.

How to run (easiest): double-click  take_screenshots.bat
Or from the project folder:

    venv\\Scripts\\python.exe -m pip install playwright      (only the first time)
    venv\\Scripts\\python.exe scripts\\take_screenshots.py

Options:
    --dark     dark theme (the default is the light theme, which prints better)

Close the normal app window first: this script needs port 5000 for itself.
"""

import argparse
import os
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "thesis" / "screenshots"
PORT = 5000
BASE = f"http://127.0.0.1:{PORT}"
VIEWPORT = {"width": 1440, "height": 900}
MAX_HEIGHT = 2400  # very long pages are cut here so the image stays readable

# Shown only while sign-in is required (the first run of the app)
AUTH_PAGES = [
    ("00a_sign_in", "/login"),
    ("00b_sign_up", "/signup"),
]

# Shown with sign-in switched off, so every page opens directly
PAGES = [
    ("01_dashboard", "/"),
    ("02_college_overview", "/college"),
    ("03_dropout_watchlist", "/dropouts"),
    ("04_performance_evaluation", "/evaluation"),
    ("05_program_breakdown", "/programs"),
    ("06_program_detail", "/program/" + quote("Computer Science")),
    ("07_student_records", "/students"),
    ("08_student_detail", "STUDENT"),  # replaced by the first student that exists
    ("09_find_student", "/search"),
    ("10_compare_students", "/compare"),
    ("11_new_prediction_live", "/predict"),
    ("12_notifications_alerts", "/notifications"),
    ("13_extra_bonus_sms", "/notifications/appreciation"),
    ("14_automatic_reports", "/reports"),
    ("15_complaints", "/complaints"),
    ("16_analytics", "/analytics"),
    ("17_about_project", "/about"),
    ("18_student_parent_help", "/student-help"),
]


def port_in_use() -> bool:
    s = socket.socket()
    s.settimeout(1)
    try:
        s.connect(("127.0.0.1", PORT))
        return True
    except OSError:
        return False
    finally:
        s.close()


def start_server(require_login: bool, log_path: Path):
    """Runs the app WITHOUT its start-up block, so the automatic report and SMS
    schedules never start. Returns the process."""
    backend = str(ROOT / "app" / "backend")
    code = (
        f"import sys; sys.path.insert(0, {backend!r}); "
        f"from app import app; app.run(host='127.0.0.1', port={PORT}, debug=False, use_reloader=False)"
    )
    env = dict(os.environ, REQUIRE_LOGIN="1" if require_login else "0", PYTHONIOENCODING="utf-8")
    log = open(log_path, "wb")
    proc = subprocess.Popen([sys.executable, "-c", code], cwd=ROOT, env=env, stdout=log, stderr=log)
    deadline = time.time() + 120
    while time.time() < deadline:
        if proc.poll() is not None:
            log.close()
            tail = log_path.read_text(encoding="utf-8", errors="replace")[-1800:]
            raise RuntimeError("The app stopped while starting:\n" + tail)
        try:
            urllib.request.urlopen(BASE + "/student-help", timeout=3)
            return proc
        except (urllib.error.URLError, OSError):
            time.sleep(1)
    proc.terminate()
    raise RuntimeError("The app did not start within 2 minutes.")


def stop_server(proc) -> None:
    proc.terminate()
    try:
        proc.wait(timeout=8)
    except subprocess.TimeoutExpired:
        proc.kill()
    for _ in range(20):  # wait until the port is free again
        if not port_in_use():
            break
        time.sleep(0.5)


def shoot(page, name: str, path: str) -> bool:
    try:
        page.goto(BASE + path, wait_until="networkidle", timeout=60000)
        page.wait_for_timeout(1500)  # let the charts finish drawing
        if path == "/predict":  # wait for the live prediction to appear
            try:
                page.wait_for_function(
                    "(() => { const e = document.getElementById('liveMarks'); return e && /\\d/.test(e.textContent); })()",
                    timeout=10000,
                )
            except Exception:  # noqa: BLE001
                pass
        height = page.evaluate("Math.max(document.documentElement.scrollHeight, document.body.scrollHeight)")
        page.screenshot(
            path=str(OUT / f"{name}.png"),
            full_page=True,
            clip={"x": 0, "y": 0, "width": VIEWPORT["width"], "height": min(int(height), MAX_HEIGHT)},
        )
        print(f"  ok       {name}.png   ({path})")
        return True
    except Exception as exc:  # noqa: BLE001
        print(f"  SKIPPED  {name}   ({path}): {str(exc)[:110]}")
        return False


def first_student_path(context) -> str:
    for student_id in range(1, 80):
        try:
            if context.request.get(f"{BASE}/student/{student_id}").status == 200:
                return f"/student/{student_id}"
        except Exception:  # noqa: BLE001
            continue
    return "/students"


def main() -> int:
    ap = argparse.ArgumentParser(description="Take a screenshot of every page.")
    ap.add_argument("--dark", action="store_true", help="use the dark theme")
    args = ap.parse_args()

    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("\nThe 'playwright' package is not installed. Run this once, then run the script again:\n")
        print(f'    "{sys.executable}" -m pip install playwright\n')
        return 1

    if port_in_use():
        print("\nPort 5000 is already in use. Close the running app window first, then run this again.\n")
        return 1

    OUT.mkdir(parents=True, exist_ok=True)
    log_path = OUT / "_server.log"
    theme = "dark" if args.dark else "light"
    done = skipped = 0

    with sync_playwright() as pw:
        browser, last_error = None, None
        for channel in ("chrome", "msedge"):  # uses the browser already on the computer
            try:
                browser = pw.chromium.launch(channel=channel)
                break
            except Exception as exc:  # noqa: BLE001
                last_error = exc
        if browser is None:
            print("\nCould not open Google Chrome or Microsoft Edge:", str(last_error)[:200])
            return 1

        context = browser.new_context(viewport=VIEWPORT, device_scale_factor=1)
        context.add_init_script(f"try {{ localStorage.setItem('theme', '{theme}'); }} catch (e) {{}}")
        page = context.new_page()

        print(f"\nPart 1 of 2: sign-in and sign-up pages (theme: {theme})")
        proc = start_server(True, log_path)
        try:
            for name, path in AUTH_PAGES:
                if shoot(page, name, path):
                    done += 1
                else:
                    skipped += 1
        finally:
            stop_server(proc)

        print("\nPart 2 of 2: all dashboard pages")
        proc = start_server(False, log_path)
        try:
            student_path = first_student_path(context)
            for name, path in PAGES:
                if path == "STUDENT":
                    path = student_path
                if shoot(page, name, path):
                    done += 1
                else:
                    skipped += 1
        finally:
            stop_server(proc)
            browser.close()

    try:
        log_path.unlink()
    except OSError:
        pass
    print(f"\nFinished: {done} screenshots saved in {OUT}")
    if skipped:
        print(f"{skipped} page(s) were skipped (see the messages above).")
    print("Tell Claude when it is done and it will put them into the thesis.\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
