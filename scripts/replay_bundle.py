"""Record the provenance and byte inventory of a generated replay bundle."""
import argparse
import csv
import hashlib
import io
import json
import os
import posixpath
import re
import sys
from collections import Counter
from decimal import Decimal
from html import escape
from html.parser import HTMLParser
from math import isfinite
from pathlib import Path
from statistics import median
from urllib.parse import unquote, urlsplit

MANIFEST = "bundle-manifest.json"
EPS_MARKET_CSV = "eps-market-events.csv"
PUBLIC_EXHIBIT = "sealed-public-exhibit.html.bin"
RELEASE_EVIDENCE = "sealed-release-evidence.html"
INPUT_EXCLUSION_LABELS = {
    "nonpositive_eps_reference_for_percentage_threshold": "The percentage rule requires a positive EPS reference",
    "missing_pre_release_eps_reference": "Missing pre-release EPS reference",
    "unavailable_adjusted_eps_comparison": "Adjusted EPS comparison unavailable",
    "unavailable_relative_return": "Benchmark-relative return unavailable",
    "missing_comparability_metadata": "Missing comparability metadata",
}


def render_release_evidence(root, result):
    release = result["actual_release"]
    exhibit = Path("sealed-release") / Path(release["archive_path"]).name
    lines = (root / exhibit).read_text(encoding="utf-8").splitlines()
    sections = []
    for key, title in (("reported_adjusted_eps", "Adjusted diluted EPS"),
                       ("reported_gaap_eps", "GAAP diluted EPS"), ("reported_revenue", "Reported revenue")):
        if not (fact := result.get(key)):
            continue
        path, _, number = fact["locator"].rpartition(":L")
        if path != release["archive_path"] or not number.isdecimal() or not 1 <= int(number) <= len(lines):
            raise ValueError(f"Invalid SEC evidence line for {key}")
        excerpt = escape(lines[int(number) - 1])
        amount = escape(f'{fact["value"]} {fact["unit"]}')
        sections.append(f'<section id="{key}" tabindex="-1"><h2>{title}</h2><p>{amount} · line {number}</p>'
                        f'<blockquote>{excerpt}</blockquote></section>')
    source = escape(release["url"])
    heading = escape(f'{result["ticker"]} · {result["quarter"]}')
    public_capture = (f'<p>The retained SEC response matches the archived exhibit text. '
                      f'<a href="{PUBLIC_EXHIBIT}" download>Download the original SEC response</a>.</p>'
                      if (root / PUBLIC_EXHIBIT).is_file() else "")
    return f'''<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>{heading} SEC evidence</title>
<style>body{{background:#161310;color:#f8eee1;font:1rem/1.6 system-ui;margin:0}}
main{{width:min(50rem,calc(100% - 2rem));margin:2rem auto;overflow-wrap:anywhere}}
a{{color:#ffd68c}} section:target,a:focus-visible{{outline:3px solid #ffd68c;outline-offset:4px}}
section{{padding:.25rem .8rem;margin:1rem 0}} blockquote{{margin:.7rem 0}}</style></head><body><main>
<h1>{heading} SEC evidence</h1><p><a href="{source}">Official SEC exhibit</a> ·
<a href="{escape(exhibit.as_posix())}">Complete archived text</a></p>{public_capture}{"".join(sections)}</main></body></html>'''


def inventory(root):
    if not root.is_dir():
        raise ValueError("Replay bundle directory does not exist")
    result = {}
    for path in sorted(root.rglob("*")):
        relative = path.relative_to(root).as_posix()
        if path.is_symlink():
            raise ValueError(f"Unexpected link in bundle: {relative}")
        if path.is_file() and relative != MANIFEST:
            raw = path.read_bytes()
            result[relative] = {"bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}
    if not result:
        raise ValueError("Replay bundle contains no files")
    return result


class ReviewPage(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.anchors = set()
        self.links = []
        self.feed(html)
        self.close()

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if attrs.get("id"):
            self.anchors.add(attrs["id"])
        if tag == "a" and attrs.get("href"):
            self.links.append(attrs["href"])
        if tag == "link" and attrs.get("rel") == "stylesheet" and attrs.get("href"):
            self.links.append(attrs["href"])
        if tag == "tr":
            self.links.extend(attrs[key] for key in ("data-reference-evidence", "data-release-evidence") if attrs.get(key))


def verify_offline_links(root, files):
    pages = {
        name: ReviewPage((root / name).read_text(encoding="utf-8"))
        for name in files if name.endswith(".html")
    }
    targets = files.keys() | {MANIFEST}
    broken = []
    for name, page in pages.items():
        for href in page.links:
            url = urlsplit(href)
            if url.scheme in {"https", "http", "mailto"} or (not url.scheme and url.netloc):
                continue
            target = name
            if url.path:
                target = posixpath.normpath(posixpath.join(posixpath.dirname(name), unquote(url.path)))
            missing_anchor = url.fragment and target in pages and unquote(url.fragment) not in pages[target].anchors
            if url.scheme or target not in targets or missing_anchor:
                broken.append(f"{name}: {href}")
    if broken:
        raise ValueError("Broken offline review links: " + ", ".join(broken))


def verify_market_receipt(row, replay):
    from nightdesk.replay import closed_weekdays_between

    case = row["case"]
    observations = replay["observations"]
    keys = ("before_close", "after_close", "benchmark_before_close", "benchmark_after_close")
    actual = {key: Decimal(observations[key]["value"]) for key in keys}
    if {key: Decimal(value) for key, value in row["source_rows"].items()} != actual:
        raise ValueError(f"market: captured prices differ from replay for {case}")
    days = [observations[key]["available"][:10] for key in keys[:2]]
    if row["dates"] != days:
        raise ValueError(f"market: captured dates differ from replay for {case}")
    try:
        intervening = row["intervening_closed_weekdays"]
        if closed_weekdays_between(*days, intervening) != intervening:
            raise ValueError("unexpected closed weekdays")
    except ValueError as exc:
        raise ValueError(f"market: {case}: {exc}") from exc
    if set(row["metrics"]) != {"close_to_close_return_pct", "benchmark_return_pct", "return_vs_benchmark_pp"}:
        raise ValueError(f"market: unexpected return metrics for {case}")
    if any(Decimal(value) != Decimal(replay["metrics"][key]) for key, value in row["metrics"].items()):
        raise ValueError(f"market: captured returns differ from replay for {case}")


def verify_consensus_receipt(row, replay, *, primary=False):
    from nightdesk.replay import timestamp

    observations = replay["observations"]
    reference = observations.get("adjusted_eps_reference") if primary else (
        observations.get("study_eps_reference") or observations.get("adjusted_eps_reference")
    )
    if row.get("status") == "unavailable":
        if reference is not None or row.get("reason") != "no_verified_comparable_eps_reference":
            raise ValueError(f"consensus: unavailable status differs from replay for {row['case']}")
        return
    if reference is None:
        raise ValueError(f"consensus: receipt lacks a comparable replay reference for {row['case']}")
    available, cutoff = timestamp(row["available_for_replay"]), timestamp(row["cutoff"])
    documented = timestamp(row["document_timestamp"])
    if row.get("evidence_mode") == "retained_extract":
        from scripts.check_consensus import retained_article_evidence

        value, evidence, _ = retained_article_evidence(row["case"], row, reference["url"], primary=primary)
        if (Decimal(value) != Decimal(row["eps_usd"])
                or hashlib.sha256(evidence.encode()).hexdigest() != row["matched_evidence_sha256"]):
            raise ValueError(f"consensus: retained extract differs from the receipt for {row['case']}")
    kind = row["timestamp_kind"]
    timing_ok = (
        documented < available if kind in ("document_creation_before_dated_issue", "publisher_link_before_dated_issue")
        else kind in ("publisher_publication", "publisher_revision", "sec_filing_acceptance") and documented == available
    )
    if (Decimal(row["eps_usd"]) != Decimal(reference["value"]) or row["source"] != reference["url"]
            or reference["unit"] != "USD/share" or reference.get("basis") != "issuer-adjusted-diluted"):
        raise ValueError(f"consensus: captured EPS or source differs from replay for {row['case']}")
    if (available != timestamp(reference["available"]) or cutoff != timestamp(replay["cutoff"])
            or available >= cutoff or not timing_ok):
        raise ValueError(f"consensus: captured timing differs from replay for {row['case']}")
    if row["case"] == "nvda-fy25q4" and not primary and "study_eps_reference" in observations:
        alternate = row["primary_reference"]
        if any(alternate[key] != row[key] for key in ("case", "input_sha256")):
            raise ValueError("consensus: primary receipt identifies a different replay")
        verify_consensus_receipt(alternate, replay, primary=True)


def verify_sec_receipt(row, replay):
    from nightdesk.replay import timestamp

    accepted = timestamp(row["accepted_at"])
    supplemental = ("avgo_ai_revenue", "avgo_next_ai_revenue", "avgo_next_revenue_guidance",
                    "avgo_next_operating_margin", "nvda_blackwell_revenue", "nvda_adjusted_gross_margin", "nvda_prior_adjusted_gross_margin_recap",
                    "nvda_next_adjusted_gross_margin_guide", "nvda_next_gross_margin_guide_band",
                    "nvda_gross_margin_excluding_h20", "nvda_h20_charge")
    for key in ("revenue", "gaap_eps", "adjusted_eps", *(key for key in supplemental if key in replay["observations"])):
        observed = replay["observations"][key]
        recorded = row["observations"][key]
        if (Decimal(recorded["value"]) != Decimal(observed["value"])
                or recorded["unit"] != observed["unit"] or recorded.get("basis") != observed.get("basis")):
            raise ValueError(f"sec: captured {key} value, unit or basis differs from replay for {row['case']}")
        if recorded.get("url", row["url"]) != observed["url"] or accepted != timestamp(observed["available"]):
            raise ValueError(f"sec: captured {key} source or timing differs from replay for {row['case']}")
    if bridge := row.get("revenue_bridge"):
        from nightdesk.revenue_bridge import verify_micron_revenue_bridge

        if row["case"] != "mu-fy26q4":
            raise ValueError("Micron bridge is attached to a different filing")
        verify_micron_revenue_bridge(bridge)
        reported = Decimal(replay["observations"]["revenue"]["value"])
        if (Decimal(bridge["total"]["current"]) / 1000).quantize(Decimal("0.01")) != reported:
            raise ValueError("Micron bridge does not match the replayed consolidated revenue")
    if guidance := row.get("guidance"):
        reference = replay["observations"]["adjusted_eps_reference"]
        if (Decimal(guidance["value"]) != Decimal(reference["value"]) or guidance["url"] != reference["url"]
                or timestamp(guidance["accepted_at"]) != timestamp(reference["available"])):
            raise ValueError(f"sec: captured issuer guidance differs from replay for {row['case']}")


def verify_nvidia_split(receipts, replays):
    report = receipts.get("fy25q2", {})
    if not (split := report.get("stock_split")):
        return
    effective_date = split["effective_date"]
    if (effective_date != "2024-06-07" or split["new_shares_per_old_share"] != 10
            or split["post_split_figures_retroactively_adjusted"] is not True
            or report["accepted_at"][:10] <= effective_date
            or not 1 <= split["line"] <= report["lines"]
            or len(split["line_sha256"]) != 64
            or any(char not in "0123456789abcdef" for char in split["line_sha256"])):
        raise ValueError("NVIDIA split evidence is inconsistent with the issuer filing")
    for case in ("nvda-fy24q3", "nvda-fy24q4", "nvda-fy25q1"):
        if case not in replays:
            continue
        rows = replays[case]["observations"]
        for field in ("gaap_eps", "adjusted_eps", "adjusted_eps_reference"):
            row = rows[field]
            if row["available"][:10] >= effective_date or row.get("share_basis") != "Pre-split shares":
                raise ValueError(f"{case}: EPS share basis disagrees with the issuer split date")


def verify_receipt_inventory(name, rows, expected):
    captured = {row["case"]: row["input_sha256"] for row in rows}
    if len(captured) != len(rows):
        raise ValueError(f"{name}: duplicate case receipts")
    mismatched = sorted(case for case in expected.keys() | captured.keys()
                        if expected.get(case) != captured.get(case))
    if mismatched:
        raise ValueError(f"{name}: missing, unexpected or stale receipts for " + ", ".join(mismatched))


def verify_evidence_coverage(root, *, include_transcript=True):
    index = json.loads((root / "replay-cases.json").read_text(encoding="utf-8"))
    expected = {case["case"]: case["input_sha256"] for case in index}
    if not expected or len(expected) != len(index):
        raise ValueError("Expected a unique and non-empty replay case inventory")
    last_phase = {}
    for case in index:
        report = json.loads((root / case["replay"]).read_text(encoding="utf-8"))
        if not report or any(row["input_sha256"] != case["input_sha256"] for row in report):
            raise ValueError(f"Replay input hash differs for {case['case']}")
        last_phase[case["case"]] = report[-1]
    coverage = {}
    for name, filename in (
        ("sec", "sec-exhibit-receipt.json"),
        ("consensus", "consensus-receipts.json"),
        ("market", "market-close-receipt.json"),
    ):
        path = root / filename
        if name == "sec" and not path.is_file():
            coverage[name] = {"verified": 0, "status": "unavailable"}
            continue
        document = json.loads(path.read_text(encoding="utf-8"))
        if name == "sec":
            rows = list(document.values())
        elif name == "market":
            rows = list(document["windows"].values())
        else:
            rows = document
        verify_receipt_inventory(name, rows, expected)
        validate_receipt = {"sec": verify_sec_receipt, "market": verify_market_receipt,
                            "consensus": verify_consensus_receipt}[name]
        for row in rows:
            validate_receipt(row, last_phase[row["case"]])
        if name == "sec":
            verify_nvidia_split(document, last_phase)
        coverage[name] = {"verified": len(rows), "status": "complete"}
        if name == "consensus" and (unavailable := sorted(row["case"] for row in rows if row.get("status") == "unavailable")):
            coverage[name] = {"verified": len(rows) - len(unavailable), "status": "partial", "unavailable": unavailable}
        if name == "consensus" and (retained := sorted(
            row["case"] for row in rows if row.get("evidence_mode") == "retained_extract"
        )):
            coverage[name]["retained_extracts"] = retained
        if name == "consensus" and (retained_primary := sorted(
            row["case"] for row in rows
            if row.get("primary_reference", {}).get("evidence_mode") == "retained_extract"
        )):
            coverage[name]["retained_primary_extracts"] = retained_primary
    if not include_transcript:
        return {"case_count": len(expected), "coverage": coverage}
    transcript_path = root / "transcript-receipts.json"
    transcript_roles = {}
    if transcript_path.is_file():
        receipts = json.loads(transcript_path.read_bytes())
        archive = json.loads((root / "transcript-archive-receipt.json").read_bytes())
        if set(receipts) != set(archive["paths"]) or len(receipts) != archive["verified_receipts"]:
            raise ValueError("Transcript publisher and Archil receipts differ")
        unique_paths = len(set(archive["paths"].values()))
        if archive.get("unique_archived_pages", unique_paths) != unique_paths:
            raise ValueError("Archived transcript page count differs from its paths")
        inputs = {}
        for item in index:
            raw = (root / item["input"]).read_bytes()
            if hashlib.sha256(raw).hexdigest() != item["input_sha256"]:
                raise ValueError(f"Transcript case input hash differs for {item['case']}")
            inputs[item["case"]] = json.loads(raw.decode("utf-8-sig"))
        for row in receipts.values():
            case = row["case"]
            if case not in expected or row["input_sha256"] != expected[case]:
                raise ValueError(f"Transcript receipt is unexpected or stale for {case}")
            roles = transcript_roles.setdefault(case, [])
            role = row["source_key"]
            if role in roles:
                raise ValueError(f"Duplicate transcript role for {case}")
            source = inputs[case]["sources"].get(role, {})
            if ("receipt" not in source or row["receipt"] != source["receipt"]
                    or row.get("timing") != source.get("timing")):
                raise ValueError(f"Transcript source or extraction receipt differs for {case} {role}")
            roles.append(role)
        for case, document in inputs.items():
            roles = {key for key, source in document["sources"].items() if "receipt" in source}
            if roles != set(transcript_roles.get(case, ())):
                raise ValueError(f"Transcript coverage omits a documented source for {case}")
    count = len(transcript_roles)
    coverage["transcript"] = {
        "verified": count,
        "status": "complete" if count == len(expected) else "partial" if count else "unavailable",
        "cases": {case: sorted(transcript_roles.get(case, ())) for case in sorted(expected)},
    }
    return {"case_count": len(expected), "coverage": coverage}


def outcome_interval(label, interval, covered, unit):
    if interval is None:
        return f"{label} interval unavailable for the realized scenario."
    low, high = map(float, interval)
    status = "inside" if covered else "outside"
    return f"{label} was {status} the sealed interval ({low:+.2f} to {high:+.2f} {unit})."


def sealed_ranges_table(scenario, buckets):
    def interval(sample, range_key, median_key, count_key, unit):
        count = int(sample[count_key])
        bounds = sample[range_key]
        if bounds is None:
            return f"Range unavailable ({count} comparable events)"
        low, high = map(Decimal, bounds)
        median = Decimal(sample[median_key])
        return (f"{low:+.2f} to {high:+.2f} {unit}<br>"
                f"Median {median:+.2f} {unit} · {count} comparable events")

    rows = []
    for key, label in buckets:
        sample = scenario["scenarios"][key]
        stock = interval(sample, "stock_range_pct", "stock_median_pct", "stock_n", "%")
        if sample["stock_n"] and (directions := sample.get("stock_directions")):
            stock += (f'<br>{int(directions["up"])} up, {int(directions["flat"])} flat, '
                      f'{int(directions["down"])} down')
        relative = interval(sample, "range_pp", "median_pp", "n", "pp")
        if sample["n"] and (directions := sample.get("relative_directions")):
            relative += (f'<br>{int(directions["up"])} outperformed, {int(directions["flat"])} matched, '
                         f'{int(directions["down"])} underperformed')
        rows.append(f'<tr><th scope="row">{escape(label)}</th><td>{stock}</td><td>{relative}</td></tr>')
    benchmark = escape(scenario["benchmark"])
    minimum = int(scenario["minimum_comparables"])
    return (f'<table><caption>Middle 50% of the comparable historical returns '
            f'({minimum} prior events required per range)</caption>'
            '<thead><tr><th scope="col">EPS outcome</th><th scope="col">Stock return</th>'
            f'<th scope="col">Return versus {benchmark}</th></tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table>'
            '<p>The endpoints are the 25th and 75th percentiles of the eligible prior events. '
            'Returns can fall outside this historical range. Direction counts describe the sample. '
            'Matching the benchmark means the relative return was exactly zero.</p>')


def archived_training_replays(root):
    from nightdesk.replay import replay

    archived = {}
    for path in sorted((root / "training-versions").glob("*.json")):
        result = replay(path)
        if result["input_sha256"] != path.stem:
            raise ValueError(f"Archived training version has the wrong content hash: {path.name}")
        archived[path.stem] = result
    return archived


def sealed_training_section(scenario, buckets, market_pages, market_replays):
    from nightdesk.return_study import scenario_bucket

    inputs = scenario.get("training_inputs", [])
    exclusions = scenario.get("excluded_input_cases", [])
    if not market_pages or not (inputs or exclusions):
        return ""
    labels = dict(buckets)
    threshold_raw = scenario.get("surprise_threshold_pct")
    threshold = Decimal(threshold_raw) if threshold_raw is not None else None
    rows = []
    missing = 0
    for digest in inputs:
        replay = market_replays.get(digest)
        if replay is None:
            missing += 1
            continue
        facts = replay["observations"]
        reference = facts.get("study_eps_reference") or facts["adjusted_eps_reference"]
        bucket = scenario_bucket(Decimal(facts["adjusted_eps"]["value"]), Decimal(reference["value"]), threshold)
        heading = escape(f'{replay["ticker"]} {replay["quarter"]}')
        metrics = replay["metrics"]
        stock = metrics.get("stock_return_unrounded_pct", metrics.get("close_to_close_return_pct"))
        relative = Decimal(metrics.get("return_vs_benchmark_unrounded_pp", metrics["return_vs_benchmark_pp"]))
        stock_label = f"{Decimal(stock):+.2f}%" if stock is not None else "Unavailable"
        page = escape(market_pages[digest])
        rows.append(
            f'<tr><th scope="row"><a href="{page}">{heading}</a></th>'
            f'<td>{escape(labels[bucket])}</td><td>{stock_label}</td><td>{relative:+.2f} pp</td></tr>'
        )
    unavailable = f"<p>{missing} sealed input versions are unavailable in this bundle.</p>" if missing else ""
    excluded_rows = []
    for entry in exclusions:
        digest = entry["input_sha256"]
        title = escape(f'{entry["ticker"]} {entry["quarter"]}')
        if page := market_pages.get(digest):
            title = f'<a href="{escape(page)}">{title}</a>'
        detail = "; ".join(escape(INPUT_EXCLUSION_LABELS.get(reason, reason)) for reason in entry["reasons"])
        excluded_rows.append(f"<li>{title} · {detail}.</li>")
    excluded = (f'<p>Cases excluded by the input rules</p><ul>{"".join(excluded_rows)}</ul>'
                if excluded_rows else "")
    return (
        f'<details><summary>Historical inputs in this seal ({len(inputs)})</summary>{unavailable}'
        '<table><caption>Returns for the replay versions recorded in the seal</caption><thead>'
        '<tr><th scope="col">Event</th><th scope="col">EPS outcome</th><th scope="col">Stock</th>'
        '<th scope="col">Relative</th></tr></thead>'
        f'<tbody>{"".join(rows)}</tbody></table>{excluded}</details>'
    )


def micron_guidance_comparison(reference, prior, reported=None):
    facts = prior["observations"]
    midpoint = facts["next_quarter_adjusted_eps_guidance"]
    floor = facts["next_quarter_adjusted_eps_guidance_low"]
    if any(reference[field] != fact[field] for field in ("unit", "basis") for fact in (midpoint, floor)):
        return ""
    center, lower = Decimal(midpoint["value"]), Decimal(floor["value"])
    if center != Decimal(reference["value"]) or lower >= center:
        return ""
    upper = 2 * center - lower
    band = f"September issuer guidance band: {lower:.2f} to {upper:.2f} USD/share."
    if reported is not None:
        actual = Decimal(reported)
        relation = "below" if actual < lower else "above" if actual > upper else "within"
        band += f" Reported EPS was {relation} this band."
    return (f'<p>{band} <a href="mu-fy26q4/release.html#obs-next_quarter_adjusted_eps_guidance_low">'
            'Check the reported guidance.</a></p>')


def sealed_scenarios_section(root, market_pages=None, market_replays=None):
    rows = []
    has_micron_q1 = False
    micron_prior = next((replay for replay in (market_replays or {}).values()
                         if (replay["ticker"], replay["quarter"]) == ("MU", "Q4 FY2026")
                         and "next_quarter_adjusted_eps_guidance_low" in replay["observations"]), None)
    for path in sorted(root.glob("*-pre-release-seal.json")):
        receipt = json.loads(path.read_bytes())
        scenario = receipt["packet"]["scenario"]
        schedule = receipt["packet"]["scheduled_release"]
        threshold = scenario.get("surprise_threshold_pct")
        title = f'{scenario["ticker"]} {scenario["quarter"]}'
        has_micron_q1 |= title == "MU Q1 FY2027"
        condition = f"EPS at least +{threshold}% versus the reference" if threshold is not None else "EPS above the reference"
        reference = scenario["eps_reference"]
        reference_label = escape(f'{reference["value"]} {reference["unit"]}')
        cohort = scenario.get("study_cohort", {})
        reference_method = {
            "issuer-non-gaap-guidance-midpoint": "Issuer guidance midpoint",
            "newsquawk-reported-consensus": "Newsquawk-reported consensus",
        }.get(cohort.get("estimate_method"), "Sealed EPS reference")
        basis = " · Adjusted diluted EPS" if reference.get("basis") == "issuer-adjusted-diluted" else ""
        market_window = ""
        if cohort.get("market_window") == "regular-close-to-next-regular-close":
            market_window = "<p>Market window: regular close to the next regular close.</p>"
        trigger = ""
        buckets = (("beat", "Above reference"), ("meet_or_miss", "At or below reference"))
        if threshold is not None:
            buckets = (("at_least_threshold", f"At least +{threshold}%"), ("below_threshold", f"Below +{threshold}%"))
            target_eps = Decimal(reference["value"]) * (1 + Decimal(threshold) / 100)
            target_label = escape(f'{target_eps.normalize():f} {reference["unit"]}')
            trigger = f' The threshold is met at {target_label} or higher.'
        recorded = escape(receipt["proof"]["observed_by_archil"])
        cutoff = escape(scenario.get("cutoff", ""))
        cutoff_line = f'Evidence cutoff <time datetime="{cutoff}">{cutoff}</time>. ' if cutoff else ""
        deadline = escape(schedule["at"])
        timing_basis = escape(schedule.get("timing_basis", ""))
        plan = f'Seal deadline <time datetime="{deadline}">{deadline}</time>.'
        for caption, url in (("Announcement source", schedule["url"]),
                             ("EPS reference source", reference["url"])):
            parsed = urlsplit(url)
            if parsed.scheme == "https" and parsed.hostname and not parsed.username and not parsed.password:
                plan += f' <a href="{escape(url)}">{caption}</a>.'
        if timing_basis:
            plan += f' {timing_basis}'
        outcome = path.with_name(path.name.replace("-seal.json", "-outcome.json"))
        market_outcome = path.with_name(path.name.replace("-seal.json", "-market-receipt.json"))
        if market_outcome.is_file():
            outcome = market_outcome
        release_receipt = path.with_name(path.name.replace("-seal.json", "-release-receipt.json"))
        archived_release = None
        reported = None
        stage = "Awaiting issuer release"
        result_line = ('<br>Awaiting the official release to classify the EPS surprise. '
                       'Return scoring requires the completed market window.')
        if release_receipt.is_file():
            stage = "Release reconciled · Awaiting market closes"
            result = json.loads(release_receipt.read_bytes())
            reported = result["reported_adjusted_eps"]["value"]
            archived_release = result["actual_release"].get("archive_path")
            eps = escape(result["reported_adjusted_eps"]["value"])
            unit = escape(result["reported_adjusted_eps"]["unit"])
            delta = Decimal(result["eps_surprise_usd_per_share"])
            realized = escape(dict(buckets)[result["realized_scenario"]])
            result_line = (f'<br>Reported EPS {eps} {unit}. Surprise {delta:+.2f} {unit}. Outcome: {realized}. '
                           f'Return scoring is pending the completed market window. '
                           f'<a href="{escape(release_receipt.name)}">Open the release-stage receipt</a>.')
        if outcome.is_file():
            stage = "Market window reconciled"
            result = json.loads(outcome.read_bytes())
            reported = result["reported_adjusted_eps"]["value"]
            eps = escape(result["reported_adjusted_eps"]["value"])
            unit = escape(result["reported_adjusted_eps"]["unit"])
            actual = float(result["observed_equity_return_unrounded_pct"])
            relative = float(result["observed_relative_return_pp"])
            stock_result = outcome_interval("Stock return", result["sealed_stock_range_pct"],
                                            result["stock_interval_covered"], "%")
            relative_result = outcome_interval("Relative return", result["sealed_range_pp"],
                                               result["interval_covered"], "percentage points")
            delta = Decimal(result["eps_surprise_usd_per_share"])
            surprise = f'{delta:+.2f} {unit} versus the sealed reference'
            if result["eps_surprise_pct"] is not None:
                surprise += f' ({Decimal(result["eps_surprise_pct"]):+.2f}%)'
            realized = escape(dict(buckets)[result["realized_scenario"]])
            window = result["market_window"]
            before = escape(window["before_close"][:10])
            after = escape(window["after_close"][:10])
            benchmark = escape(result["benchmark"])
            release_url = result["actual_release"]["url"]
            parts = urlsplit(release_url)
            release_link = (f'<a href="{escape(release_url)}">Open the official release</a>. '
                            if parts.scheme == "https" and parts.hostname else "")
            result_line = (f'<br>Reported EPS {eps} {unit}. Surprise {surprise}. Outcome: {realized}.<br>'
                           f'From {before} close to {after} close, stock {actual:+.2f}%. '
                           f'Relative to {benchmark}: {relative:+.2f} percentage points. '
                           f'{stock_result} {relative_result}<br>{release_link}'
                           f'<a href="{escape(outcome.name)}">Open the outcome receipt</a>.')
        if archived_release:
            if gaap := result.get("reported_gaap_eps"):
                result_line += f' GAAP diluted EPS {escape(gaap["value"])} {escape(gaap["unit"])}.'
            if revenue := result.get("reported_revenue"):
                result_line += f' Reported revenue {escape(revenue["value"])} {escape(revenue["unit"])}.'
            exhibit = Path("sealed-release") / Path(archived_release).name
            if (root / exhibit).is_file():
                result_line += f' <a href="{escape(exhibit.as_posix())}">Read the archived SEC exhibit</a>.'
            if (root / RELEASE_EVIDENCE).is_file():
                for key, label in (("reported_adjusted_eps", "Adjusted EPS line"),
                                   ("reported_gaap_eps", "GAAP EPS line"), ("reported_revenue", "Revenue line")):
                    if result.get(key):
                        result_line += f' <a href="{RELEASE_EVIDENCE}#{key}">{label}</a>.'
        guidance = (micron_guidance_comparison(reference, micron_prior, reported)
                    if micron_prior and title == "MU Q1 FY2027" else "")
        rows.append(f'<li><article><h3>{escape(title)} · {escape(condition)}</h3>'
                    f'<p class="seal-stage">{escape(stage)}</p>'
                    f'<p>{reference_method}: {reference_label}{basis}.{trigger}</p>{guidance}{market_window}'
                    f'{sealed_ranges_table(scenario, buckets)}'
                    f'{sealed_training_section(scenario, buckets, market_pages, market_replays)}'
                    f'<p>{cutoff_line}Observed by Archil <time datetime="{recorded}">{recorded}</time>. '
                    f'<a href="{escape(path.name)}">Open the seal receipt</a>.<br>{plan}{result_line}</p></article></li>')
    schedule = ""
    if has_micron_q1:
        schedule = (
            '<p>Micron scheduled two webcasts for December 17, 2026. '
            '<a href="https://investors.micron.com/events-and-presentations/event-details/2026/'
            'Microns-First-Quarter-2027-Financial-Call/default.aspx">Financial call at 4:30 p.m. ET</a> '
            'and <a href="https://investors.micron.com/events-and-presentations/event-details/2026/'
            'Microns-Post-Earnings-Analyst-Call-Q1-2017/default.aspx">analyst call at 6 p.m. ET</a>. '
            'The release receipt records the SEC filing time separately.</p>'
        )
    return ('<section aria-labelledby="pre-release-captures">'
            '<h2 id="pre-release-captures" tabindex="-1">Pre-release captures</h2>'
            f'{schedule}<ul class="sealed-scenarios">' + "".join(rows) + "</ul></section>") if rows else ""


def nvidia_split_section(root):
    path = root / "sec-exhibit-receipt.json"
    if not path.is_file():
        return ""
    report = json.loads(path.read_bytes()).get("fy25q2", {})
    if not (split := report.get("stock_split")):
        return ""
    url = urlsplit(report["url"])
    if url.scheme != "https" or url.hostname != "www.sec.gov":
        raise ValueError("NVIDIA split requires its SEC exhibit link")
    return f"""<details><summary>NVIDIA EPS and the June 2024 stock split</summary>
<p>NVIDIA completed a {int(split["new_shares_per_old_share"])}-for-one split on
{escape(split["effective_date"])}. Its Q2 FY2025 release presents retroactively adjusted EPS.
The Q3 FY2024, Q4 FY2024 and Q1 FY2025 replays preserve the original pre-split EPS and pre-split
consensus for each release.</p>
<p>Use the percentage surprise to compare these EPS surprises across the split.
<a href="{escape(report["url"])}">SEC exhibit, normalized line {int(split["line"])}</a> ·
<a href="sec-exhibit-receipt.json">Verification receipt</a>.</p></details>"""


def micron_revenue_section(root):
    path = root / "sec-exhibit-receipt.json"
    if not path.is_file():
        return ""
    report = json.loads(path.read_bytes()).get("mu-fy26q4", {})
    bridge = report.get("revenue_bridge")
    if bridge is None:
        return ""
    total = bridge["total"]
    rows = []
    for name, row in [(unit["name"], unit) for unit in bridge["units"]] + [
        ("Remainder to consolidated revenue", bridge["remainder"]), ("Consolidated revenue", total),
    ]:
        rows.append(f'<tr><th scope="row">{escape(name)}</th>'
                    f'<td>{int(row["prior"]):,}</td><td>{int(row["current"]):,}</td>'
                    f'<td>{int(row["change"]):+,}</td>'
                    f'<td>{int(row["line"]) if "line" in row else "Derived"}</td></tr>')
    url = urlsplit(report["url"])
    if url.scheme != "https" or url.hostname != "www.sec.gov":
        raise ValueError("Micron bridge requires its SEC exhibit link")
    source = escape(report["url"])
    evidence = ""
    if bridge.get("evidence_version") == 2:
        items = []
        for name, row in [("Consolidated revenue", total), *((unit["name"], unit) for unit in bridge["units"])]:
            items.append(f'<li><strong>{escape(name)}</strong> · Line {int(row["line"])}'
                         f'<br><code>{escape(row["line_text"])}</code></li>')
        evidence = ('<details><summary>Read the retained SEC revenue lines</summary>'
                    '<ul>' + "".join(items) + '</ul></details>')
    return f"""<section aria-labelledby="micron-revenue-title">
<h3 id="micron-revenue-title">Micron revenue by business unit</h3>
<p>This reconciles the change from Q3 to Q4. The guidance ceiling is a company-wide figure.</p>
<table><caption>Micron sequential revenue change in USD millions</caption>
<thead><tr><th scope="col">Business unit</th><th scope="col">Q3 FY2026</th><th scope="col">Q4 FY2026</th>
<th scope="col">Change</th><th scope="col">Source line</th></tr></thead><tbody>{"".join(rows)}</tbody></table>
<p>Line numbers refer to the normalized exhibit. <a href="{source}">Open the SEC exhibit</a> or
<a href="sec-exhibit-receipt.json">inspect the verification receipt</a>.</p>
{evidence}
</section>"""


def core_coverage_section(root, case_pages):
    path = root / "evidence-coverage.json"
    if not path.is_file():
        return ""
    report = json.loads(path.read_bytes())
    data, total = report["coverage"], int(report["case_count"])
    rows = []
    for key, label in (("sec", "SEC release figures"), ("consensus", "Comparable pre-release EPS reference"),
                       ("market", "Stock and benchmark closes")):
        if key not in data:
            continue
        coverage = data[key]
        count = int(coverage["verified"])
        status = f"{count} of {total}" if coverage["status"] != "unavailable" else "Verification unavailable"
        missing = []
        for case in coverage.get("unavailable", ()):
            name = escape(case.upper().replace("-", " "))
            missing.append(f'<a href="{case_pages[case]}">{name}</a>' if case in case_pages else name)
        detail = ""
        if missing:
            detail = "<br>Unavailable for " + ", ".join(missing)
        for mode, description in (
            ("retained_extracts", "Retained source extract for "),
            ("retained_primary_extracts", "Retained primary-reference extract for "),
        ):
            retained = []
            for case in coverage.get(mode, ()):
                name = escape(case.upper().replace("-", " "))
                retained.append(f'<a href="{case_pages[case]}">{name}</a>' if case in case_pages else name)
            if retained:
                detail += "<br>" + description + ", ".join(retained)
        rows.append(f'<tr><th scope="row">{label}</th><td>{status}{detail}</td></tr>')
    return ('<h2>Source coverage</h2><table><caption>Verified evidence by source</caption>'
            '<thead><tr><th scope="col">Evidence</th><th scope="col">Cases verified</th></tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table>')


def micron_analyst_calls(case_pages):
    q3_remarks = "https://s25.q4cdn.com/621799436/files/doc_events/2026/06/Q3-FY26-Prepared-Remarks.pdf"
    q4_remarks = "https://s25.q4cdn.com/621799436/files/doc_financials/2026/q4/Q4-FY26-Prepared-Remarks.pdf"
    events = (
        ("mu-fy26q3", "Q3 FY2026", "2026-06-24",
         "https://events.q4inc.com/attendee/315432329",
         "Official analyst webcast page",
         "https://stockanalysis.com/stocks/mu/transcripts/695617-q3-2026-post-call/",
         "https://www.roic.ai/quote/TSX-MU/transcripts/2026-year/3-quarter#:~:text=the%20majority%20of%20the%20fiscal",
         "In response to Jim Schneider, Manish Bhatia said construction would account for most FY2027 "
         "capital spending and that new sites would begin contributing to bit output in calendar 2028.",
         f"{q3_remarks}#page=10",
         "The prepared remarks give the comparison with fiscal 2026. They attribute more than half "
         "of the expected year-over-year capex increase to construction."),
        ("mu-fy26q4", "Q4 FY2026", "2026-09-30",
         "https://investors.micron.com/events-and-presentations/",
         "Official event archive",
         "https://stockanalysis.com/stocks/mu/transcripts/742832-q4-2026-post-call/",
         "https://www.roic.ai/quote/MU/transcripts/2026-year/4-quarter#:~:text=the%20majority%20of%20the%20construction",
         "In response to Chris Caso, Manish Bhatia said most of the construction spending increase "
         "versus the prior FY2027 plan was for cleanrooms expected online in late 2028 or later.",
         f"{q4_remarks}#page=5",
         "The prepared remarks confirm the increase versus the prior plan. They distinguish bringing "
         "cleanroom availability forward from the timing of equipment spending."),
    )
    items = [
        f'<li><a href="{case_pages[case]}">Micron {quarter} replay</a> '
        f'· <a href="{url}">{label}</a> · <time datetime="{date}">{date}</time>, 6:00 p.m. ET'
        f'<p>{note} <a href="{transcript}">Read the Quartr transcript on Stock Analysis</a> · '
        f'<a href="{crosscheck}">Find the answer in the ROIC AI transcript</a>.</p>'
        f'<p>{context} <a href="{remarks}">Check Micron’s prepared remarks</a>.</p></li>'
        for case, quarter, date, url, label, transcript, crosscheck, note, remarks, context in events if case in case_pages
    ]
    if not items:
        return ""
    comparison = ""
    if len(items) == len(events):
        comparison = (
            "<p>Compare the same project across quarters. Micron kept its first-wafer-output guidance "
            "for Idaho ID1 at mid-2027 and ID2 at late 2028. "
            f'<a href="{q3_remarks}#page=6">Q3 manufacturing update</a> · '
            f'<a href="{q4_remarks}#page=2">Q4 manufacturing update</a>.</p>'
        )
    return ('<details><summary>Micron post-earnings analyst calls</summary>'
            '<p>These notes cite third-party transcripts of the separate analyst sessions. '
            'Verification against the original webcast audio remains pending.</p>'
            f'<ul>{"".join(items)}</ul>{comparison}</details>')


def broadcom_webcasts(case_pages):
    events = (
        ("avgo-fy26q3", "Q3 FY2026", "2026-09-02T17:00:00-04:00", "q3",
         "https://www.fool.com/earnings/call-transcripts/2026/09/09/broadcom-avgo-q3-2026-earnings-call-transcript/"),
        ("avgo-fy26q4", "Q4 FY2026", "2026-12-09T17:00:00-05:00", "q4",
         "https://stockanalysis.com/stocks/avgo/transcripts/742996-q4-2026/"),
    )
    rows = []
    for case, quarter, at, slug, transcript in events:
        if case not in case_pages:
            continue
        url = f"https://investors.broadcom.com/events/event-details/{slug}-2026-broadcom-earnings-conference-call"
        rows.append(f'<li><a href="{case_pages[case]}">Broadcom {quarter} replay</a> · '
                    f'<a href="{url}">Official webcast page</a> · <a href="{transcript}">Third-party transcript</a>'
                    f' · <time datetime="{at}">{at[:10]}</time>, 5:00 p.m. ET</li>')
    if not rows:
        return ""
    comparison = ""
    if len(rows) == len(events):
        comparison = (
            '<p>The Q3 and Q4 transcripts put the fiscal 2027 AI semiconductor revenue outlook at '
            '$115 billion and $125 billion, respectively. In Q3 Q&amp;A, management described checking '
            'customers’ site and power readiness before including capacity in its forecast. '
            'The Q4 transcript says management expected the fiscal 2027 sites to support the revised outlook.</p>'
            '<p>Broadcom reported $22.3 billion of Q4 AI semiconductor revenue in its '
            '<a href="https://www.sec.gov/Archives/edgar/data/1730168/000173016826000089/avgo-11012026x8kxex99.htm">'
            'SEC exhibit</a>.</p>'
        )
    return ('<details><summary>Broadcom earnings webcasts</summary>'
            '<p>Broadcom lists audio replays for these calls. The player requests registration details '
            'before playback. Verification against the original audio is pending.</p>'
            f'<ul>{"".join(rows)}</ul>{comparison}</details>')


def transcript_coverage_section(root, total):
    path = root / "evidence-coverage.json"
    if not path.is_file():
        return ""
    coverage = json.loads(path.read_bytes())["coverage"]["transcript"]
    count = coverage["verified"]
    cases = json.loads((root / "replay-cases.json").read_bytes())
    names = {}
    missing = []
    coverage_by_issuer = {}
    for case in cases:
        report = json.loads((root / case["replay"]).read_bytes())[-1]
        ticker = report["ticker"]
        name = escape(f'{ticker} {report["quarter"]}')
        names[case["case"]] = name
        roles = coverage["cases"].get(case["case"], [])
        tally = coverage_by_issuer.setdefault(ticker, Counter())
        tally["total"] += 1
        tally.update(roles)
        if not roles:
            link = escape(Path(case["replay"]).with_name("market.html").as_posix())
            missing.append(f'<li><a href="{link}">{name}</a></li>')
    rows = []
    cases_by_role = {"current_call": set(), "call_qa": set(), "prior_call": set()}
    if count:
        labels = {"current_call": "Current call or prepared remarks", "prior_call": "Prior call",
                  "call_qa": "Questions and answers"}
        receipts = json.loads((root / "transcript-receipts.json").read_bytes())
        for row in sorted(receipts.values(), key=lambda row: (row["case"], row["source_key"])):
            receipt = row["receipt"]
            url = receipt["page_url"]
            parts = urlsplit(url)
            if parts.scheme != "https" or not parts.hostname:
                raise ValueError("Transcript receipt requires a public HTTPS page link")
            role = row["source_key"]
            cases_by_role[role].add(row["case"])
            label = labels[role]
            if role == "current_call" and parts.path.lower().endswith("-prepared-remarks.pdf"):
                label = "Prepared remarks"
            date_note = ""
            if row.get("timing", {}).get("basis") == "first_verified":
                date_note = f' (PDF first verified {escape(receipt["available_at"][:10])})'
            rows.append(f'<li>{names[row["case"]]} &middot; <a href="{escape(url)}">'
                        f'{label}, page {int(receipt["page"])}</a>{date_note}</li>')
    listing = "<ul>" + "".join(rows) + "</ul>" if rows else ""
    issuer_rows = "".join(f'<tr><th scope="row">{escape(ticker)}</th><td>{tally["total"]}</td>'
                          f'<td>{tally["current_call"]}</td><td>{tally["call_qa"]}</td><td>{tally["prior_call"]}</td></tr>'
                          for ticker, tally in sorted(coverage_by_issuer.items()))
    issuer_table = ('<table><caption>Verified call evidence by issuer</caption><thead><tr>'
                    '<th scope="col">Issuer</th><th scope="col">Cases</th><th scope="col">Current call</th>'
                    '<th scope="col">Q&amp;A</th><th scope="col">Prior call</th></tr></thead>'
                    f'<tbody>{issuer_rows}</tbody></table>')
    unavailable = (f'<details><summary>Cases awaiting publisher evidence ({len(missing)})</summary>'
                   f'<ul>{"".join(missing)}</ul></details>') if missing else ""
    return (f"<h2>Publisher call evidence</h2><p>Verified pages for {count} of {total} cases. "
            '<a href="evidence-coverage.json">Open coverage for every case</a>.</p>'
            f'<ul><li>Current call or prepared remarks: {len(cases_by_role["current_call"])} of {total}</li>'
            f'<li>Questions and answers: {len(cases_by_role["call_qa"])} of {total}</li>'
            f'<li>Prior call: {len(cases_by_role["prior_call"])} of {total}</li></ul>'
            '<p>Counts refer to verified excerpts. A webcast or a prepared-remarks PDF alone '
            'provides no verified Q&amp;A excerpt.</p>' + issuer_table + unavailable + listing)


def study_score_section(study):
    labels = {"baseline": "Issuer history", "conditional": "Issuer history by EPS outcome",
              "pooled_baseline": "Comparable issuers"}
    stock = study.get("stock_return_comparison", {})
    pooled = study.get("pooled_comparison", {})
    groups = (
        ("Stock return (%)", stock.get("paired_folds", 0), stock.get("scores", {})),
        ("Benchmark-relative return (pp)", study["paired_folds"], study.get("scores", {})),
        ("Stock return with peer baseline (%)", stock.get("pooled_paired_folds", 0), stock.get("pooled_scores", {})),
        ("Relative return with peer baseline (pp)", pooled.get("paired_folds", 0), pooled.get("scores", {})),
    )
    rows = []
    for label, count, scores in groups:
        for method, score in scores.items():
            if count:
                hits = int(score["interval_hits"])
                width = float(score["mean_width_pp"])
                interval_score = float(score["mean_interval_score_pp"])
                rows.append(f'<tr><th scope="row">{label}<br>{labels[method]}</th>'
                            f'<td>{hits} of {int(count)} ({100 * hits / count:.1f}%)</td>'
                            f'<td>{width:.2f}</td><td>{interval_score:.2f}</td></tr>')
    if not rows:
        return ""
    from nightdesk.return_study import matched_intervals, paired_score_sensitivity, score_folds

    stats = []
    omission_rows = []
    issuer_omission_rows = []
    weighted_rows = []
    reference_omission_rows = []
    method_labels = {"issuer-non-gaap-guidance-midpoint": "Issuer guidance midpoint",
                     "newsquawk-reported-consensus": "Newsquawk consensus",
                     "zacks-reported-consensus": "Zacks consensus"}
    folds = study["folds"]
    methods = {fold["study_cohort"]["estimate_method"] for fold in folds}
    for stock_flag, label in ((True, "stock"), (False, "benchmark-relative")):
        paired = [(fold["ticker"], pair) for fold in study["folds"]
                  if (pair := matched_intervals(fold, stock=stock_flag)) is not None]
        pairs = [pair for _, pair in paired]
        if len(methods) > 1:
            for method in sorted(methods):
                retained = [fold for fold in folds if fold["study_cohort"]["estimate_method"] != method]
                scored = [fold for fold in retained if matched_intervals(fold, stock=stock_flag) is not None]
                delta_label = "Unavailable"
                if scored:
                    scores = score_folds(scored, ("baseline", "conditional"), stock=stock_flag)
                    delta = (Decimal(scores["conditional"]["mean_interval_score_pp"])
                             - Decimal(scores["baseline"]["mean_interval_score_pp"]))
                    delta_label = f"{delta:+.2f}"
                name = escape(method_labels.get(method, method))
                reference_omission_rows.append(f'<tr><th scope="row">{label.capitalize()} · {name}</th>'
                                               f'<td>{len(retained)}</td><td>{len(scored)}</td>'
                                               f'<td>{delta_label}</td></tr>')
        issuers = Counter(issuer for issuer, _ in paired)
        if pairs:
            issuer_counts = ", ".join(f"{escape(issuer)} ({count})" for issuer, count in sorted(issuers.items()))
            stats.append(f"Scored {label} events by issuer are {issuer_counts}")
            if len(issuers) == 1:
                stats.append(f"Removing that issuer leaves zero scored {label} events")
            different = sum(baseline != conditional for _, baseline, conditional in pairs)
            stats.append(f"{different} of {len(pairs)} matched {label} intervals differ")
        if len(pairs) > 1:
            hits = [low <= actual <= high for actual, _, (low, high) in pairs]
            count = len(hits)
            total = sum(hits)
            low = 100 * (total - max(hits)) / (count - 1)
            high = 100 * (total - min(hits)) / (count - 1)
            stats.append(f"Removing one scored event at a time gives {low:.1f}% to {high:.1f}% "
                         f"observed coverage for the conditional {label} range")
        metric = "stock" if stock_flag else "benchmark_relative"
        weighted = study.get("issuer_weighted_comparison", {}).get(metric, {})
        if weighted.get("issuers"):
            for name, scores in [*weighted["issuers"].items(), ("Equal issuer weight", weighted)]:
                baseline = Decimal(scores["baseline"])
                conditional = Decimal(scores["conditional"])
                weighted_rows.append(
                    f'<tr><th scope="row">{label.capitalize()} · {escape(name)}</th>'
                    f'<td>{baseline:.2f}</td><td>{conditional:.2f}</td>'
                    f'<td>{conditional - baseline:+.2f}</td></tr>'
                )
        for omit_issuer, unit in ((False, "one event"), (True, "one issuer")):
            sensitivity = paired_score_sensitivity(study["folds"], stock=stock_flag, omit_issuer=omit_issuer)
            if sensitivity:
                omission_rows.append(
                    f'<tr><th scope="row">{label.capitalize()} · {unit}</th>'
                    f'<td>{sensitivity["baseline_lower"]}</td><td>{sensitivity["conditional_lower"]}</td>'
                    f'<td>{sensitivity["tied"]}</td><td>{sensitivity["minimum_delta"]:+.2f} to '
                    f'{sensitivity["maximum_delta"]:+.2f}</td></tr>'
                )
                if omit_issuer:
                    for issuer, row in sorted(sensitivity["remaining"].items()):
                        issuer_omission_rows.append(
                            f'<tr><th scope="row">{label.capitalize()} · {escape(issuer)}</th>'
                            f'<td>{row["events"]}</td><td>{row["delta"]:+.2f}</td></tr>'
                        )
    distinction = ""
    if stats:
        distinction = "<p>" + ". ".join(stats) + ".</p>"
    omissions = ""
    if omission_rows:
        omissions = f"""<table><caption>Interval scores after removing events or an issuer</caption><thead>
<tr><th scope="col">Return</th><th scope="col">Issuer history lower</th>
<th scope="col">Conditional lower</th><th scope="col">Tied</th><th scope="col">Conditional minus issuer</th></tr>
</thead><tbody>{"".join(omission_rows)}</tbody></table>
<p>Counts show how often each method had a lower mean score. The last column gives the range of score differences.</p>"""
    if issuer_omission_rows:
        omissions += f"""<details><summary>Results after dropping each scored issuer</summary>
<table><caption>Score difference after dropping each issuer's evaluated events</caption><thead>
<tr><th scope="col">Return and excluded issuer</th><th scope="col">Events remaining</th>
<th scope="col">Conditional minus issuer history</th></tr>
</thead><tbody>{"".join(issuer_omission_rows)}</tbody></table>
<p>Negative values favor the conditional range. The original fitted ranges are reused in every row.</p></details>"""
    if reference_omission_rows:
        omissions += f"""<details><summary>Results after dropping each EPS reference method</summary>
<table><caption>Score difference among events from the remaining reference methods</caption><thead>
<tr><th scope="col">Return and excluded method</th><th scope="col">Eligible events remaining</th>
<th scope="col">Matched events scored</th><th scope="col">Conditional minus issuer history</th></tr>
</thead><tbody>{"".join(reference_omission_rows)}</tbody></table>
<p>Negative values favor the conditional range. Each range fits earlier events from the same reference method.
Dropping one method can change which issuers are represented in the scored comparison.</p></details>"""
    weighted_table = ""
    if weighted_rows:
        weighted_table = f"""<table><caption>Interval scores by issuer and with equal issuer weight</caption><thead>
<tr><th scope="col">Return and issuer</th><th scope="col">Issuer history</th>
<th scope="col">Conditional</th><th scope="col">Conditional minus issuer history</th></tr>
</thead><tbody>{"".join(weighted_rows)}</tbody></table>
<p>Each issuer contributes its mean score on matched events. The equal-weight row gives each scored issuer
the same weight. These scores describe the evaluated issuers and quarters.</p>"""
    eligible = int(study["eligible_cases"])
    nominal = int(study["nominal_interval_pct"])
    availability_rows = []
    for label, key, observed_key, matched, peer_matched in (
        ("Stock return", "stock_range_pct", "observed_stock_return_pct",
         stock.get("paired_folds", 0), stock.get("pooled_paired_folds", 0)),
        ("Benchmark-relative return", "range_pp", "observed_return_pp",
         study["paired_folds"], pooled.get("paired_folds", 0)),
    ):
        observed = [fold for fold in study["folds"] if fold.get(observed_key) is not None]
        counts = (
            len(observed),
            sum(fold["baseline"][key] is not None for fold in observed),
            sum(fold["scenarios"][fold["realized_scenario"]][key] is not None for fold in observed),
            sum(fold["pooled_baseline"][key] is not None for fold in observed),
            matched, peer_matched,
        )
        cells = "".join(f"<td>{int(count)}</td>" for count in counts)
        availability_rows.append(f'<tr><th scope="row">{label}</th>{cells}</tr>')
    peer_note = "" if pooled.get("paired_folds", 0) or stock.get("pooled_paired_folds", 0) else (
        "<p>No event had comparable-issuer and both issuer-history intervals for a paired score.</p>"
    )
    return f"""<p>{eligible} eligible events. Each comparison scores only events with an interval from every method shown.
This tests returns conditional on the EPS outcome, which becomes known at the release.
The study constructs each candidate range using only earlier events and scores the realized EPS category.</p>
<table><caption>Events available for scoring by method</caption><thead><tr>
<th scope="col">Return</th><th scope="col">Return observed</th><th scope="col">Issuer history</th>
<th scope="col">Issuer by EPS outcome</th><th scope="col">Comparable issuers</th>
<th scope="col">Both issuer methods</th><th scope="col">All three methods</th>
</tr></thead><tbody>{"".join(availability_rows)}</tbody></table>
<p>Each method column counts events with an observed return and a fitted range. The final two columns
show intersections, which determine the samples used for the scores below.</p>
<table><caption>Walk-forward scores for central {nominal}% historical intervals</caption><thead>
<tr><th scope="col">Return and method</th><th scope="col">Observed coverage</th><th scope="col">Mean width</th>
<th scope="col">Mean interval score</th></tr></thead><tbody>{"".join(rows)}</tbody></table>
<p>The interval score penalizes wide intervals and misses. Lower is better within the same comparison.
The central {nominal}% describes the historical percentile bounds. The observed coverage column measures hits on later scored events. With few scored events, it gives limited evidence about future coverage.
The omission checks keep the original fitted ranges and measure dependence on individual events and issuers.</p>{distinction}{weighted_table}{omissions}{peer_note}"""


def event_return_precision(value, bounds):
    """Use extra decimals when rounding would hide a scored boundary crossing."""
    precision = 2
    while any(
        (value < low and round(value, precision) == round(low, precision))
        or (value > high and round(value, precision) == round(high, precision))
        for low, high in bounds
    ):
        precision += 1
    return precision


def study_event_section(root, study):
    from nightdesk.return_study import matched_intervals, peer_issuer_sensitivity

    if not study.get("paired_folds") and not study.get("stock_return_comparison", {}).get("paired_folds"):
        return ""
    index = json.loads((root / "replay-cases.json").read_bytes())
    paths = {row["input_sha256"]: Path(row["replay"]).with_name("market.html").as_posix() for row in index}
    historical_folds = {fold["input_sha256"]: fold for fold in study["folds"]}
    rows, peer_rows = [], []
    for fold in study["folds"]:
        training = ""
        items = []
        for digest in fold.get("training_inputs", []):
            sample = historical_folds[digest]
            source = escape(paths[digest])
            name = escape(f'{sample["ticker"]} {sample["quarter"]}')
            model = ("Both ranges" if sample["realized_scenario"] == fold["realized_scenario"]
                     else "Issuer history")
            items.append(f'<li><a href="{source}">{name}</a> · {model}</li>')
        if items:
            cutoff = escape(fold["cutoff"])
            training = ('<details><summary>Prior events used</summary>'
                        f'<p>Cutoff <time datetime="{cutoff}">{cutoff}</time></p>'
                        f'<ul>{"".join(items)}</ul></details>')
        peer_training = ""
        for label, stock in (("Stock (%)", True), ("Relative (pp)", False)):
            pair = matched_intervals(fold, stock=stock)
            if pair is None:
                continue
            value, baseline, conditional = pair
            intervals = []
            precision = event_return_precision(value, (baseline, conditional))
            for low, high in (baseline, conditional):
                status = "Inside" if low <= value <= high else "Outside"
                intervals.append(f'<td>{low:+.{precision}f} to {high:+.{precision}f}<br>{status}</td>')
            title = escape(f'{fold["ticker"]} {fold["quarter"]}')
            target = escape(paths[fold["input_sha256"]])
            rows.append(f'<tr><th scope="row"><a href="{target}">{title}</a><br>{label}</th>'
                        f'<td>{value:+.{precision}f}</td>{"".join(intervals)}</tr>')
            if training:
                rows.append(f'<tr><td colspan="4">{training}</td></tr>')
                training = ""
            pooled = fold["pooled_baseline"]
            range_key = "stock_range_pct" if stock else "range_pp"
            if pooled[range_key] is not None:
                low, high = map(Decimal, pooled[range_key])
                precision = event_return_precision(value, ((low, high),))
                status = "Inside peer range" if low <= value <= high else "Outside peer range"
                peer_rows.append(
                    f'<tr><th scope="row"><a href="{target}">{title}</a><br>{label}</th>'
                    f'<td>{value:+.{precision}f}</td>'
                    f'<td>{low:+.{precision}f} to {high:+.{precision}f}<br>{status}</td></tr>'
                )
                if not peer_training:
                    peer_items = []
                    issuer_counts = Counter()
                    for digest in fold["pooled_training_inputs"]:
                        sample = historical_folds[digest]
                        issuer_counts[sample["ticker"]] += 1
                        source = escape(paths[digest])
                        name = escape(f'{sample["ticker"]} {sample["quarter"]}')
                        peer_items.append(f'<li><a href="{source}">{name}</a></li>')
                    issuers = ", ".join(f"{escape(issuer)} ({count})" for issuer, count in sorted(issuer_counts.items()))
                    cutoff = escape(fold["cutoff"])
                    peer_training = (f'<details><summary>Peer events used ({len(peer_items)})</summary>'
                                     f'<p>{issuers}. Cutoff <time datetime="{cutoff}">{cutoff}</time>.</p>'
                                     f'<ul>{"".join(peer_items)}</ul></details>')
        if peer_training:
            sensitivity_rows = []
            for outcome in peer_issuer_sensitivity(fold, historical_folds):
                range_cells = []
                for key in ("stock_range_pct", "range_pp"):
                    bounds = outcome[key]
                    limits = "Unavailable"
                    if bounds:
                        low, high = map(Decimal, bounds)
                        limits = f"{low:+.2f} to {high:+.2f}"
                    range_cells.append(f"<td>{limits}</td>")
                issuer = escape(outcome["excluded_issuer"])
                count = len(outcome["issuers"])
                remaining = ", ".join(map(escape, outcome["issuers"])) or "None"
                sensitivity_rows.append(
                    f'<tr><th scope="row">{issuer}</th><td>{count} · {remaining}</td>'
                    f'<td>{int(outcome["stock_n"])} stock, {int(outcome["n"])} relative</td>'
                    + "".join(range_cells) + "</tr>"
                )
            minimum_issuers = int(study["pooled_comparison"]["minimum_peer_issuers"])
            minimum_history = int(study["minimum_comparables"])
            sensitivity_table = f"""<details><summary>Re-fit after removing one peer issuer</summary>
<p>Each re-fit requires {minimum_history} prior events and {minimum_issuers} issuers per return measure.</p>
<table><caption>Peer ranges after removing one issuer</caption>
<thead><tr><th scope="col">Removed</th><th scope="col">Remaining issuers</th><th scope="col">Remaining events</th>
<th scope="col">Stock (%)</th><th scope="col">Relative (pp)</th></tr></thead>
<tbody>{"".join(sensitivity_rows)}</tbody></table></details>"""
            peer_rows.append(f'<tr><td colspan="3">{peer_training}{sensitivity_table}</td></tr>')
    peer_table = ""
    if peer_rows:
        peer_table = f"""<table><caption>Observed returns and the comparable-issuer range</caption>
<thead><tr><th scope="col">Event and return</th><th scope="col">Observed</th>
<th scope="col">Comparable issuers</th></tr></thead>
<tbody>{"".join(peer_rows)}</tbody></table>
<p>Each peer event uses the same benchmark, EPS methodology and market-window rules.
Its release and closing prices were known before the target cutoff.</p>"""
    return f"""<table><caption>Observed returns in the matched walk-forward comparisons</caption>
<thead><tr><th scope="col">Event and return</th><th scope="col">Observed</th>
<th scope="col">Issuer history</th><th scope="col">History by EPS outcome</th></tr></thead>
<tbody>{"".join(rows)}</tbody></table>
{peer_table}
<p>Coverage uses full-precision returns and bounds. Values here are rounded for display.</p>"""


def eps_market_events_csv(study, market_pages, replays, *, version=3):
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    columns = (
        "ticker", "fiscal_quarter", "cutoff", "before_close_at", "after_close_at", "eps_reference_method", "eps_basis",
        "reference_eps_usd_per_share", "reported_eps_usd_per_share", "eps_surprise_usd_per_share",
        "eps_surprise_pct", "eps_outcome", "stock_return_pct", "benchmark", "benchmark_relative_return_pp",
        "input_sha256", "market_replay",
    )
    close_keys = ("before_close", "after_close", "benchmark_before_close", "benchmark_after_close")
    if version >= 2:
        columns += ("stock_before_close_usd", "stock_after_close_usd",
                    "benchmark_before_close_points", "benchmark_after_close_points",
                    "stock_split_factor", "benchmark_return_pct")
    source_prefixes = ("eps_reference", "reported_eps", "stock_before_close", "stock_after_close",
                       "benchmark_before_close", "benchmark_after_close")
    if version >= 3:
        columns += ("eps_reference_available_at", "reported_eps_available_at")
        columns += tuple(f"{prefix}_source_{field}" for prefix in source_prefixes for field in ("url", "locator"))
    writer.writerow(columns)
    for fold in study["folds"]:
        digest = fold["input_sha256"]
        replay = replays[digest]
        observations = replay["observations"]
        reference = observations.get("study_eps_reference") or observations["adjusted_eps_reference"]
        reported = observations["adjusted_eps"]
        base = Decimal(reference["value"])
        difference = Decimal(reported["value"]) - base
        percent = difference * 100 / base if base > 0 else ""
        row = (
            fold["ticker"], fold["quarter"], fold["cutoff"],
            observations["before_close"]["available"], observations["after_close"]["available"],
            fold["study_cohort"]["estimate_method"],
            reference["basis"], reference["value"], reported["value"], str(difference), str(percent),
            fold["realized_scenario"], fold["observed_stock_return_pct"], fold["benchmark"],
            fold["observed_return_pp"], digest, market_pages[digest],
        )
        if version >= 2:
            closes = tuple(observations[key]["value"] for key in close_keys)
            before_index, after_index = map(Decimal, closes[2:])
            benchmark_return = (after_index / before_index - 1) * 100
            split_factor = (replay.get("market_window") or {}).get("split_factor", "1")
            row += (*closes, split_factor, str(benchmark_return))
        if version >= 3:
            source_rows = (reference, reported, *(observations[key] for key in close_keys))
            row += (reference["available"], reported["available"])
            row += tuple(source[field] for source in source_rows for field in ("url", "locator"))
        writer.writerow(row)
    return out.getvalue().encode("utf-8")


def study_regime_section(study, market_pages, replay_observations):
    from nightdesk.return_study import direction_counts, matched_intervals, score_folds

    folds = study.get("folds")
    if not folds:
        return ""
    threshold = study.get("surprise_threshold_pct")
    regimes = (("beat", "Above EPS reference"), ("meet_or_miss", "At or below EPS reference"))
    if threshold is not None:
        label = escape(str(threshold))
        regimes = (("at_least_threshold", f"At least +{label}%"), ("below_threshold", f"Below +{label}%"))
    def direction_row(heading, events, key, *, magnitude=False):
        values = [Decimal(fold[key]) for fold in events if fold[key] is not None]
        counts = direction_counts(values)
        distribution = ""
        if magnitude:
            distribution = ("<td>Unavailable</td><td>Unavailable</td>" if not values else
                            f"<td>{median(values):+.2f}</td><td>{min(values):+.2f} to {max(values):+.2f}</td>")
        return (f'<tr>{heading}<td>{len(values)}</td><td>{counts["up"]}</td>'
                f'<td>{counts["flat"]}</td><td>{counts["down"]}</td>{distribution}</tr>')

    methods = {
        "issuer-non-gaap-guidance-midpoint": "Issuer guidance midpoint",
        "newsquawk-reported-consensus": "Newsquawk consensus",
        "zacks-reported-consensus": "Zacks consensus",
    }
    rows = []
    direction_rows = []
    method_rows = []
    issuer_rows = []
    event_details = []
    for regime, label in regimes:
        events = [fold for fold in folds if fold["realized_scenario"] == regime]
        by_method = {}
        by_issuer = {}
        for fold in events:
            method = fold.get("study_cohort", {}).get("estimate_method", "Unspecified")
            by_method.setdefault(method, []).append(fold)
            by_issuer.setdefault(fold['ticker'], []).append(fold)
        for stock, unit in ((True, "Stock (%)"), (False, "Relative (pp)")):
            key = "observed_stock_return_pct" if stock else "observed_return_pp"
            heading = f'<th scope="row">{label}<br>{unit}</th>'
            direction_rows.append(direction_row(heading, events, key, magnitude=True))
            for method, subset in sorted(by_method.items()):
                method_label = escape(methods.get(method, method))
                method_heading = f'<th scope="row">{method_label}<br>{label} · {unit}</th>'
                method_rows.append(direction_row(method_heading, subset, key))
            for issuer, subset in sorted(by_issuer.items()):
                issuer_heading = f'<th scope="row">{escape(issuer)}<br>{label} · {unit}</th>'
                issuer_rows.append(direction_row(issuer_heading, subset, key))
            paired = [fold for fold in events if matched_intervals(fold, stock=stock) is not None]
            scores = score_folds(paired, ("baseline", "conditional"), stock=stock)
            cells = "".join(
                f'<td>{float(scores[method]["mean_interval_score_pp"]):.2f}</td>' if paired else "<td>Unavailable</td>"
                for method in ("baseline", "conditional")
            )
            rows.append(f'<tr>{heading}<td>{len(paired)} of {len(events)}</td>{cells}</tr>')
        if events and market_pages:
            event_rows = []
            nonbeat_outcomes = {"Matched EPS reference": [], "Below EPS reference": []}
            for fold in events:
                target = escape(market_pages[fold["input_sha256"]])
                event_title = escape(f'{fold["ticker"]} {fold["quarter"]}')
                method = fold.get("study_cohort", {}).get("estimate_method", "Unspecified")
                method_label = escape(methods.get(method, method))
                observations = replay_observations[fold["input_sha256"]]
                reference_key = "study_eps_reference" if "study_eps_reference" in observations else "adjusted_eps_reference"
                reference_value = Decimal(observations[reference_key]["value"])
                reported_value = Decimal(observations["adjusted_eps"]["value"])
                reference = escape(observations[reference_key]["value"])
                reported = escape(observations["adjusted_eps"]["value"])
                difference = reported_value - reference_value
                surprise = f'{difference:+f} USD/share'
                if regime == "meet_or_miss":
                    outcome = "Matched EPS reference" if difference == 0 else "Below EPS reference"
                    nonbeat_outcomes[outcome].append(fold)
                if reference_value > 0:
                    surprise += f' ({difference * 100 / reference_value:+.2f}%)'
                if regime == "meet_or_miss":
                    surprise += f' · {outcome}'
                eps = (f'{method_label}<br><a href="{target}#obs-{reference_key}" '
                       f'aria-label="Reference EPS {reference} US dollars per share">{reference}</a> to '
                       f'<a href="{target}#obs-adjusted_eps" '
                       f'aria-label="Reported EPS {reported} US dollars per share">{reported}</a>')
                equity = fold["observed_stock_return_pct"]
                stock = f"{Decimal(equity):+.2f}%" if equity is not None else "Unavailable"
                relative = Decimal(fold["observed_return_pp"])
                event_rows.append(
                    f'<tr><th scope="row"><a href="{target}">{event_title}</a></th>'
                    f'<td>{eps}<br>Surprise {surprise}</td><td>{stock}</td><td>{relative:+.2f} pp</td></tr>'
                )
            outcome_table = ""
            if regime == "meet_or_miss":
                outcome_rows = []
                for outcome, subset in nonbeat_outcomes.items():
                    for unit, key in (("Stock (%)", "observed_stock_return_pct"), ("Relative (pp)", "observed_return_pp")):
                        outcome_rows.append(direction_row(f'<th scope="row">{outcome} · {unit}</th>', subset, key))
                outcome_table = f'''<p>The interval study uses one group for both outcomes.
This breakdown shows each separately.</p>
<table><caption>Observed moves after matching or missing the EPS reference</caption><thead>
<tr><th scope="col">EPS outcome and return</th><th scope="col">Events with a return</th>
<th scope="col">Up</th><th scope="col">Flat</th><th scope="col">Down</th></tr>
</thead><tbody>{"".join(outcome_rows)}</tbody></table>'''
            event_details.append(
                f'<details><summary>Review events · {label} ({len(events)})</summary>'
                f'<p>The EPS surprise is reported EPS minus the reference. Percentage surprises use positive references.</p>'
                f'{outcome_table}'
                f'<table><caption>Market closes for events · {label}</caption><thead>'
                '<tr><th scope="col">Event</th><th scope="col">Reference to reported EPS (USD/share)</th>'
                '<th scope="col">Stock</th><th scope="col">Relative</th></tr></thead>'
                f'<tbody>{"".join(event_rows)}</tbody></table></details>'
            )
    return f"""<table><caption>Observed market direction by EPS outcome</caption><thead>
<tr><th scope="col">EPS outcome and return</th><th scope="col">Events with a return</th>
<th scope="col">Up</th><th scope="col">Flat</th><th scope="col">Down</th>
<th scope="col">Median</th><th scope="col">Observed min to max</th></tr>
</thead><tbody>{"".join(direction_rows)}</tbody></table>
<p>Counts use the sign of the full-precision return. Relative means the stock return minus the benchmark return
over the same window. EPS references include dated consensus estimates and issuer guidance.
The median and extremes describe the observed cases across issuers, in the units shown.</p>
{"".join(event_details)}
<details><summary>Observed moves by type of EPS reference</summary>
<table><caption>Observed market direction by EPS reference method</caption><thead>
<tr><th scope="col">Reference, EPS outcome and return</th><th scope="col">Events with a return</th>
<th scope="col">Up</th><th scope="col">Flat</th><th scope="col">Down</th></tr>
</thead><tbody>{"".join(method_rows)}</tbody></table></details>
<details><summary>Observed moves by issuer</summary>
<table><caption>Observed market direction by issuer and EPS outcome</caption><thead>
<tr><th scope="col">Issuer, EPS outcome and return</th><th scope="col">Events with a return</th>
<th scope="col">Up</th><th scope="col">Flat</th><th scope="col">Down</th></tr>
</thead><tbody>{"".join(issuer_rows)}</tbody></table>
<p>An issuer appears for an EPS outcome when it has at least one eligible event in that group.</p></details>
<details><summary>Walk-forward scores by EPS outcome</summary>
<table><caption>Mean interval scores on events with both ranges available</caption><thead>
<tr><th scope="col">EPS outcome and return</th><th scope="col">Scored events</th>
<th scope="col">Issuer history</th><th scope="col">History by EPS outcome</th></tr>
</thead><tbody>{"".join(rows)}</tbody></table></details>"""


def study_issuer_section(study):
    from collections import Counter
    from nightdesk.return_study import matched_intervals

    folds = study.get("folds", [])
    eligible = Counter(fold["ticker"] for fold in folds)
    if not eligible:
        return ""
    stock = Counter(fold["ticker"] for fold in folds if matched_intervals(fold, stock=True) is not None)
    relative = Counter(fold["ticker"] for fold in folds if matched_intervals(fold) is not None)
    rows = "".join(
        f'<tr><th scope="row">{escape(issuer)}</th><td>{count}</td>'
        f'<td>{stock[issuer]}</td><td>{relative[issuer]}</td></tr>'
        for issuer, count in sorted(eligible.items())
    )
    return f"""<h3>Which issuers contribute to the scores?</h3>
<p>Eligible events have the EPS reference and market data required by the study. A paired score also requires both ranges.
Repeated quarters from one issuer share an issuer history, so a concentrated sample gives limited evidence across issuers.</p>
<table><caption>Eligible and paired events by issuer</caption><thead>
<tr><th scope="col">Issuer</th><th scope="col">Eligible</th><th scope="col">Paired stock</th>
<th scope="col">Paired relative</th></tr></thead><tbody>{rows}</tbody></table>"""


def study_availability_section(root, study):
    from nightdesk.return_study import matched_intervals

    folds = study.get("folds", [])
    excluded = study.get("excluded_input_cases", [])
    if not folds and not excluded:
        return ""
    index = json.loads((root / "replay-cases.json").read_bytes())
    paths = {row["input_sha256"]: Path(row["replay"]).with_name("market.html").as_posix() for row in index}

    historical_folds = {fold["input_sha256"]: fold for fold in folds}

    def event_title(row):
        target = escape(paths[row["input_sha256"]])
        title = escape(f'{row["ticker"]} {row["quarter"]}')
        return f'<th scope="row"><a href="{target}">{title}</a></th>'

    def availability(fold, stock):
        measure = "observed_stock_return_pct" if stock else "observed_return_pp"
        observed = fold[measure]
        if observed is None:
            return "Outcome unavailable"
        unit = "%" if stock else " pp"
        outcome = f"Observed {Decimal(observed):+.2f}{unit}"
        if matched_intervals(fold, stock=stock) is not None:
            return f"{outcome}<br>Scored"
        range_key, count_key = ("stock_range_pct", "stock_n") if stock else ("range_pp", "n")
        conditional = fold["scenarios"][fold["realized_scenario"]]
        missing = [(label, int(model[count_key])) for label, model in
                   (("issuer history", fold["baseline"]), ("history by EPS outcome", conditional))
                   if model[range_key] is None]
        counts = ", ".join(f"{label}: {count} prior" for label, count in missing)
        return f"{outcome}<br>Range unavailable ({counts})"

    candidate_labels = {
        "outcome_unknown_at_cutoff": "Outcome unavailable at cutoff",
        "different_benchmark": "Different benchmark",
        "different_eps_adjustment_policy": "Different EPS adjustment policy",
        "different_comparability_metadata": "Other comparability differences",
    }

    def evidence(fold):
        cutoff = escape(fold["cutoff"])
        counts = fold.get("excluded_candidate_counts", {})
        reasons = [
            f"<li>{label}: {int(counts[key])}</li>"
            for key, label in candidate_labels.items() if counts.get(key)
        ]
        samples = []
        for digest in fold.get("training_inputs", []):
            sample = historical_folds[digest]
            title = escape(f'{sample["ticker"]} {sample["quarter"]}')
            label = "EPS beat" if sample["realized_scenario"] == "beat" else "EPS met or missed"
            samples.append(f'<li><a href="{escape(paths[digest])}">{title}</a> · {label}</li>')
        history = (f'<p>Comparable issuer history</p><ul>{"".join(samples)}</ul>' if samples
                   else "<p>Zero comparable prior events from this issuer.</p>")
        exclusions = (f'<p>Excluded candidates across the study universe</p><ul>{"".join(reasons)}</ul>'
                      if reasons else "")
        return (f'<details><summary>Evidence at cutoff</summary>'
                f'<p><time datetime="{cutoff}">{cutoff}</time></p>{history}{exclusions}</details>')

    rows = []
    for fold in folds:
        stock, relative = availability(fold, True), availability(fold, False)
        if not all(matched_intervals(fold, stock=measure) is not None for measure in (True, False)):
            rows.append(f'<tr>{event_title(fold)}<td>{stock}</td><td>{relative}</td><td>{evidence(fold)}</td></tr>')
    for item in excluded:
        detail = escape("; ".join(INPUT_EXCLUSION_LABELS.get(reason, reason) for reason in item["reasons"]))
        rows.append(f'<tr>{event_title(item)}<td colspan="3">Excluded at input: {detail}</td></tr>')
    if not rows:
        return ""
    minimum = int(study["minimum_comparables"])
    return f"""<details><summary>Events without both paired scores ({len(rows)})</summary>
<p>Each issuer-history range requires {minimum} comparable prior outcomes. Prior counts are evaluated at that event's cutoff. Observed returns are shown when available.</p>
<table><caption>Reasons an event has no paired score</caption><thead>
<tr><th scope="col">Event</th><th scope="col">Stock return</th><th scope="col">Benchmark-relative return</th><th scope="col">Prior evidence</th></tr>
</thead><tbody>{"".join(rows)}</tbody></table></details>"""


def threshold_study_section(root):
    path = root / "return-threshold-study.json"
    if not path.is_file():
        return ""
    study = json.loads(path.read_bytes())
    rows = []
    for comparison in study["comparisons"]:
        threshold = int(comparison["threshold_pct"])
        for key, label in (("at_least_threshold", "At or above"), ("below_threshold", "Below")):
            row = comparison["regimes"][key]
            rows.append(f'<tr><th scope="row">{label} +{threshold}%</th><td>{int(row["events"])}</td>'
                        f'<td>{int(row["paired_stock"])}</td><td>{int(row["paired_relative"])}</td></tr>')
    scores_section = ""
    if common := study.get("common_scored_events"):
        score_rows = []
        for comparison in study["comparisons"]:
            threshold = int(comparison["threshold_pct"])
            for metric, label in (("stock", "Stock return (%)"), ("benchmark_relative", "Relative return (pp)")):
                result = comparison["matched_scores"][metric]
                events = result["events"]
                event_labels = ", ".join(escape(f'{row["ticker"]} {row["quarter"]}') for row in events)
                score_cells = "<td>Unavailable</td><td>Unavailable</td>"
                if events:
                    baseline, conditional = (Decimal(result["scores"][model]["mean_interval_score_pp"])
                                             for model in ("baseline", "conditional"))
                    score_cells = f"<td>{baseline:.2f}</td><td>{conditional:.2f}</td>"
                score_rows.append(f'<tr><th scope="row">+{threshold}% · {label}</th>'
                                  f'<td>{len(events)}{f"<br>{event_labels}" if events else ""}</td>{score_cells}</tr>')
        scores_section = f"""<table><caption>Interval scores against issuer history at each threshold</caption>
<thead><tr><th scope="col">Threshold and return</th><th scope="col">Scored events</th>
<th scope="col">Issuer history</th><th scope="col">Conditional range</th></tr></thead>
<tbody>{"".join(score_rows)}</tbody></table>
<p>Lower scores are better on matched events. Across all three thresholds, {int(common["stock"])} stock events
and {int(common["benchmark_relative"])} relative events have both intervals. Comparing thresholds requires a common set.</p>"""
    return f"""<h3>Percentage thresholds</h3>
<p>Each row counts the historical events in that EPS category and how many had both intervals available.
Percentage thresholds exclude zero and negative EPS references.</p>
<table><caption>Walk-forward coverage by EPS surprise threshold</caption><thead>
<tr><th scope="col">EPS outcome</th><th scope="col">Events</th><th scope="col">Paired stock</th>
<th scope="col">Paired relative</th></tr></thead><tbody>{"".join(rows)}</tbody></table>
{scores_section}
<p><a href="return-threshold-study.json">Open threshold coverage data</a></p>"""


def workflow_provenance():
    run_id = os.environ.get("GITHUB_RUN_ID")
    repo = os.environ.get("GITHUB_REPOSITORY")
    return {
        "repository": repo,
        "tested_commit": os.environ.get("GITHUB_SHA"),
        "pull_request_head": os.environ.get("NIGHTDESK_PR_HEAD"),
        "run": f"https://github.com/{repo}/actions/runs/{run_id}" if repo and run_id else None,
    }


def review_workflow_links(workflow):
    repo = workflow.get("repository") or ""
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repo):
        return ""
    base = f"https://github.com/{repo}"
    links = []
    run = workflow.get("run") or ""
    if re.fullmatch(rf"{re.escape(base)}/actions/runs/[0-9]+", run):
        links.append(f'<a href="{run}">Open the verification run</a>')
    for key, label in (("tested_commit", "Tested commit"), ("pull_request_head", "PR source revision")):
        digest = workflow.get(key) or ""
        if re.fullmatch(r"[0-9a-f]{40}", digest) and (key != "pull_request_head" or digest != workflow.get("tested_commit")):
            links.append(f'<a href="{base}/commit/{digest}">{label} <code>{digest[:12]}</code></a>')
    return f'<p>{" · ".join(links)}</p>' if links else ""


def amd_gpu_outlook_section(cases, market_replays):
    timeline = (
        ("amd-fy23q4", "amd_fy24_data_center_gpu_outlook_floor", "January outlook"),
        ("amd-fy24q1", "amd_fy24_data_center_gpu_outlook_floor", "April outlook"),
        ("amd-fy24q2", "amd_fy24_data_center_gpu_outlook_floor", "July outlook"),
        ("amd-fy24q3", "amd_data_center_gpu_outlook_floor", "October outlook"),
        ("amd-fy24q4", "amd_fy24_instinct_accelerator_revenue_lower_bound", "FY2024 reported Instinct revenue"),
    )
    by_case = {case["case"]: case for case in cases}
    rows = []
    for case_id, observation, label in timeline:
        if case_id not in by_case:
            return ""
        case = by_case[case_id]
        row = market_replays[case["input_sha256"]]["observations"].get(observation)
        if row is None or row.get("value_relation") != "greater_than" or row["unit"] != "USD billions":
            return ""
        timing = row.get("source_timing")
        observed_date = (timing["call_at"] if timing else row["available"])[:10]
        page = Path(case["replay"]).with_name("call.html" if timing else "release.html").as_posix()
        anchor = escape(f"{page}#obs-{observation}")
        rows.append(
            f'<tr><th scope="row"><a href="{anchor}">{label}</a></th>'
            f'<td><time datetime="{observed_date}">{observed_date}</time></td>'
            f'<td>More than {escape(row["value"])}</td></tr>'
        )
    return f'''<section aria-labelledby="amd-gpu-outlook">
<h2 id="amd-gpu-outlook" tabindex="-1">AMD’s 2024 Data Center GPU outlook</h2>
<table><caption>Guidance revisions and the annual disclosure, in USD billions</caption>
<thead><tr><th scope="col">Disclosure</th><th scope="col">Date</th>
<th scope="col">Lower bound</th></tr></thead><tbody>{"".join(rows)}</tbody></table>
<p>Management used Data Center GPU revenue for the four outlooks and Instinct
accelerator revenue for the annual disclosure. Each link opens the replay evidence
and its source timestamp.</p></section>'''


def amd_helios_section(cases, replays):
    by_case = {case["case"]: case for case in cases}
    if not {"amd-fy26q2", "amd-fy26q3"} <= by_case.keys():
        return ""
    prior, current = (by_case[name] for name in ("amd-fy26q2", "amd-fy26q3"))
    prior_rows, current_rows = (replays[case["input_sha256"]]["observations"] for case in (prior, current))
    ramp = prior_rows.get("amd_helios_ramp_timing")
    deployment = prior_rows.get("amd_anthropic_helios_deployment")
    workloads = current_rows.get("amd_helios_initial_workload_customers")
    if not (ramp and deployment and workloads):
        return ""
    previous_call = escape(Path(prior["replay"]).with_name("call.html").as_posix())
    release = escape(Path(current["replay"]).with_name("release.html").as_posix())
    return f'''<details><summary>AMD Helios from Q2 plans to Q3 reported workloads</summary>
<ul><li><a href="{previous_call}#obs-amd_helios_ramp_timing">Q2 schedule for the ramp</a> ·
{escape(ramp["value"])}.</li>
<li><a href="{release}#obs-amd_helios_initial_workload_customers">Q3 reported use</a> ·
AMD named {escape(workloads["value"])} customers already running workloads on the first Helios systems.</li>
<li><a href="{previous_call}#obs-amd_anthropic_helios_deployment">Anthropic deployment milestone</a> ·
{escape(deployment["value"])}. The Q3 disclosure gives no commissioned capacity figure.</li></ul></details>'''


def nvidia_china_outlook_section(case_pages):
    sources = (
        ("nvda-fy26q4", "Q4 FY2026", "Fourth-Quarter-and-Fiscal-2026", "Q1 FY2027"),
        ("nvda-fy27q1", "Q1 FY2027", "First-Quarter-Fiscal-2027", "Q2 FY2027"),
        ("nvda-fy27q2", "Q2 FY2027", "Second-Quarter-Fiscal-2027", "Q3 FY2027"),
        ("nvda-fy27q3", "Q3 FY2027", "Third-Quarter-Fiscal-2027", "Q4 FY2027"),
    )
    rows = []
    for case, quarter, release, guided_quarter in sources:
        if case not in case_pages:
            continue
        url = ("https://investor.nvidia.com/news/press-release-details/2026/"
               f"NVIDIA-Announces-Financial-Results-for-{release}/"
               "#:~:text=NVIDIA%20is%20not%20assuming%20any%20Data%20Center%20compute%20revenue%20from%20China")
        rows.append(f'<li><a href="{case_pages[case]}">{quarter} replay</a> · '
                    f'<a href="{url}">{guided_quarter} guidance in NVIDIA’s release</a></li>')
    if not rows:
        return ""
    q1_note = ""
    if "nvda-fy27q1" in case_pages:
        q1_note = (
            '<p>At the May call, management said H200 sales to China-based customers had yet to generate '
            'revenue despite U.S. license approvals. The statement concerns H200. '
            '<a href="https://s201.q4cdn.com/141608511/files/doc_financials/2027/q1/'
            'NVDA-Q1-2027-Earnings-Call-20-May-2026-5_00-PM-ET.pdf#page=5">Read the Q1 call passage</a>.</p>'
        )
    return ('<details><summary>NVIDIA’s China compute assumption across quarters</summary>'
            '<p>Each linked outlook excludes Data Center compute revenue from China for its forecast quarter.</p>'
            f'<ul>{"".join(rows)}</ul>{q1_note}</details>')


def write_review_page(root):
    comparison = root / "compare.html"
    if not comparison.is_file():
        raise ValueError("The replay comparison is required for the review page")
    study = json.loads((root / "return-study.json").read_text(encoding="utf-8"))
    count = int(study["input_cases"])
    showcase = ""
    quick_links = []
    amd_outlook = ""
    amd_helios = ""
    case_pages = {}
    market_pages = {}
    market_replays = {}
    replay_observations = {}
    cases_path = root / "replay-cases.json"
    if cases_path.is_file():
        cases = json.loads(cases_path.read_bytes())
        case_pages = {case["case"]: escape(Path(case["replay"]).with_name("index.html").as_posix()) for case in cases}
        market_pages = {
            case["input_sha256"]: Path(case["replay"]).with_name("market.html").as_posix()
            for case in cases if "input_sha256" in case
        }
        market_replays = {
            case["input_sha256"]: json.loads((root / case["replay"]).read_bytes())[-1]
            for case in cases if case.get("input_sha256") in market_pages
        }
        replay_observations = {digest: replay["observations"] for digest, replay in market_replays.items()}
        amd_outlook = amd_gpu_outlook_section(cases, market_replays)
        amd_helios = amd_helios_section(cases, market_replays)
        if target := case_pages.get("nvda-fy27q3"):
            showcase = f'<p><a href="{target}">Open NVIDIA Q3 FY2027, the demo replay</a></p>'
            call_page = next((Path(case["replay"]).with_name("call.html") for case in cases
                              if case["case"] == "nvda-fy27q3"), None)
            anchor = "obs-current_fy28_growth"
            if call_page is not None and (root / call_page).is_file():
                parser = ReviewPage((root / call_page).read_text(encoding="utf-8"))
                if anchor in parser.anchors:
                    quick_links.append(f'<a href="{escape(call_page.as_posix())}#{anchor}">Check the evidence for NVIDIA growth guidance</a>')
    market_export = ""
    if market_pages and study.get("folds"):
        (root / EPS_MARKET_CSV).write_bytes(eps_market_events_csv(study, market_pages, market_replays))
        market_export = f' <a href="{EPS_MARKET_CSV}" download>Download the EPS and market event rows (CSV)</a>.'
    archived_training = archived_training_replays(root)
    sealed = sealed_scenarios_section(
        root, {**{digest: f"training-versions/{digest}.json" for digest in archived_training}, **market_pages},
        {**archived_training, **market_replays},
    )
    if sealed:
        quick_links.append('<a href="#pre-release-captures">Review the sealed Micron scenarios</a>')
    comparison_anchors = ReviewPage(comparison.read_text(encoding="utf-8")).anchors
    if "eps-beats-stock-down" in comparison_anchors:
        quick_links.append('<a href="compare.html#eps-beats-stock-down">Find EPS beats followed by a stock decline</a>')
    if "eps-surprise-threshold" in comparison_anchors:
        quick_links.append('<a href="compare.html#eps-surprise-threshold">Compare reactions to EPS surprises of +10% or more</a>')
    quick_links.append('<a href="#scenario-evaluation">Review scenario evaluation</a>')
    if amd_outlook:
        quick_links.append('<a href="#amd-gpu-outlook">Trace AMD’s 2024 GPU outlook</a>')
    checks_path = root / "research-checks.json"
    if checks_path.is_file():
        quick_links.append('<a href="#research-checkpoints">Open research checkpoints</a>')
    quick_links.append('<a href="#verification-receipts">Open verification receipts</a>')
    audit_nav = f'<nav aria-label="Review shortcuts"><ul>{"".join(f"<li>{link}</li>" for link in quick_links)}</ul></nav>'
    evaluated = int(study["paired_folds"])
    noun = "event has" if evaluated == 1 else "events have"
    result = f"{evaluated} of {count} {noun} both benchmark-relative ranges available for scoring."
    if not evaluated:
        result = "The sample has no events with ranges from both methods to score."
    checkpoints = ""
    if checks_path.is_file():
        from functools import lru_cache

        @lru_cache(maxsize=None)
        def evidence_pages(digest):
            if digest not in market_pages:
                return ()
            folder = Path(market_pages[digest]).parent
            pages = (folder / name for name in ("index.html", "release.html", "market.html", "call.html"))
            return tuple((page.as_posix(), ReviewPage((root / page).read_text(encoding="utf-8")).anchors)
                         for page in pages if (root / page).is_file())

        statuses = {"above": "Above threshold", "at_or_below": "At or below threshold",
                    "below": "Below threshold", "at_or_above": "At or above threshold"}
        items = []
        for check in json.loads(checks_path.read_text(encoding="utf-8")):
            threshold = f'{check["threshold"]} {check["unit"]}'
            rows = [("Reference evidence", check["reference_evidence"][0], check["reference_hash"])]
            rows.extend(("Guidance band evidence", item, check["reference_hash"])
                        for item in check["reference_evidence"][1:])
            observed = check.get("outcome_evidence")
            comparator = "&lt;" if check["rule"] == "below_threshold" else "&gt;"
            detail = f'Condition: reported value {comparator} {escape(threshold)}.'
            reference_time = escape(check["reference_available"])
            rule_time = f'<p>Reference data available <time datetime="{reference_time}">{reference_time}</time>.</p>'
            if observed:
                detail += f' Reported: {escape(observed["value"])} {escape(observed["unit"])}.'
                delta = Decimal(observed["value"]) - Decimal(check["threshold"])
                delta_unit = "pp" if observed["unit"] == "%" else escape(observed["unit"])
                distance = format(delta.normalize(), "+f") if delta else "0"
                detail += f' Distance from threshold: {distance} {delta_unit}.'
                rows.append(("Reported evidence", observed, check["outcome_hash"]))
            if implication := check.get("if_triggered"):
                triggered = check.get("triggered")
                if triggered is True:
                    detail += f' Follow-up triggered: {escape(implication)}'
                elif triggered is False:
                    detail += f' Follow-up not triggered. Review rule: {escape(implication)}'
                else:
                    detail += f' Follow-up pending. If triggered: {escape(implication)}'
            citations = []
            for label, row, digest in rows:
                url = urlsplit(row["url"])
                location = escape(row["locator"])
                available = escape(row["available"])
                amount = escape(f'{row["value"]} {row["unit"]}')
                if url.scheme == "https" and url.hostname:
                    location = f'<a href="{escape(row["url"])}">{location}</a>'
                observations = replay_observations.get(digest, {})
                keys = [key for key, value in observations.items() if value == row]
                if len(keys) == 1:
                    anchor = f"obs-{keys[0]}"
                    for page, anchors in evidence_pages(digest):
                        if anchor in anchors:
                            location += f' · <a href="{escape(page)}#{escape(anchor)}">Read in the replay</a>'
                            break
                citations.append(f'<li>{label} · {amount} · {location}<br>'
                                 f'Available <time datetime="{available}">{available}</time></li>')
            events = []
            if reference_page := case_pages.get(check["reference_case"]):
                events.append(f'<a href="{reference_page}">Reference replay</a>')
            if check["outcome_case"] != check["reference_case"] and (outcome_page := case_pages.get(check["outcome_case"])):
                events.append(f'<a href="{outcome_page}">Outcome replay</a>')
            event_links = f'<p>{" · ".join(events)}</p>' if events else ""
            if check["status"] == "pending":
                if check["outcome_case"] in case_pages:
                    status = "Outcome observation unavailable in the included replay"
                else:
                    status = f'Awaiting outcome replay ({escape(check["outcome_case"].upper().replace("-", " "))})'
            else:
                status = statuses[check["status"]]
            items.append(f'<li><strong>{escape(check["label"])}</strong><br>{status}. '
                         f'{detail}{rule_time}{event_links}<ul>{"".join(citations)}</ul></li>')
        checkpoints = ('<h2 id="research-checkpoints" tabindex="-1">Research checkpoints</h2>'
                       '<p>The bundle verifier recomputes these checkpoints from the rule definitions and '
                       'replays. The timestamps report when reference data was available. Pre-release '
                       'scenario seals have their own receipts.</p><ul>' + "".join(items)
                       + '</ul><p><a href="research-checks-input.json">Rule definitions</a> · '
                       '<a href="research-checks.json">Evaluated checkpoints and evidence</a></p>')
    receipts = (
        ("sec-exhibit-receipt.json", "SEC figures and disclosure lines"),
        ("consensus-receipts.json", "Pre-release EPS estimates and timestamps"),
        ("market-close-receipt.json", "Equity and benchmark closing rows"),
        ("transcript-receipts.json", "Transcript page verification"),
        ("transcript-archive-receipt.json", "Transcript receipts recovered from Archil"),
        ("publication-recovery-receipt.json", "Interrupted publication recovery"),
        ("sec-night-shift-receipt.json", "EDGAR night shift and retry"),
        ("scenario-capture-smoke.json", "Pre-release Archil clock test (synthetic target)"),
        ("micron-review-status.json", "Status of the archived Micron seals"),
    )
    links = "".join(
        f'<li><span class="nd-proof-dot" aria-hidden="true">✓</span> <a href="{escape(name)}">{escape(label)}</a></li>'
        for name, label in receipts if (root / name).is_file()
    )
    omitted = [label for name, label in receipts if not (root / name).is_file()]
    unavailable = (
        '<details><summary>Receipts unavailable in this bundle</summary><ul>'
        + "".join(f"<li>{escape(label)}</li>" for label in omitted) + "</ul></details>"
        if omitted else ""
    )
    verify_command = "python scripts/replay_bundle.py verify review"
    if any(root.glob("*-pre-release-seal.json")):
        verify_command += " --seal-registry examples/upcoming/verified-seals.json --require-training"
    reproduce = (
        '<details><summary>Reproduce the verification</summary>'
        '<p>Unpack the review bundle into a directory named <code>review</code> in the Night Desk repository. '
        'Use the source revision for the downloaded bundle and run this command from the repository root.</p>'
        f'<pre><code>{escape(verify_command)}</code></pre>'
        '<p>The verifier checks the receipt inventory, reproduces the replay calculations from pinned inputs '
        'and verifies the cited paths. The local verification command uses the archived bundle.</p></details>'
    )
    proof = (
        '<section id="verification-receipts" class="nd-card" tabindex="-1"><h2>Verification receipts</h2>'
        f'{review_workflow_links(workflow_provenance())}<ul>{links}</ul>{unavailable}'
        f'<p><a href="{MANIFEST}" download>Bundle manifest and file hashes</a></p>{reproduce}</section>'
    )
    market_note = ""
    if (root / "market-close-receipt.json").is_file() and not (root / "evidence-coverage.json").is_file():
        market_note = ('<p>The local bundle compares each replay with retained stock and Nasdaq Composite closing rows. '
                       'The verifier checks the dates, prices and returns against those rows offline.</p>')
    from nightdesk.review_theme import FAVICON

    (root / "review.html").write_text(f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Review Night Desk</title>{FAVICON}
<style>
:root {{color-scheme:dark;background:#161310;color:#f8eee1;font:18px/1.55 system-ui,sans-serif}}
main {{width:min(42rem,calc(100% - 2rem));margin:clamp(1rem,6vw,4rem) auto;overflow-wrap:anywhere}}
h1 {{font:normal clamp(2.5rem,7vw,4rem) Georgia,serif;line-height:1.05}}
a {{color:#ffd68c;text-underline-offset:.18em}} a:focus-visible,summary:focus-visible,h2:focus-visible {{outline:3px solid currentColor;outline-offset:4px}}
li {{margin:.45rem 0}}
.sealed-scenarios {{list-style:none;padding:0}}
.sealed-scenarios article {{border:1px solid #8b7761;border-radius:.5rem;padding:1rem;overflow-wrap:anywhere}}
.sealed-scenarios article h3,.sealed-scenarios article p {{margin:0 0 .65rem}}
.sealed-scenarios article p:last-child {{margin-bottom:0}}
.seal-stage {{font-weight:700;color:#ffd68c}}
table {{width:100%;border-collapse:collapse;overflow-wrap:anywhere}}
th,td {{text-align:left;padding:.4rem;border-bottom:1px solid currentColor;vertical-align:top}}
</style></head><body><main>
<h1>Review Night Desk</h1>
<p>Follow NVIDIA, AMD, Broadcom and Micron earnings from the pre-release cutoff to the next market close and the available call evidence.</p>
<p><a href="compare.html">Compare {count} earnings events</a></p>
{showcase}
{audit_nav}
{sealed}
{core_coverage_section(root, case_pages)}
{nvidia_split_section(root)}
{nvidia_china_outlook_section(case_pages)}
{amd_outlook}
{amd_helios}
<h2 id="scenario-evaluation" tabindex="-1">Scenario evaluation</h2>
<p>{result} <a href="return-study.json">See the walk-forward study</a>.{market_export}</p>
{study_regime_section(study, market_pages, replay_observations)}
{study_score_section(study)}
{study_issuer_section(study)}
{study_event_section(root, study)}
{study_availability_section(root, study)}
{threshold_study_section(root)}
{checkpoints}
{micron_revenue_section(root)}
{transcript_coverage_section(root, count)}
{broadcom_webcasts(case_pages)}
{micron_analyst_calls(case_pages)}
<h2 id="verification-receipts" tabindex="-1">Verification receipts</h2>
{review_workflow_links(workflow_provenance())}
{market_note}
<ul>{links}</ul>
{unavailable}
<p><a href="{MANIFEST}" download>Bundle manifest and file hashes</a></p>
{reproduce}
</main></body></html>
""", encoding="utf-8", newline="\n")
    from scripts.review_design import write_dashboard

    replay_path = root / "replay.json"
    if len(case_pages) > 1 and (root / "replay-cases.json").is_file() and replay_path.is_file():
        (root / "review.html").replace(root / "research.html")
        write_dashboard(root, study, sealed, proof, training={**archived_training, **market_replays},
                        festive=os.environ.get("NIGHTDESK_FESTIVE") == "1")


def create_manifest(root):
    files = inventory(root)
    manifest = {"schema": 1, "workflow": workflow_provenance(), "files": files}
    (root / MANIFEST).write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n")
    return manifest


def verify_bundle_replays(root, files, *, require_training=False):
    if "replay-cases.json" not in files:
        if require_training:
            raise ValueError("Sealed training verification requires bundled replay cases")
        return
    cases = json.loads((root / "replay-cases.json").read_bytes())
    embedded = {name for name in files if Path(name).name == "input.json"}
    if not embedded and not any("input" in case for case in cases):
        if require_training:
            raise ValueError("Sealed training verification requires embedded replay inputs")
        return
    if {case.get("input") for case in cases} != embedded or len(cases) != len(embedded):
        raise ValueError("Replay input inventory does not match the bundled cases")
    from nightdesk.replay import timestamp, verify_phases
    from nightdesk.research_checks import evaluate_checks
    from nightdesk.return_study import scenario_preview_with_thresholds, threshold_sensitivity, validate

    completed, inputs, setups = {}, {}, {}
    for case in cases:
        name = case["case"]
        if name in completed or case.get("input") not in files or case.get("replay") not in files:
            raise ValueError(f"Missing or repeated replay material for {name}")
        raw = (root / case["input"]).read_bytes()
        report = json.loads((root / case["replay"]).read_bytes())
        try:
            actual = verify_phases(raw, report)
        except ValueError as exc:
            raise ValueError(f"{name}: {exc}") from exc
        if actual != case["input_sha256"]:
            raise ValueError(f"Replay input hash differs for {name}")
        completed[name] = report[-1]
        setups[name] = report[0]
        identity = report[-1]["ticker"], report[-1]["quarter"]
        if identity in inputs:
            raise ValueError(f"Duplicate replay for {' '.join(identity)}")
        inputs[identity] = raw

    previews = {name for name in files if Path(name).name == "pre-release-scenarios.json"}
    cutoffs = {name: timestamp(setup["cutoff"]) for name, setup in setups.items()}
    for case in cases:
        path = Path(case["replay"]).with_name("pre-release-scenarios.json").as_posix()
        if path not in previews:
            continue
        name = case["case"]
        prior = [result for key, result in completed.items() if cutoffs[key] < cutoffs[name]]
        expected = scenario_preview_with_thresholds(setups[name], prior)
        if json.loads((root / path).read_bytes()) != expected:
            raise ValueError(f"{name}: pre-release scenarios differ from the prior bundled replays")
        previews.remove(path)
    if previews:
        raise ValueError("Unmatched pre-release scenario files in the bundle")

    if "market-close-receipt.json" in files and "evidence-coverage.json" not in files:
        market = json.loads((root / "market-close-receipt.json").read_bytes())
        rows = list(market["windows"].values())
        expected = {name: replay["input_sha256"] for name, replay in completed.items()}
        verify_receipt_inventory("market", rows, expected)
        for row in rows:
            verify_market_receipt(row, completed[row["case"]])

    from nightdesk.scenario_capture import verify_training_history

    replays = {result["input_sha256"]: result for result in completed.values()}
    sealed_training = {**archived_training_replays(root), **replays}
    seals = sorted(root.glob("*-pre-release-seal.json"))
    if require_training and not seals:
        raise ValueError("No scenario seals available for training verification")
    for seal in seals:
        scenario = json.loads(seal.read_bytes())["packet"]["scenario"]
        verify_training_history(scenario, sealed_training, require_training=require_training)

    study = json.loads((root / "return-study.json").read_bytes())
    if study != validate(list(completed.values())):
        raise ValueError("The return study differs from the bundled replays")
    if EPS_MARKET_CSV in files:
        market_pages = {case["input_sha256"]: Path(case["replay"]).with_name("market.html").as_posix()
                        for case in cases}
        csv_raw = (root / EPS_MARKET_CSV).read_bytes()
        header = csv_raw.split(b"\n", 1)[0].split(b",")
        version = 1
        for field, introduced in ((b"stock_before_close_usd", 2), (b"eps_reference_source_url", 3)):
            if field in header:
                version = introduced
        if csv_raw != eps_market_events_csv(study, market_pages, replays, version=version):
            raise ValueError("EPS market CSV differs from the bundled replays")
    if "return-threshold-study.json" in files:
        threshold_study = json.loads((root / "return-threshold-study.json").read_bytes())
        expected = threshold_sensitivity(
            list(completed.values()), include_scores="common_scored_events" in threshold_study,
        )
        if threshold_study != expected:
            raise ValueError("The EPS threshold study differs from the bundled replays")
    checkpoint_files = {"research-checks-input.json", "research-checks.json"} & files.keys()
    if len(checkpoint_files) == 1:
        raise ValueError("Research checkpoints require both the rule definitions and evaluated results")
    if checkpoint_files:
        specifications = json.loads((root / "research-checks-input.json").read_bytes())
        checks = json.loads((root / "research-checks.json").read_bytes())
        if checks != evaluate_checks(specifications, completed):
            raise ValueError("The research checkpoints differ from the bundled replays")
    verify_bundle_outcomes(root, inputs)


def verify_bundle_outcomes(root, inputs):
    from nightdesk.scenario_capture import reconcile

    matched = set()
    for path in sorted(root.glob("*-pre-release-seal.json")):
        receipt = json.loads(path.read_bytes())
        scenario = receipt["packet"]["scenario"]
        identity = scenario["ticker"], scenario["quarter"]
        if identity not in inputs:
            continue
        outcome = path.with_name(path.name.replace("-seal.json", "-outcome.json"))
        if not outcome.is_file():
            release = path.with_name(path.name.replace("-seal.json", "-release-receipt.json"))
            if release.is_file():  # The explicit SEC and market stages have their own receipt verifiers.
                continue
            raise ValueError(f"Missing scenario outcome for {path.name}")
        recorded = json.loads(outcome.read_bytes())
        rebuilt = reconcile(receipt, inputs[identity])
        # Recompute the outcome offline. The recorded receipt also states
        # whether the capture was checked against its remote copy at build time.
        if recorded.get("checked_on_archil") is not True or {**rebuilt, "checked_on_archil": True} != recorded:
            raise ValueError(f"{outcome.name}: scenario outcome differs from the bundled inputs")
        matched.add(outcome.name)
    unexpected = {path.name for path in root.glob("*-pre-release-outcome.json")} - matched
    if unexpected:
        raise ValueError("Scenario outcome has no matching seal and replay: " + ", ".join(sorted(unexpected)))


def verify_bundle_seals(root, registry=None):
    observed = {}
    candidates = sorted(root.glob("*-pre-release-seal.json"))
    if candidates:
        from nightdesk.scenario_capture import verify_seal

        for path in candidates:
            try:
                archive_path = verify_seal(json.loads(path.read_bytes()))
            except (ValueError, KeyError, TypeError) as exc:
                raise ValueError(f"{path.name}: invalid scenario seal") from exc
            observed[path.name] = Path(archive_path).stem
    if registry is not None and observed != json.loads(registry.read_bytes()):
        raise ValueError("Scenario seals differ from the pinned registry")
    verify_bundle_releases(root, candidates)
    verify_bundle_markets(root, candidates)


def verify_public_exhibit(raw, release):
    remote = str(Path(__file__).resolve().parents[1] / "remote")
    if remote not in sys.path:
        sys.path.insert(0, remote)
    from nd_filings import html_to_text

    if release.get("timing_basis") != "sec_filing_acceptance":
        raise ValueError("Public SEC evidence requires an archived SEC release")
    digest = hashlib.sha256(html_to_text(raw).encode("utf-8")).hexdigest()
    if digest != release["archive_sha256"]:
        raise ValueError("Public SEC exhibit text differs from the archived release")


def verify_bundle_releases(root, seals):
    from types import SimpleNamespace
    from nightdesk.scenario_capture import OPTIONAL_RELEASE_FACTS, encode, micron_release_from_archive, reconcile

    matched = set()
    exhibits = set()
    evidence_pages = set()
    public_path = root / PUBLIC_EXHIBIT
    public_raw = public_path.read_bytes() if public_path.is_file() else None
    for seal in seals:
        source, receipt = (seal.with_name(seal.name.replace("-seal.json", f"-release-{kind}.json"))
                           for kind in ("input", "receipt"))
        if not source.is_file() and not receipt.is_file():
            continue
        if not source.is_file() or not receipt.is_file():
            raise ValueError(f"Missing release-stage input or receipt for {seal.name}")
        raw = source.read_bytes()
        case = json.loads(raw)
        if case.get("market_window"):
            raise ValueError(f"{source.name}: expected release-only data")
        sealed = json.loads(seal.read_bytes())
        result = reconcile(sealed, raw, release_only=True)
        recorded = json.loads(receipt.read_bytes())
        if public_raw is not None:
            verify_public_exhibit(public_raw, case["sources"]["release"])
        if result["actual_release"].get("timing_basis") == "sec_filing_acceptance":
            seal_objects = {
                sealed["archive_path"]: encode({key: value for key, value in sealed.items() if key != "archive_path"}),
                sealed["input_path"]: encode(sealed["packet"]),
            }

            def read_bundled_object(key):
                if key in seal_objects:
                    return seal_objects[key]
                path = root / "sealed-release" / Path(key).name
                exhibits.add(path)
                return path.read_bytes()

            exhibit_archive = SimpleNamespace(get_object=read_bundled_object)
            try:
                rebuilt = json.loads(micron_release_from_archive(sealed, result["actual_release"]["accession"], exhibit_archive))
            except (ValueError, OSError, KeyError) as exc:
                raise ValueError(f"{source.name}: bundled SEC exhibit failed verification: {exc}") from exc
            for key in OPTIONAL_RELEASE_FACTS.keys() - case["observations"].keys():
                rebuilt["observations"].pop(key, None)
            if rebuilt != case:
                raise ValueError(f"{source.name}: release input differs from the bundled SEC exhibit")
            result["checked_release_archive"] = True
            evidence_pages.add(render_release_evidence(root, result))
        if {**result, "checked_on_archil": True} != recorded:
            raise ValueError(f"{receipt.name}: release receipt differs from the bundled input")
        matched.update((source.name, receipt.name))
    if public_raw is not None and not matched:
        raise ValueError("Public SEC exhibit has no matching release stage")
    unexpected = {path.name for path in root.glob("*-pre-release-release-*.json")} - matched
    if unexpected:
        raise ValueError("Release-stage file has no matching seal: " + ", ".join(sorted(unexpected)))
    if set((root / "sealed-release").glob("*")) != exhibits:
        raise ValueError("Unexpected file in the bundled SEC exhibit archive")
    evidence_page = root / RELEASE_EVIDENCE
    if evidence_page.is_file() and {evidence_page.read_text(encoding="utf-8")} != evidence_pages:
        raise ValueError("Rendered release evidence differs from the archived SEC exhibit")


def verify_bundle_markets(root, seals):
    recorded_paths = set(root.glob("*-pre-release-market-receipt.json"))
    shared = root / "sealed-market"
    if not recorded_paths and not shared.exists():
        return

    from nightdesk.market_capture import verify_documents
    from nightdesk.scenario_capture import complete_market_replay, reconcile

    matches = {seal.with_name(seal.name.replace("-seal.json", "-market-receipt.json")): seal for seal in seals}
    if not recorded_paths or not recorded_paths <= matches.keys():
        raise ValueError("Market-stage evidence has no matching seal")
    market = json.loads((shared / "market.json").read_bytes())
    first = json.loads(matches[min(recorded_paths)].read_bytes())["packet"]["scenario"]
    expected_paths = set()
    for path, seal in matches.items():
        scenario = json.loads(seal.read_bytes())["packet"]["scenario"]
        if (scenario["ticker"], scenario["quarter"]) == (first["ticker"], first["quarter"]):
            expected_paths.add(path)
    if recorded_paths != expected_paths:
        raise ValueError("Market-stage evidence must cover every seal for the issuer and quarter")
    for path in sorted(recorded_paths):
        seal = matches[path]
        release = seal.with_name(seal.name.replace("-seal.json", "-release-input.json"))
        raw = release.read_bytes()
        verify_documents(json.loads(raw), market, shared / "documents")
        completed = complete_market_replay(raw, market)
        result = reconcile(json.loads(seal.read_bytes()), completed)
        if result["actual_release"].get("timing_basis") == "sec_filing_acceptance":
            result["checked_release_archive"] = True
        recorded = json.loads(path.read_bytes())
        if {**result, "checked_on_archil": True, "checked_market_documents": True} != recorded:
            raise ValueError(f"{path.name}: market receipt differs from the bundled evidence")


def verify_reader_visibility(receipt):
    """Check that the rendered timing claims agree with the included reader observations."""
    if receipt["schema"] != 1 or receipt["status"] != "passed" or receipt["origin"] != "recovery_dispatch":
        raise ValueError("Invalid reader visibility receipt")
    if set(receipt["readers"]) != {"mounted", "api"}:
        raise ValueError("Reader visibility receipt must contain both transports")
    previous = receipt["briefs"]["previous"].encode("utf-8")
    recovered = receipt["briefs"]["recovered"].encode("utf-8")
    old_hash, new_hash = hashlib.sha256(previous).hexdigest(), hashlib.sha256(recovered).hexdigest()
    if not previous or not recovered or old_hash == new_hash:
        raise ValueError("Reader visibility receipt does not show two distinct briefs")
    staged_hash = receipt["staged_sha256"]
    if len(staged_hash) != 64 or any(char not in "0123456789abcdef" for char in staged_hash):
        raise ValueError("Invalid interrupted draft hash")
    if staged_hash in {old_hash, new_hash}:
        raise ValueError("Interrupted draft matches a committed reader result")
    def valid_time(value):
        return type(value) in (float, int) and value >= 0 and (
            not isinstance(value, float) or isfinite(value)
        )

    if not all(valid_time(receipt.get(key)) for key in ("fault_hold_ms", "recovery_response_ms")):
        raise ValueError("Reader recovery clock values must be finite and nonnegative")
    baseline = receipt["readers"]["mounted"]["baseline"]["brief"]
    recovered_brief = receipt["readers"]["mounted"]["after_retry"]["brief"]
    for reader in receipt["readers"].values():
        old = reader["baseline"]["brief"]
        new = reader["after_retry"]["brief"]
        if (old != baseline or new != recovered_brief
                or reader["during_failure"]["brief"] != old or old["sha256"] != old_hash
                or old["committed_paths"] != [old["path"]]
                or new["sha256"] != new_hash or old["bytes"] != len(previous)
                or new["bytes"] != len(recovered) or new["committed_paths"] != [old["path"], new["path"]]
                or old["path"] == new["path"] or old["attempt"] == new["attempt"]):
            raise ValueError("Reader observations disagree with the committed briefs")
        if (not reader["polls"] or reader["polls"][-1]["brief"] != new
                or any(row["brief"] != old for row in reader["polls"][:-1])
                or reader["first_new_ms"] != reader["polls"][-1]["result_ms"]):
            raise ValueError("Reader recovery timing does not match its probes")
        previous_probes = reader["polls"][:-1]
        last_old_start = previous_probes[-1]["start_ms"] if previous_probes else None
        if reader["last_old_probe_start_ms"] != last_old_start:
            raise ValueError("Last previous-brief timing does not match its probe")
        if not valid_time(reader["first_new_ms"]):
            raise ValueError("Invalid first new brief timing")
        last = 0
        for row in reader["polls"]:
            start, result = row["start_ms"], row["result_ms"]
            if not valid_time(start) or not valid_time(result) or not last <= start <= result:
                raise ValueError("Reader visibility probe timings are invalid or out of order")
            last = result


def verify_incremental_replay(receipt):
    """Check the published work counts and parity against both pinned snapshots."""
    inputs = receipt["inputs"]
    base, revised = inputs["unchanged"], inputs["partial"]
    expected = sorted(name for name in base if base[name] != revised[name])
    if receipt["schema"] != 1 or base.keys() != revised.keys() or expected != receipt["changed_cases"]:
        raise ValueError("Incremental benchmark snapshots do not match the change inventory")
    if not expected or len(expected) >= len(base):
        raise ValueError("Benchmark update must change only part of the corpus")
    coverage = set()
    for sample in receipt["samples"]:
        scenario, workers = sample["scenario"], sample["configured_workers"]
        key = (scenario, workers, sample["repeat"])
        dirty = len(expected) if scenario == "partial" else 0
        if (scenario not in inputs or workers not in (1, 4) or sample["repeat"] not in (1, 2, 3)
                or key in coverage or sample["reprocessed"] != dirty or sample["reused"] != len(base) - dirty
                or sample["active_workers"] != min(workers, dirty)
                or len(sample["workers"]) != sample["active_workers"]
                or sum(row["reprocessed"] for row in sample["workers"]) != dirty
                or sample["result_sha256"] != receipt["reference_sha256"][scenario]):
            raise ValueError("Incremental trial does not match its trial configuration")
        coverage.add(key)
    complete = {(scenario, workers, repeat) for scenario in inputs
                for workers in (1, 4) for repeat in (1, 2, 3)}
    if coverage != complete:
        raise ValueError("Incremental benchmark trial matrix is incomplete")


def verify_incremental_sweep(receipt):
    """Check the full workload matrix and parity for the extended pilot."""
    inputs = receipt["inputs"]
    sizes = {"unchanged": 0, "single": 1, "partial": 8, "full": None, "cold": 0}
    if receipt["schema"] != 2 or inputs.keys() != sizes.keys() or receipt["repeats"] not in (1, 2, 3):
        raise ValueError("Unexpected incremental workload matrix")
    base = inputs["unchanged"]
    inventory = receipt["changed_cases_by_scenario"]
    if len(base) != 53 or inventory.keys() != sizes.keys():
        raise ValueError("Expected the pinned 53-case incremental corpus")
    for case, count in sizes.items():
        snapshot = inputs[case]
        if snapshot.keys() != base.keys():
            raise ValueError("Incremental workload changed the case inventory")
        changed = sorted(name for name in base if base[name] != snapshot[name])
        if changed != inventory[case] or len(changed) != (len(base) if count is None else count):
            raise ValueError("Incremental workload changed an unexpected number of inputs")
    if receipt["reference_sha256"]["cold"] != receipt["reference_sha256"]["unchanged"]:
        raise ValueError("Cold and warm baselines must match")
    if receipt["backend"] == "archil" and receipt.get("scratch_cleanup_verified") is not True:
        raise ValueError("Archil scratch cleanup was not confirmed")
    completed = set()
    for row in receipt["samples"]:
        case, workers, repeat = row["scenario"], row["configured_workers"], row["repeat"]
        key = (case, workers, repeat)
        dirty = len(base) if case == "cold" else len(inventory[case])
        if (workers not in (1, 4) or repeat not in range(1, receipt["repeats"] + 1) or key in completed
                or row["reused"] != len(base) - dirty or row["reprocessed"] != dirty
                or row["active_workers"] != min(workers, dirty) or len(row["workers"]) != min(workers, dirty)
                or sum(worker["reprocessed"] for worker in row["workers"]) != dirty
                or row["result_sha256"] != receipt["reference_sha256"][case]):
            raise ValueError("Incremental sweep result disagrees with the independent replay")
        phases = [row[key] for key in ("detect_seconds", "replay_seconds", "verify_seconds")]
        total = row["total_seconds"]
        if any(type(value) not in (float, int) or not isfinite(value) or value < 0 for value in (*phases, total)):
            raise ValueError("Incremental sweep timings must be finite and nonnegative")
        # Four values are independently rounded to microseconds.
        if sum(phases) > total + 0.000002 or (not dirty and row["replay_seconds"] != 0):
            raise ValueError("Incremental sweep timing disagrees with the recorded phases")
        for worker in row["workers"]:
            if any(type(worker[metric]) is not int or worker[metric] <= 0 for metric in ("input_bytes", "output_bytes")):
                raise ValueError("Incremental worker byte counters must be positive integers")
        completed.add(key)
    if len(completed) != len(inputs) * 2 * receipt["repeats"]:
        raise ValueError("Incremental sweep results are incomplete")



def verify_manifest(root, *, seal_registry=None, require_training=False):
    manifest = json.loads((root / MANIFEST).read_text(encoding="utf-8"))
    expected, actual = manifest["files"], inventory(root)
    if manifest["schema"] != 1:
        raise ValueError("Unsupported replay bundle manifest")
    mismatched = sorted(name for name in expected.keys() | actual.keys()
                        if expected.get(name) != actual.get(name))
    if mismatched:
        raise ValueError("Replay bundle files changed: " + ", ".join(mismatched))
    path = root / "evidence-coverage.json"
    if path.is_file():
        recorded = json.loads(path.read_bytes())
        observed = verify_evidence_coverage(root, include_transcript="transcript" in recorded["coverage"])
        if recorded != observed:
            raise ValueError("Evidence coverage does not match the bundled source receipts")
    if "latest-night.json" in actual:
        from nightdesk.public_latest_night import public_latest_night

        night_summary = json.loads((root / "latest-night.json").read_bytes())
        if public_latest_night(night_summary) != night_summary:
            raise ValueError("Public legacy night summary contains unapproved fields")
    if "scheduled-night-archil.json" in actual:
        from scripts.review_archil_experiment import receipt_run, scheduled_night_evidence

        document = (root / "scheduled-night-archil.json").read_bytes()
        run_url = receipt_run(document)
        if not run_url:
            raise ValueError("Scheduled night evidence lacks pinned run provenance")
        scheduled_evidence = scheduled_night_evidence(json.loads(document), run_url)
        if "proof.html" not in actual or scheduled_evidence not in (root / "proof.html").read_text(encoding="utf-8"):
            raise ValueError("Proof does not display the verified scheduled night evidence")
    visibility = None
    if "brief-reader-visibility.json" in actual:
        from scripts.review_archil_experiment import first_reader_receipt_source, reader_visibility

        visibility_bytes = (root / "brief-reader-visibility.json").read_bytes()
        visibility = json.loads(visibility_bytes)
        verify_reader_visibility(visibility)
        expected_visibility = reader_visibility(visibility, first_receipt_url=first_reader_receipt_source(visibility_bytes),
                                                has_repeat="brief-reader-visibility-repeat.json" in actual)
        if "proof.html" not in actual or expected_visibility not in (root / "proof.html").read_text(encoding="utf-8"):
            raise ValueError("Proof does not display the verified reader visibility results")
    if "brief-reader-visibility-repeat.json" in actual:
        from scripts.review_archil_experiment import reader_visibility_repeat, receipt_run

        repeat_bytes = (root / "brief-reader-visibility-repeat.json").read_bytes()
        repeat = json.loads(repeat_bytes)
        verify_reader_visibility(repeat)
        if repeat.get("temporary_disk_deleted") is not True:
            raise ValueError("Reader repetition requires verified temporary disk removal")
        expected_repeat = reader_visibility_repeat(repeat, receipt_run(repeat_bytes), visibility)
        if "proof.html" not in actual or expected_repeat not in (root / "proof.html").read_text(encoding="utf-8"):
            raise ValueError("Proof does not display the verified reader visibility repetition")
    if "archil-incremental-replay.json" in actual:
        verify_incremental_replay(json.loads((root / "archil-incremental-replay.json").read_bytes()))
    if "archil-incremental-sweep.json" in actual:
        from scripts.review_archil_experiment import incremental_sweep, receipt_run

        sweep_bytes = (root / "archil-incremental-sweep.json").read_bytes()
        sweep = json.loads(sweep_bytes)
        if sweep["backend"] != "archil":
            raise ValueError("Public workload sweep requires Archil measurements")
        verify_incremental_sweep(sweep)
        rendered_sweep = incremental_sweep(sweep, receipt_run(sweep_bytes))
        if "proof.html" not in actual or rendered_sweep not in (root / "proof.html").read_text(encoding="utf-8"):
            raise ValueError("Proof does not display the verified incremental workload")
    if "archil-incremental-sweep-repeat.json" in actual:
        from scripts.review_archil_experiment import incremental_sweep_repeat, receipt_run

        if "archil-incremental-sweep.json" not in actual:
            raise ValueError("Incremental repetition requires the baseline pilot receipt")
        repeat_bytes = (root / "archil-incremental-sweep-repeat.json").read_bytes()
        repeat_run_url = receipt_run(repeat_bytes)
        if not repeat_run_url:
            raise ValueError("Incremental repetition is missing pinned Archil run provenance")
        repeat_sweep = json.loads(repeat_bytes)
        verify_incremental_sweep(repeat_sweep)
        compared = ("inputs", "reference_sha256", "changed_cases_by_scenario", "engine_sha256")
        if (repeat_sweep["backend"] != "archil" or repeat_sweep["repeats"] != 1
                or repeat_sweep.get("temporary_disk_deleted") is not True
                or any(repeat_sweep[key] != sweep[key] for key in compared)):
            raise ValueError("Incremental repetition differs from the pinned Archil pilot")
        if incremental_sweep_repeat(repeat_sweep, repeat_run_url) not in (root / "proof.html").read_text(encoding="utf-8"):
            raise ValueError("Proof does not display the verified incremental repetition")
    verify_bundle_seals(root, seal_registry)
    from nightdesk.micron_forks import RECOVERY_FILE, SEAL_FILE, verify_fork_receipt

    if "hero.html" in actual and SEAL_FILE in actual:
        from scripts.review_micron import micron_outcome

        expected_outcome = micron_outcome(root, SEAL_FILE)
        for name in ("sealed.html", "ask.html"):
            if name not in actual:
                raise ValueError(f"{name} is missing from the sealed Micron review")
            html = (root / name).read_text(encoding="utf-8")
            if expected_outcome not in html or html.count('id="micron-outcome"') != 1:
                raise ValueError(f"{name} does not display the verified Micron outcome")
    for micron_receipt_name in ("micron-scenario-forks.json", "micron-fork-recovery.json"):
        if micron_receipt_name in actual:
            receipt = json.loads((root / micron_receipt_name).read_bytes())
            seal_bytes = (root / SEAL_FILE).read_bytes()
            if micron_receipt_name == RECOVERY_FILE and "recovery" not in receipt:
                raise ValueError("Micron recovery receipt is missing the recovery result")
            verify_fork_receipt(receipt, seal_bytes)
            if micron_receipt_name != RECOVERY_FILE:
                from scripts.review_archil_experiment import micron_fork_comparison
                from scripts.review_micron import micron_lab

                rendered_sections = {
                    "proof.html": micron_fork_comparison(receipt),
                    "sealed.html": micron_lab(receipt, json.loads(seal_bytes)),
                }
                for name, section in rendered_sections.items():
                    if name not in actual or section not in (root / name).read_text(encoding="utf-8"):
                        raise ValueError(f"{name} does not display the verified Micron scenarios")
    verify_bundle_replays(root, actual, require_training=require_training)
    if "replay-observations.json" in actual:
        from nightdesk.public_observations import replay_observations
        from scripts.review_workspaces import (
            WORKSPACE_SCRIPT, WORKSPACE_SCRIPT_NAME, WORKSPACE_SCRIPT_TAG, observation_section,
        )

        if WORKSPACE_SCRIPT_NAME not in actual or (root / WORKSPACE_SCRIPT_NAME).read_bytes() != WORKSPACE_SCRIPT.encode("utf-8"):
            raise ValueError("Workspace script differs from the verified implementation")
        for page in ("review.html", "morning-brief.html", "earnings-week.html", "ask.html"):
            if page not in actual or (root / page).read_text(encoding="utf-8").count(WORKSPACE_SCRIPT_TAG) != 1:
                raise ValueError(f"{page} does not load the verified workspace script")

        expected_feed = replay_observations(root)
        if json.loads((root / "replay-observations.json").read_bytes()) != expected_feed:
            raise ValueError("Public observations differ from the verified replay phases")
        expected_section = observation_section(expected_feed)
        if "morning-brief.html" not in actual:
            raise ValueError("Morning Brief is missing from the public observations bundle")
        morning_brief = (root / "morning-brief.html").read_text(encoding="utf-8")
        marker = 'data-observation-kind="eps"'
        if (expected_section and expected_section not in morning_brief
                or morning_brief.count(marker) != expected_section.count(marker)):
            raise ValueError("Morning Brief EPS observations differ from the verified evidence")
    if "earnings-calendar.json" in actual:
        from scripts.review_workspaces import calendar_agenda, calendar_discovery, calendar_downloads, load_calendar

        feed = load_calendar(root / "earnings-calendar.json")
        for name, payload in calendar_downloads(feed).items():
            if name not in actual or (root / name).read_bytes() != payload:
                raise ValueError(f"Earnings calendar download differs from the sourced feed: {name}")
        if "earnings-week.html" in actual:
            reference = deadline = None
            if SEAL_FILE in actual:
                packet = json.loads((root / SEAL_FILE).read_bytes())["packet"]
                reference = packet["scenario"]["eps_reference"]["value"]
                deadline = packet["scheduled_release"]["at"]
            agenda = calendar_agenda(feed, micron_reference=reference, micron_deadline=deadline)
            calendar = (root / "earnings-week.html").read_text(encoding="utf-8")
            if agenda not in calendar or calendar_discovery(feed) not in calendar:
                raise ValueError("Earnings Week differs from the sourced calendar feed")
    verify_offline_links(root, actual)
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("create", "verify"))
    parser.add_argument("directory", type=Path)
    parser.add_argument("--review-page", action="store_true", help="include the offline review page when creating")
    parser.add_argument("--check-evidence", action="store_true", help="match source receipts to all replay cases")
    parser.add_argument("--seal-registry", type=Path, help="require the archived seal IDs listed in this registry")
    parser.add_argument("--require-training", action="store_true", help="recompute every seal from its exact training inputs")
    args = parser.parse_args()
    if args.mode == "create":
        if args.seal_registry or args.require_training:
            parser.error("--seal-registry and --require-training are available in verify mode")
        if args.check_evidence:
            coverage = verify_evidence_coverage(args.directory)
            (args.directory / "evidence-coverage.json").write_text(
                json.dumps(coverage, indent=2) + "\n", encoding="utf-8", newline="\n",
            )
        if args.review_page:
            write_review_page(args.directory)
        manifest = create_manifest(args.directory)
    else:
        manifest = verify_manifest(args.directory, seal_registry=args.seal_registry, require_training=args.require_training)
    print(f"{args.mode}: {len(manifest['files'])} replay bundle files")


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    main()
