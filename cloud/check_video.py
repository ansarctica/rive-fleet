"""Verify the public walkthrough without recording or changing any accounts."""

import os
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright


def check(origin="http://127.0.0.1:8787"):
    origin = origin.rstrip("/")
    errors = []

    def until(expr):
        # The website's content policy disallows wait_for_function's eval.
        deadline = time.monotonic() + 20
        while not page.evaluate(expr):
            if time.monotonic() > deadline:
                raise AssertionError((expr, errors))
            page.wait_for_timeout(100)

    def capture(name):
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        if directory := os.environ.get("RIVE_TEST_OUTPUT"):
            page.screenshot(path=Path(directory) / f"{name}.png", full_page=True)

    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome")
        page = browser.new_page(viewport={"width": 1366, "height": 870})
        page.on("pageerror", lambda err: errors.append(str(err)))
        page.goto(origin + "/demo")
        until("document.querySelector('video').duration > 278")
        capture("video")
        page.click("#play")
        until("document.querySelector('video').currentTime > 0.1")
        page.click('button[lang="fr"]')
        until(
            "Array.from(document.querySelector('video').textTracks).some(t => t.language === 'fr' && t.mode === 'showing' && t.cues?.length === 95)"
        )
        assert (
            page.locator('[data-file="sample"]').get_attribute("href")
            == "/sample-fr.pdf"
        )
        chapters = page.locator("button[data-t]").all()
        assert len(chapters) == 8
        for chapter in chapters[1:] + chapters[:1]:
            start = float(chapter.get_attribute("data-t"))
            chapter.click()
            until(f"""() => {{
                const v = document.querySelector('video');
                return !v.paused && !v.seeking && v.currentTime >= {start}
                  && v.currentTime < {start + 4} && v.readyState >= 2;
            }}""")
            until(
                f"Number(document.querySelector('[aria-current=true]').dataset.t) === {start}"
            )
        for width in [390, 320]:
            page.set_viewport_size({"width": width, "height": 820})
            page.goto(origin + "/demo?lang=fr&t=219.52")
            until(
                "Math.abs(document.querySelector('video').currentTime - 219.52) < 0.1"
            )
            until(
                "document.querySelector('[aria-current=true]').dataset.t === '219.52'"
            )
            capture("video-mobile-" + str(width))
            page.goto(origin + "/")
            page.wait_for_selector(".demoBar a.demoSwitch")
            assert page.locator(".demoBar").inner_text().strip() == "Chauffeurs"
            capture("dashboard-" + str(width))
        assert not errors, errors
        browser.close()
    print(
        "Video playback, 8 chapters, French subtitles, deep links and small screens passed."
    )


if __name__ == "__main__":
    check(*sys.argv[1:])
