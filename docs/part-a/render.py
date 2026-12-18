"""Rebuild the two print editions with local fonts and no network requests."""

from pathlib import Path
from playwright.sync_api import sync_playwright

here = Path(__file__).resolve().parent
with sync_playwright() as pw:
    browser = pw.chromium.launch(channel="chrome")
    page = browser.new_page(offline=True)
    page.emulate_media(media="print")
    for lang in ("en", "fr"):
        path = here / f"system-{lang}.html"
        page.goto(path.as_uri())
        page.evaluate("document.fonts.ready")
        assert page.evaluate(
            "document.querySelectorAll('img').length===5 && [...document.images].every(x=>x.naturalWidth)"
        )
        gaps = page.evaluate(
            """()=>Array.from(document.querySelectorAll('article'), a=>
          Math.floor(a.querySelector('footer').getBoundingClientRect().top-a.querySelector('main').getBoundingClientRect().bottom))"""
        )
        print(lang, gaps)
        assert len(gaps) == 5 and min(gaps) > 10
        page.pdf(
            path=path.with_suffix(".pdf"),
            print_background=True,
            prefer_css_page_size=True,
            tagged=True,
            outline=True,
        )
    browser.close()
