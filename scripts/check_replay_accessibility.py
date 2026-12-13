"""Check keyboard navigation and layout of a generated review in Chromium."""
import argparse
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


def check_review(root):
    pages = ("index.html", "release.html", "market.html", "call.html")
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(viewport={"width": 320, "height": 740})
        for name in pages:
            page.goto("about:blank")
            page.set_content((root / name).read_text(encoding="utf-8"))
            jump = page.get_by_role("link", name="Jump to observations and sources")
            expect(jump).to_be_visible()
            jump.focus()
            jump.press("Enter")
            observations = page.get_by_role("table", name="Available observations and sources")
            expect(observations).to_be_focused()
            assert page.locator("html").evaluate("doc => doc.scrollWidth <= doc.clientWidth"), name
            source = observations.locator("#obs-study_eps_reference").get_by_role("link")
            expect(source).to_be_visible()
            expect(source).to_have_attribute("href", "https://www.newsquawk.com/headlines/"
                                            "newsquawk-daily-us-earnings-estimates---17th-november-hd-dis-nvda")

        page.set_content((root / "compare.html").read_text(encoding="utf-8"))
        page.evaluate("location.hash = 'eps-surprise-threshold'")
        expect(page.get_by_label("Minimum EPS surprise")).to_have_value("10")
        expect(page.locator("#eps-matches")).to_have_text("9 matching EPS events")
        expect(page.locator("#eps-observed-returns")).to_contain_text("MU 4/6")
        print("Checked four replay stages and the +10% comparison at 320 CSS pixels.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="generated account-free review directory")
    check_review(parser.parse_args().root)
