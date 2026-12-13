"""Check keyboard navigation and layout of a generated review in Chromium."""
import argparse
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


def check_review(root, *, chromium=None):
    pages = ("index.html", "release.html", "market.html", "call.html")
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=chromium)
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
        if (root / "earnings.html").is_file():
            for width in (390, 1440):
                page.set_viewport_size({"width": width, "height": 900})
                page.emulate_media(reduced_motion="reduce")
                for name in ("review.html", "sealed.html", "proof.html", "replays.html", "compare.html"):
                    page.goto("about:blank")
                    page.set_content((root / name).read_text(encoding="utf-8"))
                    expect(page.get_by_role("navigation", name="Night Desk navigation")).to_be_visible()
                    assert page.locator("html").evaluate("doc => doc.scrollWidth <= doc.clientWidth"), (name, width)
                page.goto("about:blank")
                page.set_content((root / "earnings.html").read_text(encoding="utf-8"))
                expect(page.locator("#nd-stage")).to_contain_text("Insufficient comparable events")
                expect(page.locator("#nd-stage")).not_to_contain_text("Revenue exceeded the top of guidance")
                call = page.get_by_role("navigation", name="Replay stages").get_by_role("link", name="Call review")
                call.focus()
                call.press("Enter")
                expect(page.locator("#nd-stage")).to_contain_text("Revenue exceeded the top of guidance")
                expect(call).to_have_attribute("aria-current", "step")
                assert page.locator("html").evaluate("doc => doc.scrollWidth <= doc.clientWidth"), width
                if width == 390:
                    page.goto("about:blank")
                    page.set_content((root / "compare.html").read_text(encoding="utf-8"))
                    page.locator('[data-issuer-choice="NVDA"]').click()
                    expect(page.locator('[data-issuer-choice="NVDA"]')).to_have_attribute("aria-pressed", "true")
                    expect(page.locator('.plot [data-issuer="AMD"]:visible')).to_have_count(0)
                    page.get_by_role("button", name="Vs Nasdaq").click()
                    expect(page.locator('[data-return-chart="relative"]')).to_be_visible()
                    summary = page.locator("[data-filtered-summary]")
                    expect(summary).to_contain_text("underperformed")
                    scope = page.locator("[data-summary-scope]")
                    assert scope.inner_text().startswith(page.locator("#eps-matches").inner_text())
                    expect(scope).to_contain_text("relative to Nasdaq")
                    page.goto("about:blank")
                    page.set_content((root / "sealed.html").read_text(encoding="utf-8"))
                    expect(page.locator(".nd-dot-range b")).to_have_count(11)
        print("Checked keyboard navigation and the +10% comparison at 320, 390, and 1440 CSS pixels.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="generated account-free review directory")
    parser.add_argument("--chromium", help="optional path to an installed Chromium executable")
    args = parser.parse_args()
    check_review(args.root, chromium=args.chromium)
