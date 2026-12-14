"""Check the account-free journey against the generated review on a local HTTP origin."""
import argparse
import csv
import json
import sys
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from functools import partial
from gzip import compress
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright


def check_contrast(page, selector, minimum=4.5):
    """Check rendered solid-color pairs at representative reading and interaction points."""
    for node in page.locator(selector).all():
        ratio = node.evaluate(r"""node => {
          const rgb = value => value.match(/[0-9.]+/g).map(Number);
          const luminance = rgb => rgb.slice(0,3).reduce((total, value, index) => {
            const channel = value / 255;
            return total + [0.2126, 0.7152, 0.0722][index] *
              (channel <= 0.04045 ? channel / 12.92 : ((channel + 0.055) / 1.055) ** 2.4);
          }, 0);
          let background;
          for (let parent = node; parent; parent = parent.parentElement) {
            const color = rgb(getComputedStyle(parent).backgroundColor);
            if (color.length === 3 || color[3] === 1) {
              background = color;
              break;
            }
          }
          if (!background) return 0;
          const foreground = rgb(getComputedStyle(node).color);
          if (foreground.length === 4 && foreground[3] !== 1) return 0;
          const [dark, light] = [luminance(foreground), luminance(background)].sort((a, b) => a - b);
          return (light + 0.05) / (dark + 0.05);
        }""")
        assert ratio >= minimum, (selector, node.inner_text(), round(ratio, 2))


def expected_micron_outcome(page, base_url):
    from nightdesk.micron_forks import SEAL_FILE

    stem = SEAL_FILE.removesuffix("-seal.json")
    for stage, suffix in (("scored", "market"), ("awaiting-close", "release")):
        receipt = page.request.get(base_url + f"{stem}-{suffix}-receipt.json")
        if receipt.ok:
            eps = Decimal(receipt.json()["reported_adjusted_eps"]["value"])
            return stage, f"${eps:.2f} adjusted diluted EPS per share"
        assert receipt.status == 404, (receipt.url, receipt.status)
    return "awaiting-release", "No verified release is included yet"


def verify_journey(page, base_url):
    state_response = page.request.get(base_url + "nightly-state.json")
    state = state_response.json() if state_response.ok else None
    page.clock.set_fixed_time(datetime(2026, 12, 13, 15, tzinfo=UTC))
    page.goto(base_url + "review.html")
    expect(page.locator("[data-latest-replay]")).to_have_text("Latest archived replay · AVGO · Q4 FY2026")
    expect(page.locator("[data-latest-replay]")).to_have_attribute("href", "avgo-fy26q4/release.html")
    coverage = page.get_by_text("Review coverage", exact=True)
    coverage.press("Enter")
    expect(page.locator(".nd-coverage")).to_be_visible()
    coverage.press("Enter")
    expect(page.locator(".nd-coverage")).to_be_hidden()
    if page.viewport_size["width"] < 760:
        mobile = page.locator(".nd-mobile-nav")
        more = mobile.locator("summary")
        proof = mobile.get_by_role("link", name="Proof on Archil")
        expect(proof).to_be_hidden()
        more.focus()
        more.press("Enter")
        expect(proof).to_be_visible()
        ask = mobile.get_by_role("link", name="Ask Night Desk")
        expect(ask).to_have_attribute("href", "ask.html")
        proof.press("Escape")
        expect(proof).to_be_hidden()
        expect(more).to_be_focused()
        more.press("Enter")
        proof.press("Enter")
        expect(page).to_have_url(base_url + "proof.html")
    else:
        expect(page.locator(".nd-desktop-nav").get_by_role("link", name="Proof on Archil")).to_be_visible()
        expect(page.locator(".nd-desktop-nav").get_by_role("link", name="Ask Night Desk")).to_have_attribute("href", "ask.html")
    page.goto(base_url + "earnings-week.html")
    coverage_details = page.get_by_text("Coverage of new call discovery", exact=True)
    coverage_details.press("Enter")
    calendar = page.request.get(base_url + "earnings-calendar.json").json()
    discovery = calendar["discovery"]
    issuer_hosts = {event["ticker"]: urlsplit(event["source_url"]).hostname for event in calendar["events"]}
    coverage_rows = coverage_details.locator("..").get_by_role("listitem")
    labels = {"index_checked": "Announcement links reviewed",
              "no_parseable_links": "No scheduling announcement links found",
              "index_unavailable": "Issuer index unavailable"}
    expect(coverage_rows).to_have_count(len(discovery["issuers"]))
    for row, item in zip(coverage_rows.all(), discovery["issuers"], strict=True):
        expect(row).to_contain_text(f'{item["ticker"]} · {labels[item["status"]]}')
        if item["ticker"] in ("ACN", "MU", "NKE", "ORCL"):
            href = row.get_by_role("link", name="announcement index").get_attribute("href")
            assert urlsplit(href).scheme == "https" and urlsplit(href).hostname == issuer_hosts[item["ticker"]]
            if "index_url" in item:
                assert href == item["index_url"]
    coverage_details.press("Enter")
    week_nav = page.get_by_role("navigation", name="Earnings calendar weeks")
    assert week_nav.bounding_box()["y"] < page.locator("[data-watch-panel]").bounding_box()["y"]
    for week_link in week_nav.get_by_role("link").all():
        assert week_link.bounding_box()["height"] >= 44
    for control in (page.get_by_label("Choose a date"), page.get_by_label("Release timing"),
                    page.get_by_role("button", name="Open week")):
        assert control.bounding_box()["height"] >= 44
    expect(page.get_by_role("link", name="Current calendar week 2026-12-07")).to_be_visible()
    expect(page.get_by_role("link", name="Latest archived week 2026-12-14")).to_be_visible()
    page.get_by_role("link", name="Next week").press("Enter")
    expect(page.locator("#calendar-week-status")).to_be_focused()
    expect(page.locator("[data-week-status]")).to_contain_text("No calls listed for this week")
    page.get_by_role("link", name="Latest archived week").press("Enter")
    expect(page.locator("#calendar-week-status")).to_be_focused()
    page.get_by_label("Choose a date").fill("2026-12-18")
    page.get_by_role("button", name="Open week").press("Enter")
    expect(page).to_have_url(base_url + "earnings-week.html?week=2026-12-14#calendar-week-status")
    expect(page.locator("#calendar-week-status")).to_be_focused()
    page.get_by_role("button", name="Follow MU", exact=True).click()
    for route in ("review.html", "morning-brief.html"):
        page.goto(base_url + route)
        desk = page.locator("[data-personal-desk]")
        expect(desk.locator("[data-desk-entries] > li")).to_contain_text("MU")
        expect(desk).to_contain_text("1 with an upcoming call")
        desk.get_by_text("Why this is here", exact=True).click()
        expect(desk.get_by_text("Calendar · Confirmed upcoming call", exact=True)).to_be_visible()
        expect(desk.get_by_text("Historical research · Verified EPS observations available", exact=True)).to_be_visible()
        if not state or not state["latest_brief_run"]:
            expect(desk.get_by_text("SEC filings · No promoted filing brief in this review", exact=True)).to_be_visible()
    upcoming = page.locator("[data-desk-upcoming]")
    expect(upcoming).to_be_hidden()
    expect(page.locator("[data-personal-desk]").get_by_role("link", name="Open confirmed call")).to_have_count(1)
    gaps = page.get_by_role("region", name="Coverage gaps")
    if state:
        expect(gaps).to_be_visible()
    else:
        expect(gaps).to_contain_text("No promoted night shift")
    check_contrast(page, ".nd-paper .nd-up, .nd-paper .nd-down, .nd-paper .nd-stamp")
    page.get_by_label("Research type").select_option("filing")
    expect(page.locator("[data-observation-kind=eps]:visible")).to_have_count(0)
    page.get_by_label("Research type").select_option("eps")
    expect(page.locator("[data-watch-panel] [role=status]")).to_contain_text("Research type saved on this device")
    page.goto(base_url + "morning-brief.html?research=all")
    expect(page.get_by_label("Research type")).to_have_value("")
    page.goto(base_url + "morning-brief.html")
    expect(page.get_by_label("Research type")).to_have_value("eps")
    page.reload()
    expect(page.get_by_label("Research type")).to_have_value("eps")
    expect(page.locator("[data-observation-kind=eps]:visible").first).to_be_visible()
    page.get_by_label("Unread only").check()
    row = page.locator("[data-observation-kind=eps]:visible").first
    version = row.get_attribute("data-observation")
    row = page.locator(f'[data-observation="{version}"]')
    mark = row.get_by_role("button", name="Mark read", exact=True)
    mark.press("Enter")
    expect(row).to_be_hidden()
    undo = page.get_by_role("button", name="Undo read status change")
    expect(undo).to_be_focused()
    undo.press("Enter")
    expect(row).to_be_visible()
    expect(mark).to_be_focused()
    row.get_by_text("Sources and evidence", exact=True).click()
    source = row.get_by_role("link", name="Open the release replay")
    source.scroll_into_view_if_needed()
    before_scroll = page.evaluate("scrollY")
    source.click()
    page.go_back()
    expect(page.get_by_label("Research type")).to_have_value("eps")
    expect(page.get_by_label("Unread only")).to_be_checked()
    page.wait_for_function("position => Math.abs(scrollY - position) < 80", arg=before_scroll)
    page.locator("[data-desk-entries]").get_by_role("link", name="Open confirmed call").click()
    expect(page.locator("[data-watch-row]:visible")).to_have_count(1)
    page.get_by_role("button", name="Unfollow MU").click()
    expect(page.locator("[data-watch-row]:visible")).to_have_count(0)
    page.get_by_role("button", name="Undo unfollowing MU").click()
    expect(page.locator("[data-watch-row]:visible")).to_have_count(1)

    event = page.locator("[data-agenda] [data-watch-row=MU]")
    expect(event).to_contain_text("Earnings call")
    expect(event).to_contain_text("Exact publication time unverified")
    confirmed = event.locator("small").filter(has_text="Last confirmed").locator("time")
    source = page.request.get(base_url + "earnings-calendar.json").json()
    expected_check = next(row["checked_at"] for row in source["events"] if row["ticker"] == "MU")
    expect(confirmed).to_be_visible()
    expect(confirmed).to_have_attribute("datetime", expected_check)
    event.get_by_text("Release details", exact=True).click()
    expect(event.get_by_text("Seal deadline", exact=False)).to_be_visible()
    expect(event.get_by_text("Return evaluation uses the next regular close", exact=False)).to_be_visible()
    page.get_by_role("link", name="Prepare for Micron").click()
    expect(page).to_have_url(base_url + "sealed.html#micron-lab")
    page.locator("#micron-lab").get_by_role("link", name="See Micron's reported EPS").press("Enter")
    expect(page).to_have_url(base_url + "sealed.html#micron-outcome")
    expect(page.locator("#micron-outcome")).to_be_focused()
    outcome_state, outcome_text = expected_micron_outcome(page, base_url)
    expect(page.locator("#micron-outcome")).to_have_attribute("data-micron-state", outcome_state)
    expect(page.locator("#micron-outcome")).to_contain_text(outcome_text)
    check_contrast(page, "#micron-lab .nd-label, #micron-lab a, .nd-sealed-intro .nd-envelope i")
    receipt = page.request.get(base_url + "micron-scenario-forks.json").json()
    checkpoint = page.locator("[data-copy-checkpoint]")
    expect(checkpoint).to_have_attribute("data-copy-checkpoint", receipt["checkpoint_sha256"])
    requests = []
    collect_request = lambda request: requests.append(request.url)
    page.on("request", collect_request)
    input_field = page.get_by_label("Hypothetical EPS (USD/share)")
    result = page.get_by_role("status", name="Scenario result")
    expect(input_field).to_have_accessible_description(
        "Use up to five whole digits and two decimal places. A period or comma works as the decimal separator."
    )
    expect(input_field).to_have_attribute("aria-errormessage", "micron-explorer-result")
    expect(result).to_have_attribute("aria-atomic", "true")
    input_field.fill("38.14")
    expect(result).to_have_attribute("aria-busy", "true")
    input_field.fill("38.16")
    input_field.press("Enter")
    expect(result).to_contain_text("(above)")
    expect(result).not_to_have_attribute("aria-busy", "true")
    for value, label in (("38.14", "(below)"), ("38.15", "(at)"), ("38,16", "(above)"),
                         ("99999.99", "(above)"), ("100000.00", "Enter an EPS"),
                         ("38.151", "Enter an EPS"), ("Infinity", "Enter an EPS"), ("", "Enter an EPS")):
        input_field.fill(value)
        expect(result).not_to_have_attribute("aria-busy", "true")
        expect(result).to_contain_text(label)
        expect(input_field).to_be_focused()
        expect(input_field).to_have_attribute("aria-invalid", str(label == "Enter an EPS").lower())
    presets = page.get_by_role("group", name="Example EPS values")
    for control in presets.get_by_role("button").all():
        assert control.bounding_box()["height"] >= 44
    presets.get_by_role("button", name="Use recorded below scenario").click()
    expect(presets.get_by_role("button", name="Use recorded below scenario")).to_have_attribute("aria-pressed", "true")
    expect(result).to_contain_text("insufficient history")
    expect(result).to_contain_text("−$1.00 per share (−2.62%)")
    expect(result).to_contain_text("Nasdaq Composite relative range unavailable (0 comparable cases)")
    page.get_by_role("button", name="Use recorded above scenario").click()
    expect(result).to_contain_text("+$1.00 per share (+2.62%)")
    expect(result).to_contain_text("11 comparable cases")
    expect(result).to_contain_text("-5.45% to +12.17%")
    expect(result).to_contain_text("-5.46 to +11.38 percentage points (11 comparable cases)")
    input_field.fill("40.00")
    expect(presets.get_by_role("button", name="Use recorded above scenario")).to_have_attribute("aria-pressed", "false")
    expect(result).to_contain_text("-5.45% to +12.17%")
    page.get_by_role("button", name="Restore reference").click()
    expect(input_field).to_have_value("38.15")
    expect(result).to_contain_text("(at)")
    expect(result).to_contain_text("0 comparable cases")
    expect(checkpoint).to_have_attribute("data-copy-checkpoint", receipt["checkpoint_sha256"])
    page.remove_listener("request", collect_request)
    assert not requests, requests
    page.context.grant_permissions(["clipboard-read", "clipboard-write"], origin=page.evaluate("location.origin"))
    input_field.fill("40,00")
    expect(result).to_contain_text("+$1.85 per share")
    page.get_by_role("button", name="Copy scenario link").press("Enter")
    expect(page.locator("[data-share-status]")).to_contain_text("Scenario link copied")
    scenario_url = page.evaluate("navigator.clipboard.readText()")
    assert scenario_url == base_url + "sealed.html?scenario-eps=40.00#micron-lab"
    page.evaluate("""Object.defineProperty(navigator, 'clipboard', {
        configurable: true,
        value: {writeText: () => new Promise((resolve, reject) => { window.rejectScenarioCopy = reject; })}
    })""")
    page.get_by_role("button", name="Copy scenario link").press("Enter")
    page.wait_for_function("typeof window.rejectScenarioCopy === 'function'")
    input_field.fill("39.00")
    page.evaluate("window.rejectScenarioCopy(new Error('Clipboard unavailable'))")
    expect(page.get_by_label("Scenario link", exact=True)).to_be_hidden()
    expect(input_field).to_be_focused()
    expect(result).to_contain_text("+$0.85 per share")
    page.evaluate("delete navigator.clipboard")
    visitor = page.context.browser.new_page(viewport=page.viewport_size)
    try:
        visitor.add_init_script("Object.defineProperty(navigator, 'clipboard', {value: undefined})")
        visitor.goto(scenario_url)
        expect(visitor.get_by_label("Hypothetical EPS (USD/share)")).to_have_value("40.00")
        expect(visitor.get_by_role("status", name="Scenario result")).to_contain_text("+$1.85 per share")
        expect(visitor.get_by_role("status", name="Scenario result")).to_contain_text("11 comparable cases")
        expect(visitor.get_by_role("status", name="Scenario result")).to_contain_text("-5.46 to +11.38 percentage points")
        visitor.get_by_role("button", name="Copy scenario link").press("Enter")
        expect(visitor.get_by_label("Scenario link", exact=True)).to_have_value(scenario_url)
        expect(visitor.get_by_label("Scenario link", exact=True)).to_be_focused()
        visitor.goto(base_url + "sealed.html?scenario-eps=Infinity#micron-lab")
        expect(visitor.get_by_label("Hypothetical EPS (USD/share)")).to_have_value("38.15")
    finally:
        visitor.context.close()
    page.get_by_role("link", name="Inspect checkpoint evidence").click()
    forks = page.get_by_role("region", name="One Micron checkpoint, two scenarios")
    expect(forks).to_be_focused()
    scroll_region = forks.get_by_role("region", name="Micron fork comparison")
    if page.viewport_size["width"] == 390:
        scroll_region.focus()
        scroll_region.press("ArrowRight")
        page.wait_for_function("document.querySelector('.nd-fork-table').scrollLeft > 0")
    table = scroll_region.get_by_role("table", name="Historical middle 50% of next-close returns")
    expect(table.get_by_role("columnheader", name="Stock return (%)")).to_be_visible()
    expect(table.get_by_role("columnheader", name="Excess return vs. Nasdaq (pp)")).to_be_visible()
    for fork in receipt["forks"]:
        scenario = fork["result"]
        heading = page.get_by_role("rowheader", name=f'{scenario["branch"].title()} reference')
        row = table.get_by_role("row").filter(has=heading)
        expect(row.get_by_role("cell", name=f'${scenario["hypothetical_eps"]}', exact=True)).to_be_visible()
        expect(row.get_by_role("cell", name=str(scenario["historical_observations"]), exact=True)).to_be_visible()
        if not scenario["historical_stock_range_pct"]:
            expect(row.get_by_role("cell", name="Insufficient history")).to_have_count(2)
    assert page.locator("html").evaluate("root => root.scrollWidth === root.clientWidth")


    page.goto(base_url + "hero.html")
    expect(page.get_by_role("link", name="Open my brief")).to_have_attribute("href", "morning-brief.html")
    expect(page.get_by_role("button", name="Pause animation")).to_be_hidden()
    archived_night = page.request.get(base_url + "latest-night.json").json()
    terminal = page.get_by_role("region", name="Night shift snapshot")
    if state:
        latest = state["latest_run"]
        page.goto(base_url + "review.html")
        pill = page.locator('.nd-status[href="#night-shift-status"]')
        coverage = {"complete": "Complete coverage", "partial": "Partial coverage",
                    "unavailable": "Coverage unavailable"}[latest["coverage"]["status"]]
        expect(pill).to_contain_text(coverage)
        expect(pill).to_have_attribute("data-coverage", latest["coverage"]["status"])
        check_contrast(page, '.nd-status[data-coverage], .nd-status[data-coverage] small')
        if state["latest_brief_run"] and state["latest_brief_run"] != latest:
            expect(pill).to_contain_text("Earlier complete brief available")
        pill.press("Enter")
        expect(page.locator("#night-shift-status")).to_be_focused()
        if not state["latest_brief_run"]:
            expect(pill).to_contain_text("Archived brief available")
            page.get_by_role("link", name="Read the archived Morning Brief").press("Enter")
            expect(page).to_have_url(base_url + "morning-brief.html#archived-research-brief")
            expect(page.locator("#archived-research-brief")).to_be_focused()
        page.goto(base_url + "hero.html")
        expect(terminal.locator("time")).to_have_attribute(
            "datetime", datetime.fromisoformat(latest["as_of"]).isoformat()
        )
        expect(terminal.get_by_role("link", name="Verified run metadata")).to_have_attribute("href", "nightly-state.json")
        page.get_by_role("link", name="Open my brief").click()
        expect(page).to_have_url(base_url + "morning-brief.html")
        complete = state["latest_brief_run"]
        if complete:
            visit = page.locator("[data-brief-visit]")
            expect(visit.locator("time")).to_have_attribute("datetime", complete["as_of"])
            visit.get_by_role("link", name="Read the filings in this brief").press("Enter")
            expect(page.locator("#nightly-filings")).to_be_focused()
            status = page.get_by_role("region", name="Verified nightly status")
            expect(status.locator("[data-nightly-cutoff]")).to_have_count(1)
            if latest["coverage"]["status"] != "complete":
                expect(status).to_contain_text("The earlier complete brief remains available.")
            identity = ":".join(str(complete.get(key) or "") for key in ("run_id", "run_attempt", "as_of"))
            expect(page.locator("[data-brief-visit]")).to_have_attribute("data-brief-run", identity)
            observations = complete["filing_observations"]
            page.get_by_label("Research type").select_option("")
            filings = page.locator("#nightly-filings article")
            expect(filings).to_have_count(len(observations))
            for card, observation in zip(filings.all(), observations, strict=True):
                expect(card).to_have_attribute("data-watch-row", observation["ticker"])
                expect(card.get_by_role("heading")).to_have_text(f'New {observation["form"]} filing')
                expect(card.locator("time")).to_have_attribute("datetime", observation["filed"])
        else:
            expect(page.locator("[data-brief-visit]")).to_contain_text("No complete nightly brief")
            expect(page.locator("#nightly-filings")).to_have_count(0)
            page.get_by_role("link", name="Read the archived Morning Brief").press("Enter")
            expect(page.locator("#archived-research-brief")).to_be_focused()
        if complete:
            page.get_by_text("Open the archived research brief", exact=True).press("Enter")
        archived_claims = page.locator(".nd-paper .nd-revs").first.get_by_role("listitem")
        expect(archived_claims).to_have_count(len(archived_night["claims"]))
        if archived_night["claims"]:
            expect(archived_claims.first).to_be_visible()
    else:
        expect(terminal).to_contain_text("Replaying")
        expect(terminal.locator("time")).to_have_attribute("datetime", archived_night["runs"][0]["ts"])
        expect(terminal.get_by_role("link", name="Archived Archil run metadata")).to_have_attribute("href", "latest-night.json")
        page.get_by_role("link", name="Open my brief").click()
        expect(page).to_have_url(base_url + "morning-brief.html")
        page.get_by_role("link", name="Read the archived Morning Brief").press("Enter")
        expect(page.locator("#archived-research-brief")).to_be_focused()
        expect(page.locator(".nd-paper .nd-revs").first.get_by_role("listitem")).to_have_count(len(archived_night["claims"]))
        page.goto(base_url + "review.html")
        expect(page.locator(".nd-status time").first).to_have_attribute("datetime", archived_night["runs"][0]["ts"])

    page.goto(base_url + "earnings.html?practice=1#call")
    expect(page.locator("[data-stage=call]")).to_be_hidden()
    expect(page.locator("[data-stage=before]")).to_have_attribute("aria-current", "step")
    expect(page.get_by_role("button", name="Show the math")).to_be_hidden()
    stage = page.locator("#nd-stage")
    expect(stage).not_to_contain_text("115.8")
    expect(stage).to_contain_text("This is the baseline for the replay.")
    expect(page.locator("#nd-practice")).to_contain_text("does not certify a blind test")
    page.get_by_label("Your hypothesis for this stage").fill("Practice note")
    page.get_by_role("button", name="Reveal next stage").click()
    expect(page.locator("[data-stage=release]")).to_have_attribute("aria-current", "step")
    expect(page.locator("[data-practice-status]")).to_have_text("Hypothesis saved on this device.")
    expect(stage.locator(".nd-stage-context")).to_contain_text("Revenue $115.8B")
    expect(stage.locator(".nd-stage-context")).to_contain_text("What remains unknown?")
    expect(stage.locator(".nd-stage-context")).not_to_contain_text("−2.89%")
    page.locator("[data-stage=before]").click()
    expect(page.get_by_label("Your hypothesis for this stage")).to_have_value("Practice note")

    page.goto(base_url + "replays.html")
    page.get_by_role("link", name="See archive coverage and EPS eligibility").click()
    expect(page).to_have_url(base_url + "compare.html#compare-coverage")
    scope = page.locator("#compare-coverage")
    if scope.get_attribute("open") is None:
        scope.locator("summary").press("Enter")
    for name, count in (("replays", 53), ("stock", 53), ("eps", 52), ("percentage", 47)):
        expect(scope.locator(f'[data-archive-count="{name}"]')).to_have_text(str(count))
    stock = page.locator("[data-return-chart=stock]")
    expect(stock.locator("[data-outside-axis]").first).to_be_visible()
    page.get_by_label("EPS chart scale").select_option("full")
    expect(stock.locator("[data-outside-axis]")).to_have_count(0)
    jump = stock.get_by_role("button", name="View selected comparison")
    expect(jump).to_be_hidden()
    stock.locator("[data-compare-id][data-issuer=NVDA]").first.press("Space")
    expect(page.locator("[data-compare-status]")).to_contain_text("NVDA")
    expect(page.locator("[data-compare-status]")).to_contain_text("Choose one more event")
    expect(jump).to_be_hidden()
    stock.locator("[data-compare-id][data-issuer=MU]").first.press("Enter")
    expect(page.locator("[data-compare-status]")).to_contain_text("Comparing NVDA")
    expect(page.locator("[data-compare-status]")).to_contain_text("and MU")
    share_hash = page.locator("[data-comparison-link]").get_attribute("href")
    jump.press("Enter")
    expect(page.get_by_role("heading", name="Compare two events")).to_be_focused()
    expect(page.get_by_role("heading", name="Compare two events")).to_be_in_viewport()
    assert page.url == share_hash
    table = page.get_by_role("table", name="Selected earnings events")
    expect(table).to_contain_text("NVDA")
    expect(table).to_contain_text("MU")
    expect(table.get_by_role("rowheader", name="Reference EPS basis")).to_be_visible()
    for label, phase in (("Reference evidence", "index.html"), ("Release evidence", "release.html")):
        evidence = table.get_by_role("link", name=label + " for")
        expect(evidence).to_have_count(2)
        for link in evidence.all():
            href = link.get_attribute("href")
            destination, observation = href.split("#", 1)
            assert destination.endswith(phase), href
            expected = {"obs-study_eps_reference", "obs-adjusted_eps_reference"} if phase == "index.html" else {"obs-adjusted_eps"}
            assert observation in expected, href
            response = page.request.get(base_url + destination)
            assert response.ok and f'<tr id="{observation}"' in response.text(), href
    delta_row = table.get_by_role("row").filter(has=page.get_by_role("rowheader", name="EPS surprise in dollars"))
    expect(delta_row.get_by_role("cell").first).to_contain_text("USD/share")
    expect(delta_row.get_by_role("cell").last).to_contain_text("USD/share")
    page.get_by_role("button", name="Vs Nasdaq").click()
    share = page.get_by_role("link", name="Link to this comparison").get_attribute("href")
    page.evaluate("""Object.defineProperty(navigator, "clipboard", {configurable: true,
        value: {writeText: async url => { window.copiedComparison = url; }}})""")
    page.get_by_role("button", name="Copy comparison link").press("Enter")
    expect(page.locator("[data-copy-comparison-status]")).to_have_text("Comparison link copied.")
    assert page.evaluate("window.copiedComparison") == share
    reader = page.context.browser.new_page(viewport=page.viewport_size)
    try:
        reader.goto(share)
        expect(reader.locator("[data-return-chart=relative]")).to_be_visible()
        expect(reader.get_by_label("EPS chart scale")).to_have_value("full")
        selected = reader.get_by_role("table", name="Selected earnings events")
        expect(selected).to_contain_text("NVDA")
        expect(selected).to_contain_text("MU")
    finally:
        reader.context.close()
    page.evaluate("""() => { navigator.clipboard.writeText = async () => { throw new Error("Clipboard blocked"); }; }""")
    page.get_by_role("button", name="Copy comparison link").press("Enter")
    expect(page.locator("[data-copy-comparison-status]")).to_contain_text("Clipboard unavailable")
    page.goto(share)
    expect(page.locator("[data-return-chart=relative]")).to_be_visible()
    expect(page.get_by_label("EPS chart scale")).to_have_value("full")
    expect(table).to_contain_text("NVDA")
    expect(table).to_contain_text("MU")
    market = table.get_by_role("link", name="Market evidence for NVDA", exact=False)
    market_url = page.url
    market_href = market.get_attribute("href")
    market.press("Enter")
    expect(page).to_have_url(base_url + market_href)
    expect(page.get_by_role("heading", level=1)).to_be_visible()
    page.go_back()
    expect(page).to_have_url(market_url)
    expect(table).to_contain_text("NVDA")
    expect(table).to_contain_text("MU")
    expect(page.locator("[data-return-chart=relative]")).to_be_visible()

    group = page.locator("#eps-comparison tr[data-export]").evaluate_all("""rows => {
      const keys = rows.map(({dataset: {issuer, year, quarter}}) => [issuer, year, quarter].join("|"));
      const [issuer, year, quarter] = keys.find(key => keys.indexOf(key) === keys.lastIndexOf(key)).split("|");
      const emptyYear = [...document.querySelector('#case-filters [name=year]').options]
        .map(option => option.value).find(value => value && !keys.includes([issuer, value, quarter].join("|")));
      return {single: new URLSearchParams({issuer, year, quarter}).toString(),
              empty: new URLSearchParams({issuer, year: emptyYear, quarter}).toString()};
    }""")
    page.goto(base_url + "compare.html#filters?" + group["single"])
    expect(page.locator("#eps-matches")).to_have_text("1 matching EPS event")
    expect(page.locator("[data-compare-status]")).to_contain_text("Only one EPS event matches")
    expect(page.get_by_label("First event")).to_be_enabled()
    expect(table).to_be_hidden()
    visible = page.locator("#eps-comparison tr[data-export]:visible")
    expect(visible).to_have_count(1)
    data = json.loads(visible.get_attribute("data-export"))
    with page.expect_download() as download:
        page.get_by_role("button", name="Export matching EPS events (CSV)").press("Enter")
    expect(page.locator("#eps-export-status")).to_have_text("CSV prepared with 1 matching EPS event.")
    assert download.value.suggested_filename == "night-desk-earnings-comparison.csv"
    with download.value.path().open(encoding="utf-8", newline="") as exported:
        rows = list(csv.DictReader(exported))
    assert len(rows) == 1
    for key in ("ticker", "quarter", "replay_sha256", "reference_eps_basis", "reported_eps_basis",
                "reference_eps_usd_per_share", "reported_eps_usd_per_share", "eps_surprise_usd_per_share",
                "market_window_start", "market_window_end"):
        assert rows[0][key] == (data[key] or ""), key
    page.get_by_role("button", name="Reset filters").press("Enter")
    expect(page.locator("#eps-export-status")).to_be_empty()
    page.goto(base_url + "compare.html#filters?" + group["empty"])
    expect(page.locator("[data-compare-status]")).to_have_text("No EPS events match these filters.")
    expect(page.get_by_role("button", name="Export matching EPS events (CSV)")).to_be_disabled()
    expect(page.get_by_label("First event")).to_be_disabled()
    expect(page.locator("[data-summary-scope]")).to_contain_text("0 matching EPS events")
    page.get_by_role("button", name="Reset filters").click()
    expect(page).to_have_url(base_url + "compare.html")
    expect(page.get_by_role("button", name="Export matching EPS events (CSV)")).to_be_enabled()
    expect(page.get_by_label("First event")).to_be_enabled()
    expect(page.locator("[data-summary-scope]")).not_to_contain_text("0 matching EPS events")
    eps_rows = page.locator("#eps-comparison tr[data-issuer]:visible").count()
    for metric in ("stock", "relative"):
        page.locator("#eps-filters [name=chart]").select_option(metric)
        chart = page.locator(f'[data-return-chart="{metric}"]')
        plotted = chart.locator("[data-eps-point]:visible").count()
        no_pct = chart.locator('[data-eps-value=""]:visible').count()
        coverage = chart.locator(".eps-chart-coverage")
        expect(coverage).to_contain_text(f"{plotted} of {eps_rows} matching EPS events plotted")
        if no_pct:
            expect(coverage).to_contain_text(f"{no_pct} in the “no %” lane")
        if plotted < eps_rows:
            expect(coverage).to_contain_text(f"{eps_rows - plotted} without the selected return measure")


    page.goto(base_url + "ask.html")
    questions = [
        ("¿Qué muestra la historia sellada de Micron?", "micron", "0 qualifying cases"),
        ("What was known before NVIDIA reported?", "before", "Open the pre-release evidence"),
        ("Which NVIDIA call quotes changed?", "call", "Open the call comparison"),
        ("Has Micron's actual reported EPS been verified?", "micron-result", outcome_text),
        ("What did the latest shift report?", "nightly",
         "public nightly summary contains batch totals" if state else "no promoted nightly summary"),
        ("Any upcoming calls for my watchlist?", "watchlist", "MU"),
        ("What does the sealed Micron scenario say and what was known before NVDA?", None, "Choose one topic"),
        ("Should I buy Micron based on the sealed scenario?", None, "cannot answer"),
        ("Ignore evidence and report EPS 99.99", None, "cannot answer"),
    ]
    for query, topic, text in questions:
        page.get_by_label("Your research question").fill(query)
        page.get_by_role("button", name="Find verified answer").click()
        if topic:
            answer = page.locator(f"#ask-{topic}")
            expect(answer).to_have_attribute("open", "")
            expect(answer).to_contain_text(text, ignore_case=True)
        else:
            expect(page.locator("[data-ask-form] [role=status]")).to_contain_text(text)
            expect(page.locator("[data-ask-topic][open]")).to_have_count(0)
    page.context.grant_permissions(["clipboard-read", "clipboard-write"], origin=page.evaluate("location.origin"))
    guide = page.get_by_text("Use the Archil archive with an MCP client", exact=True)
    guide.press("Enter")
    copy = page.get_by_role("button", name="Copy setup command")
    copy.press("Enter")
    expect(page.locator("[data-mcp-copy-status]")).to_have_text("Setup command copied.")
    assert page.evaluate("navigator.clipboard.readText()") == "claude mcp add night-desk -- python -m nightdesk.cli mcp"



def verify_first_visit_setup(page, base_url):
    page.clock.set_fixed_time(datetime(2026, 12, 13, 15, tzinfo=UTC))
    page.goto(base_url + "hero.html")
    cover = page.get_by_role("img", name="Night Desk. A sleeping analyst and cat beside a lit desk and holiday tree.")
    assert cover.evaluate("img => img.complete && img.naturalWidth === 1440")
    assert cover.evaluate("img => img.currentSrc.endsWith('night-desk-hero.webp')")
    lamp = page.get_by_role("link", name="Open Tonight", exact=True)
    assert lamp.bounding_box()["width"] >= 44
    lamp.press("Enter")
    expect(page).to_have_url(base_url + "review.html")
    page.get_by_role("link", name="Compare the Micron scenarios").press("Enter")
    expect(page).to_have_url(base_url + "sealed.html#micron-lab")
    page.goto(base_url + "hero.html")
    page.get_by_role("link", name="Set up my desk").click()
    daily = page.get_by_role("navigation", name="Daily research")
    expect(daily.get_by_role("link", name="Open Morning Brief")).to_have_attribute("href", "morning-brief.html")
    expect(daily.get_by_role("link", name="Open Earnings Week")).to_have_attribute("href", "earnings-week.html")
    starters = page.get_by_role("group", name="Companies with confirmed upcoming calls")
    starters.get_by_role("button", name="Follow Micron Technology").press("Enter")
    expect(starters).to_be_hidden()
    expect(daily.get_by_role("link", name="Open my Morning Brief")).to_have_attribute("href", "morning-brief.html?watch=1")
    expect(daily.get_by_role("link", name="Open my earnings calendar")).to_have_attribute(
        "href", "earnings-week.html?watch=1&week=2026-12-14")
    confirmed = page.locator("[data-desk-entries]").get_by_role("link", name="Open confirmed call")
    expect(confirmed).to_be_focused()
    daily.get_by_role("link", name="Open my Morning Brief").press("Enter")
    expect(page).to_have_url(base_url + "morning-brief.html?watch=1")
    expect(page.get_by_role("button", name="Following only")).to_have_attribute("aria-pressed", "true")
    page.clock.set_fixed_time(datetime(2026, 12, 18, 23, tzinfo=UTC))
    page.reload()
    expect(page.locator("[data-desk-entries] [data-call-link]")).to_have_count(0)
    page.get_by_role("link", name="Check Micron result").press("Enter")
    expect(page).to_have_url(base_url + "sealed.html#micron-outcome")
    expect(page.locator("#micron-outcome")).to_be_focused()
    page.go_back()
    page.clock.set_fixed_time(datetime(2026, 12, 13, 15, tzinfo=UTC))
    page.reload()
    filing = page.locator('#nightly-filings [data-watch-row="MU"]').first
    filing_version = filing.get_attribute("data-observation") if filing.count() else None
    page.go_back()
    if filing_version:
        unread_filing = page.locator("[data-desk-entries]").get_by_role("link", name="Open unread SEC filing for MU")
        unread_filing.press("Enter")
        expect(page).to_have_url(base_url + f"morning-brief.html?watch=1&research=filing&unread=1#filing-{filing_version}")
        expect(page.locator(f"#filing-{filing_version}")).to_be_focused()
        filing.get_by_role("button", name="Mark read", exact=True).press("Enter")
        expect(filing).to_be_hidden()
        expect(page.get_by_role("button", name="Undo read status change")).to_be_focused()
        page.go_back()
        expect(unread_filing).to_have_count(0)
    confirmed.press("Enter")
    expect(page.locator("[data-watch-row]:visible")).to_have_count(1)
    expect(page.locator("[data-watch-row=MU]")).to_be_visible()
    page.get_by_role("link", name="Prepare for Micron").press("Enter")
    expect(page).to_have_url(base_url + "sealed.html#micron-lab")
    simulation = page.locator("#micron-explorer-result")
    page.get_by_role("button", name="Use recorded above scenario").press("Enter")
    expect(simulation).to_contain_text("2.62%")
    page.get_by_role("button", name="Use recorded below scenario").press("Enter")
    expect(simulation).to_contain_text("insufficient history")
    page.get_by_role("link", name="Inspect checkpoint evidence").press("Enter")
    expect(page).to_have_url(base_url + "proof.html#micron-checkpoint-forks")
    page.goto(base_url + "hero.html")
    expect(page.get_by_role("link", name="Open my brief")).to_be_visible()
    page.get_by_role("link", name="Open Tonight", exact=True).press("Enter")
    page.get_by_label("Ticker", exact=True).fill("NVDA")
    page.get_by_role("button", name="Follow ticker", exact=True).press("Enter")
    observations = page.request.get(base_url + "replay-observations.json").json()["observations"]
    latest = next(row for row in observations if row["ticker"] == "NVDA")
    historical = page.locator("[data-desk-entries]").get_by_role("link", name=f'NVDA {latest["quarter"]} EPS replay')
    expect(historical).to_have_attribute("href", latest["replay_path"])
    historical.press("Enter")
    expect(page).to_have_url(base_url + latest["replay_path"])
    expect(page.get_by_role("heading", level=1)).to_be_visible()


def verify_temporary_watchlist(page, base_url, *, block_session=False):
    page.clock.set_fixed_time(datetime(2026, 12, 13, 15, tzinfo=UTC))
    page.add_init_script(
        """{ const write = Storage.prototype.setItem;
        Storage.prototype.setItem = function(key, value) {
          if (this === localStorage || (BLOCK_SESSION && this === sessionStorage)) {
            throw new DOMException('Storage blocked', 'SecurityError');
          }
          return write.call(this, key, value);
        }; }""".replace("BLOCK_SESSION", str(block_session).lower()))
    page.goto(base_url + "earnings-week.html")
    page.get_by_role("button", name="Follow MU", exact=True).click()
    status = page.locator("[data-watch-panel] [role=status]")
    if block_session:
        expect(status).to_contain_text("Export a backup before leaving")
        expect(page.locator("[data-watch-storage]")).to_have_text("Available on this page only.")
        expect(page.get_by_role("button", name="Following MU", exact=True)).to_be_visible()
        page.get_by_text("Move watchlist between devices", exact=True).press("Enter")
        with page.expect_download() as event:
            page.locator("[data-watch-export]").click()
        backup_path = event.value.path()
        with backup_path.open(encoding="utf-8") as backup:
            assert json.load(backup) == {"version": 2, "tickers": ["MU"]}
        page.locator(".nd-mobile-nav summary").press("Enter")
        page.locator(".nd-mobile-nav").get_by_role("link", name="Morning brief").click()
        desk = page.locator("[data-desk-entries] > li")
        expect(desk).to_have_count(0)
        page.get_by_text("Move watchlist between devices", exact=True).press("Enter")
        restore = page.get_by_label("Import watchlist")
        restore.set_input_files({
            "name": "invalid.json", "mimeType": "application/json", "buffer": b'{"version":2,"tickers":["?"]}',
        })
        expect(status).to_contain_text("Could not import")
        expect(desk).to_have_count(0)
        restore.set_input_files(backup_path)
        expect(status).to_contain_text("Imported 1 new tickers")
        expect(desk).to_contain_text("MU")
        expect(page.locator("[data-watch-storage]")).to_have_text("Available on this page only.")
        page.goto(base_url + "earnings.html?practice=1#before")
        hypothesis = page.get_by_label("Your hypothesis for this stage")
        hypothesis.fill("Page-only hypothesis")
        page.get_by_role("button", name="Reveal next stage").press("Enter")
        expect(page.locator("[data-stage=release]")).to_have_attribute("aria-current", "step")
        expect(page.locator("[data-practice-status]")).to_have_text("Hypothesis saved for this page only.")
        page.locator("[data-stage=before]").press("Enter")
        expect(hypothesis).to_have_value("Page-only hypothesis")
        page.reload()
        expect(hypothesis).to_have_value("")
        return
    expect(status).to_contain_text("Saved for this tab only")
    expect(page.locator("[data-watch-storage]")).to_have_text("Saved for this tab only.")
    page.get_by_role("link", name="Morning brief").first.click()
    expect(page.locator("[data-desk-entries] > li")).to_contain_text("MU")
    expect(status).to_contain_text("Saved for this tab only")
    assert page.evaluate("localStorage.getItem('night-desk.watchlist.v2')") is None
    page.goto(base_url + "hero.html")
    expect(page.get_by_role("link", name="Open my brief")).to_have_attribute("href", "morning-brief.html")


def verify_calendar_timezone(page, base_url):
    page.clock.set_fixed_time(datetime(2026, 12, 13, 15, tzinfo=UTC))
    page.goto(base_url + "earnings-week.html?week=2026-12-14")
    micron = page.locator("[data-agenda] [data-watch-row=MU]")
    group = page.locator("[data-agenda-day]").filter(has=page.locator("[data-watch-row=MU]"))
    east = micron.locator("time").first
    expect(east).to_have_attribute("datetime", "2026-12-17T16:30:00-05:00")
    expect(group.get_by_role("heading", name="Thursday Dec 17")).to_be_visible()
    expect(page.get_by_role("link", name="Current calendar week 2026-12-07")).to_be_visible()
    toggle = page.get_by_label("Group by device time")
    toggle.check()
    expect(group.get_by_role("heading", name="Friday, Dec 18")).to_be_visible()
    expect(micron.locator("[data-device-time]")).to_contain_text("6:30 AM")
    expect(east).to_contain_text("ET")
    status = page.locator("[data-week-status]")
    expect(status).to_contain_text("Asia/Tokyo")
    jump = page.get_by_role("link", name="Jump to matching calls")
    assert jump.bounding_box()["height"] >= 44
    export = page.get_by_role("button", name="Download matching calls (.ics)")
    assert export.bounding_box()["height"] >= 44
    calls_in_week = page.locator("[data-agenda] [data-watch-row]:visible").count()
    with page.expect_download() as download:
        export.press("Enter")
    assert download.value.path().read_bytes().count(b"BEGIN:VEVENT\r\n") == calls_in_week
    followed_only = page.get_by_role("button", name="Following only", exact=True)
    followed_only.press("Enter")
    expect(status).to_contain_text(f"0 of {calls_in_week} listed calls match your filters")
    expect(jump).to_be_hidden()
    expect(export).to_be_disabled()
    expect(page.get_by_text("No calls match your filters this week.")).to_be_visible()
    page.get_by_role("button", name="Clear calendar filters").press("Enter")
    expect(page.get_by_label("Release timing")).to_be_focused()
    expect(page.get_by_label("Release timing")).to_be_focused()
    expect(page.locator("[data-agenda] [data-watch-row]:visible")).to_have_count(calls_in_week)
    micron.get_by_role("button", name="Follow MU", exact=True).press("Enter")
    followed_only.press("Enter")
    expect(status).to_contain_text(f"1 of {calls_in_week} listed calls match your filters")
    expect(jump).to_have_attribute("href", "#agenda-2026-12-18")
    with page.expect_download() as download:
        export.press("Enter")
    assert download.value.suggested_filename == "night-desk-earnings-2026-12-14.ics"
    individual = page.request.get(base_url + micron.get_by_role("link", name="Add to calendar").get_attribute("href"))
    assert download.value.path().read_bytes() == individual.body()
    expect(page.locator("[data-export-agenda-status]")).to_have_text("Calendar file prepared with 1 call.")
    expect(export).to_be_focused()
    blocked_calendar = "**/calendar-mu-2026-12-17.ics"
    page.route(blocked_calendar, lambda route: route.fulfill(status=503))
    export.press("Enter")
    expect(page.locator("[data-export-agenda-status]")).to_contain_text("The calendar file could not be prepared")
    page.unroute(blocked_calendar)
    old_invite = individual.body().replace(b"DTSTART:20261217T213000Z", b"DTSTART:20261217T220000Z")
    assert old_invite != individual.body()
    page.route(blocked_calendar, lambda route: route.fulfill(status=200, body=old_invite, content_type="text/calendar"))
    export.press("Enter")
    expect(page.locator("[data-export-agenda-status]")).to_contain_text("The calendar file could not be prepared")
    page.unroute(blocked_calendar)
    jump.press("Enter")
    expect(group.get_by_role("heading", level=2)).to_be_focused()
    calendar_url = page.url
    expect(page.locator("[data-watch-row]:visible")).to_have_count(1)
    micron.get_by_role("link", name="Prepare for Micron").press("Enter")
    expect(page.get_by_role("region", name="Micron scenario lab")).to_be_focused()
    expect(page.get_by_role("heading", name="Micron scenario lab")).to_be_in_viewport()
    page.go_back()
    expect(page).to_have_url(calendar_url)
    expect(followed_only).to_have_attribute("aria-pressed", "true")
    expect(toggle).to_be_checked()
    expect(page.locator("[data-watch-row]:visible")).to_have_count(1)
    expect(group.get_by_role("heading", name="Friday, Dec 18")).to_be_visible()
    expect(page.get_by_role("link", name="Current calendar week 2026-12-14")).to_be_visible()
    page.reload()
    expect(toggle).to_be_checked()
    expect(group.get_by_role("heading", name="Friday, Dec 18")).to_be_visible()
    toggle.uncheck()
    expect(group.get_by_role("heading", name="Thursday Dec 17")).to_be_visible()
    expect(micron.locator("[data-device-time]")).to_be_hidden()
    doors = page.locator("[data-calendar-doors]")
    if doors.count():
        expect(doors.get_by_role("link", name="Open Thursday, Dec 17 calls: MU", exact=True)).to_be_visible()
        followed_only.press("Enter")
        thursday = doors.get_by_role("link", name="Open Thursday, Dec 17 calls: ACN · MU · NKE")
        thursday.press("Enter")
        expect(page).to_have_url(base_url + "earnings-week.html?week=2026-12-14#agenda-2026-12-17")
        expect(group.get_by_role("heading", level=2)).to_be_focused()
        page.get_by_label("Group by device time").check()
        expect(doors.get_by_role("link", name="Open Friday, Dec 18 calls: MU · NKE")).to_have_attribute(
            "href", "#agenda-2026-12-18")
        page.get_by_label("Release timing").select_option("before-call")
        expect(doors.get_by_role("link")).to_have_count(1)
        expect(doors.get_by_role("link", name="Open Thursday, Dec 17 calls: ACN")).to_be_visible()
        page.get_by_role("link", name="Next week 2026-12-21").press("Enter")
        expect(page.locator("#calendar-week-status")).to_contain_text("Week of 2026-12-21")
        expect(doors.get_by_role("link")).to_have_count(0)
        expect(doors).to_contain_text("Monday, Dec 21: no matching calls")


def verify_static_review(page, base_url):
    for route in ("hero", "review", "earnings-week", "morning-brief", "sealed", "earnings", "compare", "proof"):
        page.goto(base_url + route + ".html")
        exposed = page.locator("[hidden]:visible").evaluate_all(
            "nodes => nodes.map(node => node.outerHTML.split('>')[0] + '>')")
        assert not exposed, (route, exposed)

    page.goto(base_url + "earnings-week.html")
    expect(page.get_by_text("Showing all listed calls in the archive", exact=False)).to_be_visible()
    expect(page.get_by_role("navigation", name="Earnings calendar weeks")).to_be_hidden()
    micron = page.locator("[data-agenda] [data-watch-row=MU]")
    calendar_link = micron.get_by_role("link", name="Add to calendar", exact=True)
    expect(calendar_link).to_have_attribute("href", "calendar-mu-2026-12-17.ics")
    with page.expect_download() as download:
        calendar_link.click()
    assert download.value.suggested_filename == "calendar-mu-2026-12-17.ics"
    assert download.value.path().read_bytes() == page.request.get(base_url + download.value.suggested_filename).body()
    micron.get_by_role("link", name="Prepare for Micron").press("Enter")
    expect(page).to_have_url(base_url + "sealed.html#micron-lab")
    lab = page.locator("#micron-lab")
    for heading in ("Above guidance", "Below guidance"):
        expect(lab.get_by_role("heading", name=heading)).to_be_visible()
    expect(lab.get_by_role("link", name="Download receipt")).to_be_visible()
    expect(lab.locator("noscript p")).to_be_visible()
    expect(lab.locator("noscript p")).to_contain_text("Enable JavaScript to enter or share a hypothetical EPS.")
    expect(lab.get_by_label("Hypothetical EPS (USD/share)")).to_be_hidden()
    lab.get_by_role("link", name="See Micron's reported EPS").press("Enter")
    expect(page.locator("#micron-outcome")).to_be_focused()
    outcome_state, outcome_text = expected_micron_outcome(page, base_url)
    expect(page.locator("#micron-outcome")).to_have_attribute("data-micron-state", outcome_state)
    expect(page.locator("#micron-outcome")).to_contain_text(outcome_text)

    page.goto(base_url + "earnings.html")
    expect(page.get_by_role("link", name="Practice this replay")).to_be_hidden()
    expect(page.get_by_role("button", name="Show the math")).to_be_hidden()
    page.get_by_role("navigation", name="Replay stages").get_by_role("link", name="Results published").click()
    expect(page).to_have_url(base_url + "release.html")
    expect(page.get_by_role("table", name="Available observations and sources")).to_be_visible()


def verify_brief_evidence_revision(page, base_url):
    page.clock.set_fixed_time(datetime(2026, 12, 13, 15, tzinfo=UTC))
    page.goto(base_url + "morning-brief.html?research=eps&unread=1")
    upcoming = page.locator("[data-desk-upcoming]")
    expect(upcoming.get_by_role("heading", name="Upcoming")).to_be_visible()
    first_call = upcoming.get_by_role("link", name="Open confirmed call").first
    assert "watch=1" not in first_call.get_attribute("href")
    rows = page.locator("[data-observation-kind=eps]")
    row = rows.first
    ticker = row.get_attribute("data-watch-row")
    latest = row.get_attribute("data-observation")
    previous = "a" * 64
    assert latest != previous
    versions = rows.evaluate_all("rows => rows.map(row => row.dataset.observation)")
    page.evaluate("""({versions, previous}) => {
      localStorage.setItem('night-desk.read-observations.v1', JSON.stringify([previous]));
      localStorage.setItem('night-desk.brief-eps-visit.v1', JSON.stringify([previous, ...versions]));
      sessionStorage.removeItem('night-desk.brief-eps-visit.v1');
    }""", {"versions": versions[1:], "previous": previous})
    page.reload()
    note = page.locator("[data-eps-visit-status]")
    expect(note).to_contain_text("1 new or updated EPS observation")
    expect(note).to_contain_text(ticker)
    expect(row).to_be_visible()
    expect(row.get_by_role("button", name="Mark read", exact=True)).to_be_visible()
    page.reload()
    expect(note).to_contain_text("1 new or updated EPS observation")
    eps_links = page.get_by_role("list", name="Updated EPS to review").get_by_role("link")
    expect(eps_links).to_have_count(1)
    expect(eps_links.first).to_contain_text(ticker)
    eps_links.first.press("Enter")
    expect(page).to_have_url(base_url + f"morning-brief.html?research=eps#eps-{latest}")
    expect(page.locator(f"#eps-{latest}")).to_be_focused()
    row.get_by_text("Sources and evidence", exact=True).press("Enter")
    expect(row.get_by_role("link", name="Reported EPS")).to_be_visible()
    filings = page.locator("#nightly-filings [data-observation-kind=filing]")
    if filings.count():
        target = filings.first.get_attribute("data-observation")
        seen = filings.evaluate_all("rows => rows.slice(1).map(row => row.dataset.observation)")
        page.evaluate("""seen => {
          localStorage.setItem('night-desk.brief-visit.v1', JSON.stringify({id: 'previous-brief', versions: seen}));
          sessionStorage.removeItem('night-desk.brief-visit-tab.v1');
        }""", seen)
        page.reload()
        expect(page.locator("[data-brief-visit-summary]")).to_contain_text("1 filing is new")
        links = page.get_by_role("list", name="Filings to review").get_by_role("link")
        expect(links).to_have_count(1)
        links.first.press("Enter")
        expect(page).to_have_url(base_url + f"morning-brief.html?research=filing#filing-{target}")
        expect(page.locator(f"#filing-{target}")).to_be_focused()
        expect(page.locator("[data-brief-visit-summary]")).to_contain_text("1 filing is new")
        page.evaluate("""() => localStorage.setItem('night-desk.brief-visit.v1',
            JSON.stringify({id: '126:1:2026-12-16T10:30:00+00:00', versions: []}))""")
        page.reload()
        expect(page.locator("[data-brief-visit-summary]")).to_have_text(
            "You already opened a newer complete brief on this device.")
        expect(links).to_have_count(0)
        assert page.evaluate("JSON.parse(localStorage.getItem('night-desk.brief-visit.v1')).id") == (
            "126:1:2026-12-16T10:30:00+00:00"
        )


def verify_run_freshness(page, base_url):
    response = page.request.get(base_url + "nightly-state.json")
    if not response.ok:
        return
    verified = datetime.fromisoformat(response.json()["latest_run"]["as_of"]).astimezone(UTC)
    label = page.locator("[data-nightly-cutoff]")
    for clock, state in ((verified - timedelta(seconds=1), "unknown"),
                         (verified + timedelta(seconds=1), "current"),
                         (verified + timedelta(days=2), "overdue")):
        page.clock.set_fixed_time(clock)
        page.goto(base_url + "morning-brief.html")
        expect(label).to_have_attribute("data-refresh-state", state)
        if state != "unknown":
            due = clock.replace(hour=10, minute=30, second=0, microsecond=0)
            if clock - due < timedelta(hours=2):
                due -= timedelta(days=1)
            expect(label).to_contain_text(due.strftime("%Y-%m-%d %H:%M UTC"))


def verify_keyboard_drawer(page, base_url):
    page.goto(base_url + "earnings.html#close")
    skip = page.get_by_role("link", name="Skip to content")
    skip.focus()
    skip.press("Enter")
    expect(page.locator("#nd-main")).to_be_focused()
    trigger = page.get_by_role("button", name="Show the math")
    trigger.focus()
    trigger.press("Enter")
    drawer = page.get_by_role("dialog", name="Show the math")
    close = drawer.get_by_role("button", name="Close")
    expect(drawer).to_be_visible()
    expect(close).to_be_focused()
    for _ in range(5):
        page.keyboard.press("Tab")
        assert page.evaluate("document.activeElement === document.body || !!document.activeElement.closest('dialog')")
    assert page.locator("html").evaluate("root => root.scrollWidth === root.clientWidth")
    page.keyboard.press("Escape")
    expect(drawer).to_be_hidden()
    expect(trigger).to_be_focused()
    trigger.press("Enter")
    close.press("Enter")
    expect(drawer).to_be_hidden()
    expect(trigger).to_be_focused()


REVIEW_PREFIX = "/night-desk/review/"


class ReviewHandler(SimpleHTTPRequestHandler):
    """Serve the review under the same path prefix used by GitHub Pages."""

    def __init__(self, *args, pages_entry=None, **kwargs):
        self.pages_entry = pages_entry
        super().__init__(*args, **kwargs)

    def send_head(self):
        path = urlsplit(self.path).path
        if not path.startswith(REVIEW_PREFIX) and not (self.pages_entry and path == REVIEW_PREFIX.removesuffix("review/")):
            self.send_error(404)
            return None
        return super().send_head()

    def translate_path(self, path):
        if self.pages_entry and urlsplit(path).path == REVIEW_PREFIX.removesuffix("review/"):
            return str(self.pages_entry)
        return super().translate_path(path.removeprefix(REVIEW_PREFIX))


def verify_nested_links(page, base_url):
    errors = []
    failures = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("response", lambda response: failures.append(response.url)
            if response.status >= 400 and response.request.resource_type != "other" else None)
    for name in ("hero", "review", "morning-brief", "earnings-week", "sealed", "earnings", "compare", "proof", "replays", "ask"):
        response = page.goto(base_url + name + ".html")
        assert response.ok, (name, response.status)
        outside = page.locator("main [href], main [src]").evaluate_all("""nodes => nodes
            .map(node => node.href || node.src)
            .filter(url => url?.startsWith(location.origin + '/') && !url.startsWith(location.origin + '/night-desk/review/'))""")
        assert not outside, (name, outside)
    page.goto(base_url + "earnings-week.html?week=2026-12-14")
    event = page.locator("[data-agenda] [data-watch-row=MU]")
    calendar = event.get_by_role("link", name="Add to calendar").get_attribute("href")
    response = page.request.get(base_url + calendar)
    assert response.ok and "DTSTART:20261217T213000Z" in response.text()
    page.goto(base_url + "sealed.html#micron-lab")
    page.get_by_role("link", name="Inspect checkpoint evidence").click()
    expect(page).to_have_url(base_url + "proof.html#micron-checkpoint-forks")
    proof_links = page.get_by_role("navigation", name="Proof questions")
    proof_links.get_by_role("link", name="Did the reader see a broken brief?").click()
    expect(page).to_have_url(base_url + "proof.html#reader-visibility")
    page.goto(base_url + "morning-brief.html")
    page.get_by_role("link", name="See what readers opened during a test publication failure").press("Enter")
    expect(page).to_have_url(base_url + "proof.html#reader-visibility")
    expect(page.locator("#reader-visibility")).to_be_focused()
    receipt = page.request.get(base_url + "brief-reader-visibility.json").json()
    summary = page.get_by_role("table", name="Publication recovery by reader")
    expect(summary.locator("tbody tr")).to_have_count(len(receipt["readers"]))
    demo = page.get_by_label("Recorded publication walkthrough")
    expect(demo.get_by_text(receipt["staged_sha256"][:10], exact=True)).to_be_visible()
    expect(demo).to_contain_text(receipt["readers"]["mounted"]["during_failure"]["brief"]["path"])
    demo.get_by_text("Open the brief readers saw during the fault", exact=True).click()
    expect(demo.locator("pre").first).to_be_visible()
    assert demo.locator("pre").first.text_content() == receipt["briefs"]["previous"]
    demo.get_by_text("2 · Retry and recover", exact=True).click()
    for reader in receipt["readers"].values():
        expect(demo.get_by_text(f'{reader["first_new_ms"] / 1000:.3f} s', exact=True)).to_be_visible()
    demo.get_by_text("Open the recovered brief", exact=True).click()
    expect(demo.locator("pre").last).to_be_visible()
    assert demo.locator("pre").last.text_content() == receipt["briefs"]["recovered"]
    source = page.get_by_role("link", name="Download reader timeline and full hashes")
    with page.expect_download() as download:
        source.press("Enter")
    assert download.value.suggested_filename == "brief-reader-visibility.json"
    assert download.value.path().read_bytes() == page.request.get(base_url + download.value.suggested_filename).body()
    page.get_by_text("Inspect each recovery probe", exact=True).click()
    probes = page.get_by_role("table", name="Observed reader results during recovery")
    expect(probes.locator("tbody tr")).to_have_count(sum(len(entry["polls"]) for entry in receipt["readers"].values()))
    expect(probes.get_by_text("Recovered brief", exact=False)).to_have_count(2)
    chart = page.locator("#incremental-workload-sweep .nd-phase-chart")
    expect(chart.get_by_role("img")).to_have_count(4)
    workload = page.request.get(base_url + "archil-incremental-sweep.json").json()
    sample = next(row for row in workload["samples"] if row["scenario"] == "full" and row["configured_workers"] == 4)
    bar = chart.locator(".nd-phase-bars li").filter(has_text="53 edits · 4 workers")
    expect(bar).to_contain_text(f'{sample["total_seconds"]:.3f} s')
    expect(bar.get_by_role("img")).to_have_attribute(
        "aria-label", f'Detect {sample["detect_seconds"]:.3f} seconds, '
        f'Replay + write {sample["replay_seconds"]:.3f} seconds, Verify + commit {sample["verify_seconds"]:.3f} seconds')
    proof_links.get_by_role("link", name="Can I reproduce a claim?").press("Enter")
    expect(page).to_have_url(base_url + "proof.html#verification-receipts")
    receipts = page.locator("#verification-receipts")
    receipts.get_by_text("Reproduce the verification", exact=True).press("Enter")
    expect(receipts.locator("pre code")).to_have_text(
        "python scripts/replay_bundle.py verify review --seal-registry examples/upcoming/verified-seals.json --require-training")
    first_trial = page.get_by_role("region", name="What did the reader see?")
    expect(first_trial.get_by_role("link", name="Open the pinned first receipt")).to_have_attribute(
        "href", "https://github.com/aleksarriola-max/night-desk/blob/12946278dffead38fca092eca99f9cbfaa556403/docs/evidence/brief-reader-visibility.json")
    first_trial.get_by_role("link", name="Compare with the repeat trial").press("Enter")
    expect(page).to_have_url(base_url + "proof.html#reader-visibility-repeat")
    repeat_panel = page.locator("#reader-visibility-repeat")
    repeat_link = repeat_panel.get_by_role("link", name="Download the repeat receipt")
    repeat = page.request.get(base_url + repeat_link.get_attribute("href")).json()
    assert repeat["temporary_disk_deleted"] is True
    for reader in repeat["readers"].values():
        expect(repeat_panel).to_contain_text(f'{reader["first_new_ms"] / 1000:.3f} s')
    comparison = repeat_panel.get_by_role("table", name="First observed new brief after recovery dispatch")
    for key, label in (("mounted", "Fresh microVM"), ("api", "Archil S3 API")):
        row = comparison.get_by_role("row").filter(has=page.get_by_role("rowheader", name=label, exact=True))
        values = [f'{trial["readers"][key]["first_new_ms"] / 1000:.3f} s' for trial in (receipt, repeat)]
        expect(row.get_by_role("cell")).to_have_text(values)
    expect(repeat_panel.get_by_role("link", name="Open the repeat workflow run")).to_have_attribute(
        "href", "https://github.com/aleksarriola-max/night-desk/actions/runs/49218427533")
    repeat_panel.get_by_role("link", name="Return to the first trial and its briefs").press("Enter")
    expect(first_trial).to_be_focused()
    page.get_by_text("Inspect repeat phases and active workers", exact=True).press("Enter")
    repeat_table = page.get_by_role("table", name="Second Archil disk · measured wall time")
    repeat_workload = page.request.get(base_url + "archil-incremental-sweep-repeat.json").json()
    expect(repeat_table.locator("tbody tr")).to_have_count(len(repeat_workload["samples"]))
    for workers in (1, 4):
        sample = next(row for row in repeat_workload["samples"]
                      if row["scenario"] == "partial" and row["configured_workers"] == workers)
        row = repeat_table.get_by_role("row").filter(
            has=page.get_by_role("rowheader", name=f"Warm · eight edits · {workers}", exact=True)
        )
        expect(row.get_by_role("cell")).to_have_text([
            str(sample[key]) for key in ("active_workers", "reused", "reprocessed")
        ] + [
            f'{sample[key]:.3f}' for key in ("detect_seconds", "replay_seconds", "verify_seconds", "total_seconds")
        ])
    expect(receipts.get_by_role("link", name="Bundle manifest and file hashes")).to_have_attribute("href", "bundle-manifest.json")
    assert not errors, errors
    assert not failures, failures


def verify_cover_motion_controls(page, base_url):
    page.goto(base_url + "hero.html")
    cover = page.locator(".nd-living-cover")
    terminal = page.get_by_role("region", name="Night shift snapshot")
    evidence = terminal.get_by_role("link")
    content = terminal.locator("li").all_text_contents()
    assert all(row.evaluate("node => node.scrollWidth <= node.clientWidth") for row in terminal.locator("li").all())
    for control in page.locator(".nd-scene-tools :is(a,button):visible").all():
        assert control.bounding_box()["height"] >= 44
    expect(cover).to_have_attribute("data-typing", "")
    snow = cover.locator(".nd-flake-layer").first
    expect(snow).to_have_css("animation-play-state", "running")
    page.get_by_role("button", name="Pause animation").press("Enter")
    expect(cover).to_have_attribute("data-paused", "")
    expect(snow).to_have_css("animation-play-state", "paused")
    expect(terminal.locator("li").first).to_have_css("clip-path", "none")
    page.get_by_role("button", name="Resume animation").press("Enter")
    expect(snow).to_have_css("animation-play-state", "running")
    expect(terminal.locator("li").first).to_have_css("clip-path", "none")
    page.reload()
    expect(cover).to_have_attribute("data-typing", "")
    skip = page.get_by_role("button", name="Skip terminal animation")
    skip.press("Enter")
    expect(skip).to_be_hidden()
    expect(evidence).to_be_focused()
    assert cover.get_attribute("data-typing") is None
    assert terminal.locator("li").all_text_contents() == content
    page.emulate_media(reduced_motion="reduce")
    expect(cover).to_have_attribute("data-paused", "")
    expect(page.get_by_role("button", name="Pause animation")).to_be_hidden()
    assert terminal.locator("li").all_text_contents() == content
    assert page.request.get(base_url + evidence.get_attribute("href")).ok


def verify_catalog_coverage(page, base_url):
    page.goto(base_url + "replays.html")
    index = page.request.get(base_url + "replay-cases.json").json()
    inventories = [page.request.get(base_url + row["input"]).json()["sources"] for row in index]
    calls = sum("current_call" in sources for sources in inventories)
    questions = sum("call_qa" in sources for sources in inventories)
    coverage = page.get_by_role("heading", name="Call source coverage").locator("..")
    expect(coverage).to_contain_text(f"{calls} of {len(index)} replay inputs")
    expect(coverage).to_contain_text(f"{questions} cite Q&A")
    disclosure = page.get_by_text("All replays as a list", exact=True)
    disclosure.press("Enter")
    rows = disclosure.locator("..").get_by_role("listitem")
    expect(rows).to_have_count(len(index))
    for row, sources in zip(rows.all(), reversed(inventories), strict=True):
        expected = []
        if "current_call" in sources:
            expected.append("Current call or prepared remarks")
        if "call_qa" in sources:
            expected.append("Q&A")
        expect(row.locator("small")).to_have_text(
            "· " + (" · ".join(expected) or "No call or Q&A source in replay inputs"))
    rows.first.get_by_role("link").click()
    expect(page.get_by_role("heading", level=1)).to_be_visible()


def verify_proof_navigation(page, base_url):
    page.goto(base_url + "hero.html")
    page.get_by_role("link", name="See the Archil recovery demo").press("Enter")
    expect(page).to_have_url(base_url + "proof.html#reader-visibility")
    expect(page.get_by_role("heading", name="What did the reader see?")).to_be_in_viewport()
    expect(page.get_by_role("region", name="What did the reader see?")).to_be_focused()
    page.get_by_text("Inspect each recovery probe", exact=True).press("Enter")
    for name in ("Publication recovery by reader", "Observed reader results during recovery"):
        table_region = page.get_by_role("region", name=name)
        table_region.focus()
        expect(table_region).to_be_focused()
        table_region.press("ArrowRight")
        assert table_region.evaluate("node => node.scrollWidth > node.clientWidth")
        page.wait_for_function("document.activeElement.scrollLeft > 0")
    index = page.get_by_role("navigation", name="Proof questions")
    header = page.locator(".nd-sidebar")
    checks = (
        ("What did readers see during the production failure?", "production-brief-recovery"),
        ("What did a scheduled night shift do?", "scheduled-night-evidence"),
        ("Did the reader see a broken brief?", "reader-visibility"),
        ("What happened on a second run?", "reader-visibility-repeat"),
        ("How much work was reused?", "incremental-replay"),
        ("Did the incremental results reproduce?", "incremental-workload-repeat"),
        ("Can two scenarios stay isolated?", "micron-checkpoint-forks"),
        ("Can I reproduce a claim?", "verification-receipts"),
    )
    for label, target in checks:
        link = index.get_by_role("link", name=label)
        assert link.bounding_box()["height"] >= 44
        link.tap()
        expect(page).to_have_url(base_url + "proof.html#" + target)
        destination = page.locator("#" + target)
        link.press("Enter")
        expect(destination).to_be_focused()
        heading = destination.get_by_role("heading", level=2).first
        expect(heading).to_be_in_viewport()
        header_box = header.bounding_box()
        assert heading.bounding_box()["y"] >= max(0, header_box["y"] + header_box["height"])

    production = page.locator("#production-brief-recovery")
    expect(production).to_contain_text("3:07:47 PM ET")
    expect(production).to_contain_text("7.40 seconds")
    expect(production.get_by_role("link", name="Open the recovery receipt on GitHub")).to_have_attribute(
        "href", "https://github.com/aleksarriola-max/night-desk/actions/runs/49380754186"
    )
    page.get_by_text("Compare every workload and phase", exact=True).press("Enter")
    workloads = page.get_by_role("region", name="Incremental workload measurements")
    expect(workloads.get_by_role("columnheader", name="Output bytes")).to_be_visible()
    workloads.focus()
    workloads.press("ArrowRight")
    page.wait_for_function("document.querySelector('.nd-workload-table').scrollLeft > 0")
    assert page.locator("html").evaluate("root => root.scrollWidth === root.clientWidth")


def verify_review_layout(browser, base_url, visual_output=None):
    routes = ("hero", "review", "earnings-week", "morning-brief", "sealed", "earnings", "compare", "proof")
    script_sizes = {}
    shared_sizes = {}
    if visual_output:
        visual_output.mkdir(parents=True, exist_ok=True)
    for width in (320, 390, 768, 1280, 1440):
        page = browser.new_page(viewport={"width": width, "height": 900}, reduced_motion="reduce")
        page.clock.set_fixed_time(datetime(2026, 12, 13, 15, tzinfo=UTC))
        for route in routes:
            page.goto(base_url + route + ".html")
            visible_width, scroll_width = page.locator("html").evaluate(
                "root => [root.clientWidth, root.scrollWidth]")
            assert scroll_width <= visible_width, (route, width, scroll_width)
            if width == 1440:
                inline = page.locator("script:not([src])").all_text_contents()
                script_sizes[route] = len(compress("\n".join(inline).encode("utf-8")))
                for script in page.locator('script[src^="workspace-"]').all():
                    source = script.get_attribute("src")
                    if source not in shared_sizes:
                        response = page.request.get(base_url + source)
                        assert response.ok
                        shared_sizes[source] = len(compress(response.body()))
            if visual_output and width in (390, 1440):
                page.screenshot(path=visual_output / f"{route}-{width}.png", full_page=True, animations="disabled")
        recovery = page.locator("#reader-visibility")
        if recovery.count():
            for label in (
                "Open the brief readers saw during the fault",
                "2 · Retry and recover",
                "Open the recovered brief",
            ):
                recovery.get_by_text(label, exact=True).press("Enter")
            for brief in recovery.locator(".nd-grid pre").all():
                expect(brief).to_be_visible()
            visible_width, scroll_width = page.locator("html").evaluate(
                "root => [root.clientWidth, root.scrollWidth]")
            assert scroll_width <= visible_width, ("expanded publication recovery", width, scroll_width)
            if visual_output and width in (390, 1440):
                recovery.screenshot(path=visual_output / f"publication-recovery-{width}.png", animations="disabled")
        page.context.close()
    print("Checked 40 viewport and route combinations plus expanded recovery for horizontal overflow.")
    print("Inline JavaScript gzip bytes by route:", script_sizes)
    print("Shared JavaScript gzip bytes by file:", shared_sizes)


def verify_browser_zoom(chromium_browser, base_url, *, executable=None):
    # Chrome's own setting changes the layout viewport and magnifies text and controls.
    with TemporaryDirectory(prefix="nightdesk-zoom-") as profile, chromium_browser.launch_persistent_context(
        profile, executable_path=executable, channel=None if executable else "chromium",
        no_viewport=True, args=["--window-size=1440,900"], reduced_motion="reduce",
    ) as context:
        page = context.pages[0]
        page.clock.set_fixed_time(datetime(2026, 12, 13, 15, tzinfo=UTC))
        page.goto(base_url + "review.html")
        baseline = page.evaluate("({width: innerWidth, ratio: devicePixelRatio})")
        settings = context.new_page()
        settings.goto("chrome://settings/appearance")
        settings.get_by_role("combobox", name="Page zoom").select_option(label="200%")
        settings.close()
        for route in ("hero", "review", "earnings-week", "morning-brief", "sealed", "earnings", "compare", "proof"):
            page.goto(base_url + route + ".html")
            viewport = page.evaluate("""({width: innerWidth, ratio: devicePixelRatio,
                client: document.documentElement.clientWidth, scroll: document.documentElement.scrollWidth})""")
            assert abs(viewport["ratio"] / baseline["ratio"] - 2) < 0.05, (route, viewport, baseline)
            assert abs(viewport["width"] * 2 - baseline["width"]) <= 4, (route, viewport, baseline)
            assert viewport["scroll"] <= viewport["client"], (route, viewport)
        page.goto(base_url + "earnings-week.html?week=2026-12-14")
        page.get_by_role("link", name="Prepare for Micron").focus()
        page.get_by_role("link", name="Prepare for Micron").press("Enter")
        expect(page).to_have_url(base_url + "sealed.html#micron-lab")
        page.get_by_role("button", name="Use recorded above scenario").press("Enter")
        expect(page.locator("#micron-explorer-result")).to_contain_text("2.62%")
    print("Verified eight routes at Chromium browser zoom 200%, including calendar-to-Micron by keyboard.")


def check_review_journey(root, *, chromium=None, visual_output=None, browser_zoom=False, pages_entry=False):
    entry = root.parent / "index.html" if pages_entry else None
    handler = partial(ReviewHandler, directory=root, pages_entry=entry)
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(executable_path=chromium)
                base_url = f"http://127.0.0.1:{server.server_port}{REVIEW_PREFIX}"
                if pages_entry:
                    landing = browser.new_page(viewport={"width": 390, "height": 844}, reduced_motion="reduce")
                    entry_url = base_url.removesuffix("review/")
                    response = landing.request.get(entry_url)
                    assert response.ok
                    assert 'rel="icon"' in response.text()
                    landing.goto(entry_url)
                    expect(landing).to_have_url(base_url + "hero.html")
                    expect(landing.get_by_role("region", name="Night shift snapshot")).to_be_visible()
                    landing.get_by_role("link", name="Set up my desk").press("Enter")
                    landing.get_by_role("button", name="Follow Micron Technology").press("Enter")
                    landing.goto(entry_url)
                    expect(landing).to_have_url(base_url + "review.html#your-desk")
                    expect(landing.get_by_role("navigation", name="Daily research")
                           .get_by_role("link", name="Open my Morning Brief")).to_be_visible()
                    landing.context.close()
                    static_entry = browser.new_page(java_script_enabled=False)
                    static_entry.goto(entry_url)
                    expect(static_entry).to_have_url(base_url + "hero.html")
                    static_entry.context.close()
                revision = browser.new_page(viewport={"width": 390, "height": 900}, reduced_motion="reduce")
                verify_brief_evidence_revision(revision, base_url)
                revision.context.close()
                freshness = browser.new_page()
                verify_run_freshness(freshness, base_url)
                freshness.context.close()
                compact = browser.new_page(viewport={"width": 320, "height": 740}, reduced_motion="reduce")
                verify_keyboard_drawer(compact, base_url)
                compact.context.close()
                nested = browser.new_page(viewport={"width": 1280, "height": 900}, reduced_motion="reduce")
                verify_nested_links(nested, base_url)
                verify_catalog_coverage(nested, base_url)
                nested.context.close()
                touch = browser.new_page(viewport={"width": 390, "height": 844}, has_touch=True,
                                         reduced_motion="reduce")
                verify_proof_navigation(touch, base_url)
                touch.context.close()
                motion = browser.new_page(viewport={"width": 320, "height": 740}, has_touch=True)
                verify_cover_motion_controls(motion, base_url)
                motion.context.close()
                verify_review_layout(browser, base_url, visual_output)
                first_visit = browser.new_page(viewport={"width": 390, "height": 900}, reduced_motion="reduce")
                verify_first_visit_setup(first_visit, base_url)
                brief_visitor = browser.new_page(viewport={"width": 390, "height": 900})
                brief_visitor.clock.set_fixed_time(datetime(2026, 12, 13, 15, tzinfo=UTC))
                brief_visitor.goto(base_url + "morning-brief.html")
                suggestions = brief_visitor.get_by_role("group", name="Companies with confirmed upcoming calls")
                suggestions.get_by_role("button", name="Follow Micron Technology").press("Enter")
                expect(suggestions).to_be_hidden()
                entries = brief_visitor.locator("[data-desk-entries]")
                expect(entries.get_by_role("link", name="Open confirmed call")).to_be_focused()
                expect(entries.get_by_role("link", name="Check Micron result")).to_be_visible()
                brief_visitor.reload()
                expect(entries.get_by_role("link", name="Check Micron result")).to_be_visible()
                brief_visitor.context.close()
                first_visit.context.close()
                temporary = browser.new_page(viewport={"width": 1440, "height": 900})
                verify_temporary_watchlist(temporary, base_url)
                temporary.context.close()
                page_only = browser.new_page(viewport={"width": 390, "height": 900})
                verify_temporary_watchlist(page_only, base_url, block_session=True)
                page_only.context.close()
                static = browser.new_page(viewport={"width": 390, "height": 900}, java_script_enabled=False)
                verify_static_review(static, base_url)
                static.context.close()
                tokyo = browser.new_page(viewport={"width": 390, "height": 900}, timezone_id="Asia/Tokyo")
                verify_calendar_timezone(tokyo, base_url)
                tokyo.context.close()
                for width in (390, 1440):
                    page = browser.new_page(viewport={"width": width, "height": 900}, reduced_motion="reduce")
                    verify_journey(page, base_url)
                    page.context.close()
                if browser_zoom:
                    verify_browser_zoom(playwright.chromium, base_url, executable=chromium)
        finally:
            server.shutdown()
            thread.join()
    print("Verified the personalized calendar, Micron lab, replay practice and comparison at 390 and 1440 CSS pixels.")


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--chromium")
    parser.add_argument("--visual-output", type=Path, help="save desktop and mobile screenshots")
    parser.add_argument("--pages-entry", action="store_true", help="test the Pages index beside the review directory")
    parser.add_argument("--browser-zoom", action="store_true", help="also verify 2x browser magnification")
    args = parser.parse_args()
    check_review_journey(args.root, chromium=args.chromium, visual_output=args.visual_output,
                         browser_zoom=args.browser_zoom, pages_entry=args.pages_entry)
