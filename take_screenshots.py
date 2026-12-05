"""
take_screenshots.py
-------------------
Takes screenshots of the running Student Insight system for the thesis
(Appendix D). The server must already be running (start.bat).

Output: the "screenshots" folder inside the project.
Your email and password are typed here only to sign in; they are not saved.
"""

import getpass
import sys
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:5000"
OUT = Path(__file__).resolve().parent / "screenshots"
OUT.mkdir(exist_ok=True)
VIEWPORT = {"width": 1366, "height": 800}


def server_is_up():
    try:
        urllib.request.urlopen(BASE + "/login", timeout=5)
        return True
    except Exception:
        return False


def launch(p):
    for channel in ("chrome", "msedge"):
        try:
            return p.chromium.launch(channel=channel)
        except Exception:
            continue
    print("Could not open Chrome or Edge. Please install Google Chrome and try again.")
    sys.exit(1)


def shot(page, name, path):
    page.goto(BASE + path)
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(2000)  # let the charts finish drawing
    page.screenshot(path=str(OUT / name), full_page=True)
    print("saved", name)


def main():
    if not server_is_up():
        print("The server is not running. Double-click start.bat first, then run this again.")
        input("Press Enter to close...")
        sys.exit(1)

    email = input("Login email: ").strip()
    password = getpass.getpass("Password (hidden while typing): ")

    with sync_playwright() as p:
        browser = launch(p)

        # ---- public pages first (not signed in) ----
        anon = browser.new_context(viewport=VIEWPORT)
        pg = anon.new_page()
        shot(pg, "7_login.png", "/login")
        shot(pg, "7_signup.png", "/signup")
        anon.close()

        # ---- signed-in pages ----
        ctx = browser.new_context(viewport=VIEWPORT)
        page = ctx.new_page()
        page.goto(BASE + "/login")
        page.fill("input[name=email]", email)
        page.fill("input[name=password]", password)
        page.click("button[type=submit]")
        page.wait_for_load_state("networkidle")
        if "/login" in page.url:
            print("Sign-in failed. Check the email and password and try again.")
            input("Press Enter to close...")
            sys.exit(1)

        shot(page, "1_dashboard.png", "/")
        shot(page, "2_college_overview.png", "/college")
        shot(page, "3_dropout_watchlist.png", "/dropouts")

        # first student on the watch list -> student detail page
        page.goto(BASE + "/dropouts")
        href = page.eval_on_selector("a[href^='/student/']", "e => e.getAttribute('href')")
        shot(page, "4_student_detail.png", href)

        # prediction page: fill the identity fields and calculate a result
        page.goto(BASE + "/predict")
        page.wait_for_load_state("networkidle")
        try:
            page.fill("input[name=roll_no]", "CS-1-0001")
            page.fill("input[name=student_name]", "Sample Student")
            page.fill("input[name=father_name]", "Sample Father")
            page.fill("input[name=father_mobile]", "0300-1234567")
            page.fill("input[name=father_email]", "parent@example.com")
            page.locator("form button[type=submit]").last.click()
            page.wait_for_load_state("networkidle")
        except Exception as e:  # still take the plain form if anything differs
            print("note: could not submit the prediction form:", e)
        page.wait_for_timeout(2000)
        page.screenshot(path=str(OUT / "5_new_prediction.png"), full_page=True)
        print("saved 5_new_prediction.png")

        shot(page, "6_automatic_reports.png", "/reports")
        browser.close()

    print("\nDone. Screenshots are in:", OUT)
    input("Press Enter to close...")


if __name__ == "__main__":
    main()
