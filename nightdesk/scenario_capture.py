"""Prepare and seal a scenario before an announced earnings release."""
import hashlib
import json
import re
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from .replay import replay, timestamp
from .return_study import scenario_bucket, scenario_preview, surprise_threshold


OPTIONAL_RELEASE_FACTS = {"gaap_eps": "reported_gaap_eps", "revenue": "reported_revenue"}


def encode(document):
    return (json.dumps(document, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")


def require_public_source(row):
    url = urlsplit(row["url"])
    if url.scheme != "https" or not url.hostname or url.username or url.password:
        raise ValueError("Scenario sources require public HTTPS URLs")


def prepare(raw, history, now):
    target = json.loads(raw.decode("utf-8-sig"))
    release = {key: target["scheduled_release"][key] for key in ("at", "url")}
    if "timing_basis" in target["scheduled_release"]:
        release["timing_basis"] = target["scheduled_release"]["timing_basis"]
    reference = {key: target["eps_reference"][key]
                 for key in ("available", "value", "unit", "basis", "url", "locator")}
    require_public_source(release)
    require_public_source(reference)
    if timestamp(reference["available"]) > now:
        raise ValueError("The EPS estimate was not yet available at capture")
    if now >= timestamp(release["at"]):
        raise ValueError("The scheduled release has already started")
    value = Decimal(reference["value"])
    if (not value.is_finite() or reference["unit"] != "USD/share"
            or reference["basis"] != "issuer-adjusted-diluted"
            or target["study_cohort"].get("eps_basis") != reference["basis"]):
        raise ValueError("The EPS estimate must be finite, diluted and adjusted, in USD per share")
    cutoff = now.isoformat()
    setup = {
        "ticker": target["ticker"], "quarter": target["quarter"], "benchmark": target["benchmark"],
        "cutoff": cutoff, "as_of": cutoff, "study_cohort": target["study_cohort"],
        "observations": {"adjusted_eps_reference": reference},
        "input_sha256": hashlib.sha256(raw).hexdigest(),
    }
    return {"schema": 1, "scheduled_release": release,
            "scenario": scenario_preview(setup, [replay(path) for path in history],
                                         threshold_pct=target.get("surprise_threshold_pct"))}


def verify_training_history(scenario, replays, *, require_training=False):
    """Recompute a seal's fitted ranges when all input versions are available."""
    fitted_fields = ("training_inputs", "pooled_training_inputs", "baseline", "pooled_baseline", "scenarios",
                     "minimum_comparables", "minimum_peer_issuers", "nominal_interval_pct")
    if not all(field in scenario for field in fitted_fields):
        if require_training:
            raise ValueError("Sealed scenario lacks fitted training metadata")
        return
    inputs = [*scenario["training_inputs"], *scenario["pooled_training_inputs"]]
    missing = sorted(set(inputs) - replays.keys())
    if missing:
        if require_training:
            raise ValueError("Missing sealed training versions: " + ", ".join(missing))
        return
    setup = {
        "ticker": scenario["ticker"], "quarter": scenario["quarter"], "benchmark": scenario["benchmark"],
        "cutoff": scenario["cutoff"], "as_of": scenario["cutoff"], "study_cohort": scenario["study_cohort"],
        "observations": {"adjusted_eps_reference": scenario["eps_reference"]},
        "input_sha256": scenario["target_input_sha256"],
    }
    rebuilt = scenario_preview(setup, [replays[digest] for digest in inputs],
                               threshold_pct=scenario.get("surprise_threshold_pct"))
    if any(rebuilt[field] != scenario[field] for field in fitted_fields):
        raise ValueError("Sealed ranges differ from the recorded training replays")


def seal(disk, target, history):
    packet = prepare(Path(target).read_bytes(), history, datetime.now(timezone.utc))
    raw = encode(packet)
    digest = hashlib.sha256(raw).hexdigest()
    payload_key = f"replays/scenario-inputs/{digest}.json"
    disk.put_object(payload_key, raw, "application/json")
    verifier = Path(__file__).with_name("scenario_clock.py").read_bytes()
    verifier_key = f"replays/engines/{hashlib.sha256(verifier).hexdigest()}.py"
    disk.put_object(verifier_key, verifier, "text/x-python")
    command = f"python3 /mnt/archil/{verifier_key} /mnt/archil/{payload_key} {digest}"
    result = disk.exec(command, timeout_seconds=45)
    if result.exit_code:
        raise ValueError("Archil did not seal the scenario before the scheduled release")
    proof = json.loads(result.stdout)
    captured = timestamp(proof["observed_by_archil"])
    if (proof["payload_sha256"] != digest or captured < timestamp(packet["scenario"]["cutoff"])
            or captured >= timestamp(packet["scheduled_release"]["at"])):
        raise ValueError("Archil returned an invalid scenario timestamp")
    receipt = {"schema": 1, "input_path": payload_key, "proof": proof, "packet": packet}
    receipt_raw = encode(receipt)
    receipt_key = f"replays/scenario-seals/{hashlib.sha256(receipt_raw).hexdigest()}.json"
    disk.put_object(receipt_key, receipt_raw, "application/json")
    return {**receipt, "archive_path": receipt_key}

def verify_seal(receipt, disk=None):
    """Check a historical seal's content hashes, clock, and optional Archil copies."""
    packet, proof = receipt["packet"], receipt["proof"]
    scenario = packet["scenario"]
    digest = hashlib.sha256(encode(packet)).hexdigest()
    input_path = f"replays/scenario-inputs/{digest}.json"
    archived = encode({key: value for key, value in receipt.items() if key != "archive_path"})
    archive_path = f"replays/scenario-seals/{hashlib.sha256(archived).hexdigest()}.json"
    if (receipt["schema"] != 1 or packet["schema"] != 1
            or proof["payload_sha256"] != digest or receipt["input_path"] != input_path
            or receipt["archive_path"] != archive_path):
        raise ValueError("Scenario seal hashes do not match")
    if disk is not None:
        if disk.get_object(archive_path) != archived or disk.get_object(input_path) != encode(packet):
            raise ValueError("Scenario seal differs from its copy on Archil")

    observed_at = timestamp(proof["observed_by_archil"])
    earliest = timestamp(scenario["cutoff"])
    if not earliest <= observed_at < timestamp(packet["scheduled_release"]["at"]):
        raise ValueError("Scenario observation is outside its declared capture window")
    return archive_path


def read_seal(disk, digest):
    if not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise ValueError("Scenario seal ID must be a lowercase SHA-256 hash")
    path = f"replays/scenario-seals/{digest}.json"
    raw = disk.get_object(path)
    if hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError("Scenario seal archive hash mismatch")
    receipt = {**json.loads(raw), "archive_path": path}
    verify_seal(receipt, disk=disk)
    return receipt


def micron_eps_highlight(lines, path, prefix, basis):
    pattern = prefix + r" net (income|loss) of \$[0-9,.]+ (?:million|billion), or \$([0-9]+\.[0-9]+) per diluted share"
    figures = [(number, match) for number, line in enumerate(lines, 1)
               for match in re.finditer(pattern, " ".join(line.split()), re.IGNORECASE)]
    if len(figures) != 1:
        return None
    line, match = figures[0]
    amount = ("-" if match[1].casefold() == "loss" else "") + match[2]
    return {"source": "release", "value": amount, "unit": "USD/share", "basis": basis,
            "locator": f"{path}:L{line}"}


def micron_revenue_highlight(lines, path):
    pattern = re.compile(r"^\W*Revenue of \$([0-9,]+(?:\.[0-9]+)?) (million|billion)\b", re.IGNORECASE)
    figures = [(number, match) for number, line in enumerate(lines, 1)
               if (match := pattern.match(" ".join(line.split())))]
    if len(figures) != 1:
        return None
    number, match = figures[0]
    amount = Decimal(match[1].replace(",", ""))
    if match[2].casefold() == "million":
        amount /= 1000
    return {"source": "release", "value": format(amount.normalize(), "f"), "unit": "USD billions",
            "locator": f"{path}:L{number}"}


class MicronReleasePending(ValueError):
    """The watched fiscal quarter has no committed SEC exhibit yet."""


def micron_release_period(quarter, text):
    number, year = quarter.groups()
    ordinal = ("first", "second", "third", "fourth")[int(number) - 1]
    year_end = r"(?: and full year)?" if number == "4" else ""
    return re.search(rf"results for its {ordinal} quarter{year_end} of fiscal {year}, which ended "
                     r"([A-Z][a-z]+ [0-9]{1,2}, [0-9]{4})", text, re.IGNORECASE)


class MicronExhibitMismatch(ValueError):
    """The archived filing does not have an exhibit for the requested period."""


def micron_release_from_archive(receipt, accession, disk):
    """Build a release-only replay from the verified text of one archived SEC exhibit."""
    verify_seal(receipt, disk=disk)
    scenario = receipt["packet"]["scenario"]
    quarter = re.fullmatch(r"Q([1-4]) FY(20[0-9]{2})", scenario["quarter"])
    if scenario["ticker"] != "MU" or quarter is None:
        raise ValueError("Archived earnings extraction requires a Micron seal")
    number, year = quarter.groups()
    filename = f"a{year}q{number}ex991-pressrelease.htm"
    root = "corpus/MU/exhibits"
    if accession is None:
        keys = {item.key for item in disk.list_objects(f"{root}/").objects}
        pattern = rf"{re.escape(root)}/(0000723125-[0-9]{{2}}-[0-9]{{6}})-{re.escape(filename)}\.txt"
        matches = sorted(match[1] for key in keys if (match := re.fullmatch(pattern, key))
                         and f"{root}/{match[1]}.json" in keys)
        if not matches:
            alternatives = []
            for key in sorted(keys):
                candidate = re.fullmatch(rf"{re.escape(root)}/(0000723125-[0-9]{{2}}-[0-9]{{6}})\.json", key)
                if candidate is None:
                    continue
                manifest = json.loads(disk.get_object(key))
                if not manifest.get("accepted_eastern"):
                    continue
                accepted = datetime.fromisoformat(manifest["accepted_eastern"]).replace(tzinfo=ZoneInfo("America/New_York"))
                if accepted <= timestamp(receipt["proof"]["observed_by_archil"]):
                    continue
                if not any(item.get("path") in keys and item.get("type") == "EX-99.1"
                           for item in manifest.get("exhibits", [])):
                    continue
                try:
                    alternatives.append(micron_release_from_archive(receipt, candidate[1], disk))
                except MicronExhibitMismatch:
                    continue
            if len(alternatives) == 1:
                return alternatives[0]
            if alternatives:
                raise ValueError("Multiple archived exhibits match the Micron quarter. Specify an SEC accession.")
            raise MicronReleasePending(f"No committed SEC exhibit found for Micron {scenario['quarter']}")
        if len(matches) != 1:
            raise ValueError("Multiple archived exhibits match the Micron quarter. Specify an SEC accession: " + ", ".join(matches))
        accession, = matches
    if not re.fullmatch(r"0000723125-[0-9]{2}-[0-9]{6}", accession):
        raise ValueError("Expected a Micron SEC accession number")
    base_url = f"https://www.sec.gov/Archives/edgar/data/723125/{accession.replace('-', '')}"
    manifest = json.loads(disk.get_object(f"{root}/{accession}.json"))
    if (manifest["acc"] != accession or manifest["index_url"] != f"{base_url}/{accession}-index.htm"
            or not manifest.get("accepted_eastern")):
        raise ValueError("Expected an archived Micron filing with an SEC acceptance timestamp")
    candidates = []
    for entry in manifest["exhibits"]:
        if entry["type"] != "EX-99.1":
            continue
        target = re.fullmatch(rf"{re.escape(base_url)}/([A-Za-z0-9_.-]+\.html?)", entry["url"], re.IGNORECASE)
        if target and entry["path"] == f"{root}/{accession}-{target[1]}.txt":
            candidates.append(entry)
    matches = [entry for entry in candidates if entry["url"] == f"{base_url}/{filename}"] or candidates
    if len(matches) != 1:
        raise MicronExhibitMismatch("Expected one archived Micron earnings exhibit")
    exhibit, = matches
    url, path = exhibit["url"], exhibit["path"]
    raw = disk.get_object(path)
    if hashlib.sha256(raw).hexdigest() != exhibit["sha256"] or raw.count(b"\n") != exhibit["lines"]:
        raise ValueError("Archived earnings exhibit failed its integrity check")

    lines = raw.decode("utf-8").splitlines()
    text = " ".join(" ".join(lines).split())
    period = micron_release_period(quarter, text)
    if not period:
        raise MicronExhibitMismatch("Archived exhibit does not identify the sealed fiscal quarter")
    annual_heading = re.compile(rf"\bFiscal\s+{year}\s+highlights\b", re.IGNORECASE)
    end = next((index for index, line in enumerate(lines) if annual_heading.search(line)), len(lines))
    highlights = lines[:end]
    adjusted = micron_eps_highlight(highlights, path, r"\bNon-GAAP", "issuer-adjusted-diluted")
    if adjusted is None:
        raise ValueError("Archived exhibit does not contain a unique adjusted diluted EPS highlight")
    observations = {"adjusted_eps": adjusted}
    if gaap := micron_eps_highlight(highlights, path, r"(?<!Non-)\bGAAP", "gaap-diluted"):
        observations["gaap_eps"] = gaap
    if revenue := micron_revenue_highlight(highlights, path):
        observations["revenue"] = revenue
    accepted = datetime.fromisoformat(manifest["accepted_eastern"])
    if accepted.utcoffset() is not None:
        raise ValueError("Expected SEC acceptance in Eastern wall time")
    accepted_at = accepted.replace(tzinfo=ZoneInfo("America/New_York")).isoformat()
    if timestamp(accepted_at) <= timestamp(receipt["proof"]["observed_by_archil"]):
        raise ValueError("The SEC accepted this exhibit before the seal was observed")
    case = {
        "schema": 2, "ticker": "MU", "cik": "0000723125", "quarter": scenario["quarter"],
        "quarter_end": datetime.strptime(period[1], "%B %d, %Y").date().isoformat(),
        "cutoff": scenario["cutoff"], "benchmark": scenario["benchmark"], "study_cohort": scenario["study_cohort"],
        "sources": {"release": {"url": url, "available": accepted_at, "timing_basis": "sec_filing_acceptance",
                                "index_url": manifest["index_url"], "accession": accession, "archive_path": path,
                                "archive_sha256": exhibit["sha256"]}},
        "observations": observations,
    }
    return encode(case)


def complete_market_replay(release_raw, market):
    """Attach dated equity and benchmark closes to a release-only replay."""
    from .replay import closed_weekdays_between, phases

    case = json.loads(release_raw.decode("utf-8-sig"))
    if (case["ticker"], case["benchmark"]) != (market["ticker"], market["benchmark"]):
        raise ValueError("Market receipt issuer or benchmark differs from the release")
    if case.get("market_window") or "after_close" in case["observations"]:
        raise ValueError("Expected a release-only replay")
    if market["window"]["quote_basis"] != "split-adjusted-close" or case["study_cohort"]["price_basis"] != "regular-close-split-adjusted":
        raise ValueError("Market receipt must use the split-adjusted close basis in the replay")

    window = market["window"]
    zones = ZoneInfo("America/New_York")
    first, last = (timestamp(window[field]).astimezone(zones).date().isoformat()
                   for field in ("before_close", "after_close"))
    closed = market["intervening_closed_weekdays"]
    if closed_weekdays_between(first, last, closed) != closed:
        raise ValueError("Market receipt has unexpected closed weekdays")
    if calendar := market["sources"].get("calendar"):
        require_public_source(calendar)
        if calendar["url"] != window["calendar_source"] or calendar["confirmed_closed_dates"] != sorted(closed):
            raise ValueError("Calendar evidence differs from the market window")
        case["sources"]["market_calendar"] = calendar
    for name, group in (("equity_close", "equity"), ("benchmark_close", "benchmark")):
        source = market["sources"][group]
        require_public_source(source)
        case["sources"][name] = dict(source)
    for name, source, unit, field in (
        ("before_close", "equity_close", "USD/share", "before_close"),
        ("after_close", "equity_close", "USD/share", "after_close"),
        ("benchmark_before_close", "benchmark_close", "index points", "before_close"),
        ("benchmark_after_close", "benchmark_close", "index points", "after_close"),
    ):
        price = Decimal(market["source_rows"][name])
        if not price.is_finite() or price <= 0:
            raise ValueError(f"Invalid close for {name}")
        available = timestamp(window[field]).astimezone(zones)
        if source == "equity_close" and (documents := market["sources"]["equity"].get("documents")):
            month = available.date().isoformat()[:7]
            matches = [document for document in documents if document["month"] == month]
            if len(matches) != 1:
                raise ValueError(f"Missing or repeated equity document for {month}")
            document, = matches
            require_public_source(document)
            source = f"equity_close_{month}"
            case["sources"][source] = document
        case["observations"][name] = {
            "source": source, "value": str(price), "unit": unit,
            "available": available.isoformat(), "locator": f"{available.date()} regular close",
        }
    if captured_at := market.get("captured_at"):
        if timestamp(captured_at) < timestamp(window["after_close"]):
            raise ValueError("The market receipt predates its final close")
        case["market_receipt"] = {"captured_at": captured_at, "intervening_closed_weekdays": closed}
    case["market_window"] = window
    # The pre-release market observation can occur after the scenario was sealed.
    case["seal_cutoff"] = case["cutoff"]
    if timestamp(window["before_close"]) > timestamp(case["cutoff"]):
        case["cutoff"] = window["before_close"]
    raw = encode(case)
    phases(raw)
    return raw


def reconcile(receipt, outcome_raw, disk=None, *, release_only=False):
    """Review a sealed scenario against a completed, independently sourced replay."""
    from .replay import evaluate, phases
    from .return_study import comparison_cohort

    archive_path = verify_seal(receipt, disk=disk)
    packet, proof = receipt["packet"], receipt["proof"]
    scenario = packet["scenario"]
    digest = proof["payload_sha256"]
    case = json.loads(outcome_raw.decode("utf-8-sig"))
    release = case["sources"]["release"]
    require_public_source(release)
    checked_release_archive = False
    if (disk is not None and scenario["ticker"] == "MU"
            and release.get("timing_basis") == "sec_filing_acceptance"):
        archived = json.loads(micron_release_from_archive(receipt, release["accession"], disk))
        if (release != archived["sources"]["release"]
                or case["observations"].get("adjusted_eps") != archived["observations"]["adjusted_eps"]
                or any(case["observations"][key] != archived["observations"].get(key)
                       for key in OPTIONAL_RELEASE_FACTS if key in case["observations"])
                or case["quarter_end"] != archived["quarter_end"]):
            raise ValueError("Reported EPS or release metadata differs from the archived SEC exhibit")
        checked_release_archive = True
    observed_at = timestamp(proof["observed_by_archil"])
    if observed_at >= timestamp(release["available"]):
        raise ValueError("Archil did not observe the seal before the actual release")

    completed = evaluate(outcome_raw, release["available"]) if release_only else phases(outcome_raw)[-1]
    if (completed["ticker"], completed["quarter"], completed["benchmark"], comparison_cohort(completed)) != (
        scenario["ticker"], scenario["quarter"], scenario["benchmark"], scenario["study_cohort"],
    ):
        raise ValueError("The outcome issuer, quarter, benchmark or comparison rules differ from the seal")
    actual = completed["observations"].get("adjusted_eps")
    relative_return = completed["metrics"].get("return_vs_benchmark_unrounded_pp")
    if actual is None:
        raise ValueError("The outcome requires reported adjusted EPS")
    if not release_only and (relative_return is None or not completed["market_window"]):
        raise ValueError("The outcome requires a completed market window")
    if timestamp(completed["as_of"]) > datetime.now(timezone.utc):
        raise ValueError("The outcome checkpoint is still in the future")
    if timestamp(actual["available"]) < timestamp(release["available"]):
        raise ValueError("Reported adjusted EPS precedes the actual release")
    reference = scenario["eps_reference"]
    if actual.get("basis") != reference["basis"] or actual["unit"] != reference["unit"]:
        raise ValueError("Reported EPS and the sealed estimate use different bases or units")
    actual_value, reference_value = Decimal(actual["value"]), Decimal(reference["value"])
    difference = actual_value - reference_value
    surprise_pct = difference / reference_value * 100 if reference_value > 0 else None
    threshold = surprise_threshold(scenario.get("surprise_threshold_pct"))
    realized = scenario_bucket(actual_value, reference_value, threshold)
    sample = scenario["scenarios"][realized]
    result = {
        "schema": 1, "ticker": scenario["ticker"], "quarter": scenario["quarter"],
        "seal_path": archive_path, "payload_sha256": digest, "checked_on_archil": disk is not None,
        "observed_by_archil": proof["observed_by_archil"], "actual_release": release,
        "outcome_input_sha256": completed["input_sha256"],
        "sealed_eps_reference": reference, "reported_adjusted_eps": actual,
        "eps_surprise_usd_per_share": str(difference),
        "eps_surprise_pct": str(surprise_pct) if surprise_pct is not None else None,
        "surprise_threshold_pct": scenario.get("surprise_threshold_pct"),
        "realized_scenario": realized,
    }
    if checked_release_archive:
        result["checked_release_archive"] = True
    if release.get("timing_basis") == "sec_filing_acceptance":
        for key, field in OPTIONAL_RELEASE_FACTS.items():
            if fact := completed["observations"].get(key):
                result[field] = fact
    if release_only:
        return {**result, "status": "market_not_evaluated"}
    interval = sample["range_pp"]
    stock_interval = sample.get("stock_range_pct")
    stock_return = completed["metrics"]["stock_return_unrounded_pct"]
    stock_covered = None
    if stock_interval is not None:
        low, high = map(Decimal, stock_interval)
        stock_covered = low <= Decimal(stock_return) <= high
    covered = None
    if interval is not None:
        low, high = map(Decimal, interval)
        covered = low <= Decimal(relative_return) <= high
    if market_receipt := case.get("market_receipt"):
        result["market_evidence"] = {
            **market_receipt,
            "closes": {key: completed["observations"][key] for key in
                       ("before_close", "after_close", "benchmark_before_close", "benchmark_after_close")},
            "documents": {key: source for key, source in case["sources"].items()
                          if key == "market_calendar" or key.startswith(("equity_close", "benchmark_close"))},
        }
    return {
        **result, "sealed_range_pp": interval, "interval_covered": covered,
        "market_window": completed["market_window"], "benchmark": completed["benchmark"],
        "observed_equity_return_pct": completed["metrics"]["close_to_close_return_pct"],
        "observed_equity_return_unrounded_pct": stock_return,
        "sealed_stock_range_pct": stock_interval, "stock_interval_covered": stock_covered,
        "observed_relative_return_pp": relative_return,
    }
