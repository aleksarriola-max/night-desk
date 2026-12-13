"""Verify the pinned EPS references against the publisher's public documents."""
import argparse
import hashlib
import io
import json
import re
import sys
import time
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urldefrag, urlsplit
from urllib.request import Request, urlopen

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
DECIMAL = r"(\d+\.\d+)"
PRIMARY_RETAINED_PATTERNS = {"nvda-fy25q4": rf"The consensus calls for [$]{DECIMAL} in non-GAAP EPS"}
TEXT_PATTERNS = {
    "amd-fy23q4": rf"The consensus estimate for fourth-quarter earnings is pegged at (\d+) cents per share",
    "avgo-fy26q3": rf"Broadcom Inc[.] [(]AVGO[)] EPS [(]exp[.] {DECIMAL}[)]",
    "nvda-fy25q2": rf"consensus expects Nvidia to report EPS of {DECIMAL} per share",
    "amd-fy26q3": rf"consensus mark for third-quarter 2026 earnings is pegged at [$]{DECIMAL} per share",
    "nvda-fy26q2": rf"Q2 EPS is expected at USD {DECIMAL} with revenue",
    "nvda-fy26q4": rf"For Q4, adj\. EPS is forecast at USD {DECIMAL}, revenue",
    "nvda-fy27q1": rf"EPS expected at {DECIMAL}, Revenue at USD 78\.78bln",
    "nvda-fy27q2": rf"For Q2, adj\. EPS is seen at USD {DECIMAL} and revenue",
}


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def source_time(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def download(url, *, context="Consensus source"):
    request = Request(url, headers={"User-Agent": "NightDesk verification/1.0"})
    for attempt in range(3):
        try:
            with urlopen(request, timeout=20) as response:
                if response.geturl() != url:
                    raise ValueError("Unexpected publisher redirect")
                raw = response.read(4_000_001)
            break
        except HTTPError as exc:
            if exc.code not in (502, 503, 504) or attempt == 2:
                print(f"{context} returned HTTP {exc.code}: {url}", file=sys.stderr)
                raise
            print(f"{context} returned HTTP {exc.code}. Retrying {url}.", file=sys.stderr)
            time.sleep(2 ** attempt)
    if len(raw) > 4_000_000:
        raise ValueError("Publisher response exceeded the document size limit")
    return raw


def article_evidence(raw, case_id):
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(raw, "html.parser")
    if case_id == "nvda-fy25q4":
        published = source_time(soup.find("meta", property="article:published_time")["content"])
        modified = source_time(soup.find("meta", property="article:modified_time")["content"])
        if modified < published:
            raise ValueError("Publisher revision precedes publication")
        context = r"NVIDIA reports fiscal Q4 2025 results.*?The consensus calls for \$(\d+\.\d+) in non-GAAP EPS"
        matches = {(match.group(1), match.group()) for paragraph in soup.find_all("p")
                   for match in re.finditer(context, " ".join(paragraph.get_text(" ").split()))}
        [(value, evidence)] = sorted(matches)
        return value, evidence, modified
    published = source_time(soup.find("time")["datetime"])
    table_issuers = {"nvda-fy27q3": ("NVDA", "NVIDIA"), "avgo-fy26q4": ("AVGO", "Broadcom Inc.")}
    if case_id in table_issuers:
        matches = []
        for row in soup.find_all("tr"):
            cells = [cell.get_text(" ", strip=True) for cell in row.find_all("td")]
            if len(cells) >= 6 and tuple(cells[:2]) == table_issuers[case_id]:
                matches.append((cells[5], " ".join(cells)))
    else:
        pattern = TEXT_PATTERNS[case_id]
        matches = [(match.group(1), match.group())
                   for raw_text in soup.stripped_strings
                   for match in re.finditer(pattern, " ".join(raw_text.split()))]
    [(value, evidence)] = sorted(set(matches))
    return article_eps_usd(case_id, value), evidence, published


def article_eps_usd(case_id, value):
    return str(Decimal(value).scaleb(-2)) if case_id == "amd-fy23q4" else value


def weekly_pdf_evidence(raw, page_number, issuer, *, issue_date=None, publisher_stamp=None):
    from pypdf import PdfReader

    pdf = PdfReader(io.BytesIO(raw))
    if issue_date is not None:
        first_page = pdf.pages[0].extract_text()
        edition = re.search(r"(?m)^(\d{1,2})(?:st|nd|rd|th) ([A-Za-z]+ \d{4})\s*$", first_page)
        if edition is None:
            edition = re.search(r"(?m)^Weekly US Earnings Estimates: (\d{1,2})(?:st|nd|rd|th)?"
                                r"-\d{1,2}(?:st|nd|rd|th) ([A-Za-z]+ \d{4})\s*$", first_page)
        if ("Weekly US Earnings Estimates" not in first_page or edition is None
                or datetime.strptime(" ".join(edition.groups()), "%d %B %Y").date() != issue_date):
            raise ValueError("Weekly earnings calendar date differs from the pinned issue")
    page = " ".join(pdf.pages[page_number - 1].extract_text().split())
    # This PDF has overlapping text layers. Match the duplicated row without guessing a value.
    pattern = (rf"{issuer} \S+ \d{{2}}:\d{{2}} \d{{2}}:\d{{2}} {DECIMAL}"
               if issuer in ("AMD Advanced Micro Devices Inc", r"AMD Advanced Micro Devices Inc[.]", "NVDA NVIDIA Corp") else rf"{issuer} .*?{DECIMAL} \1")
    match = re.search(pattern, page)
    created = publisher_stamp if publisher_stamp is not None else pdf.metadata.creation_date
    if created is None or created.utcoffset() is None:
        raise ValueError("Consensus PDF creation timestamp requires a UTC offset")
    return match.group(1), match.group(), created


def retained_article_evidence(case_id, record, url, *, primary=False):
    source = record["source"]
    body_hash = record["body_sha256"]
    evidence = record["matched_text"]
    patterns = PRIMARY_RETAINED_PATTERNS if primary else TEXT_PATTERNS
    pattern = patterns.get(case_id)
    match = re.fullmatch(pattern, evidence) if pattern else None
    if (source != url or not re.fullmatch(r"[0-9a-f]{64}", body_hash) or not match
            or len(evidence.split()) > 25):
        raise ValueError(f"{case_id}: invalid retained consensus extract")
    stamp = source_time(record["document_timestamp"])
    if stamp.utcoffset() is None:
        raise ValueError(f"{case_id}: retained consensus timestamp has no UTC offset")
    return article_eps_usd(case_id, match.group(1)), evidence, stamp


def linked_calendar_publication(raw, url):
    from bs4 import BeautifulSoup

    edition = BeautifulSoup(raw, "html.parser")
    path = urlsplit(url).path
    links = [urlsplit(a["href"]) for a in edition.find_all("a", href=True)]
    if not any(link.scheme == "https" and link.netloc in ("newsquawk.com", "www.newsquawk.com")
               and link.path == path and not link.query and not link.fragment for link in links):
        raise ValueError("Dated publisher article does not link this earnings calendar")
    return source_time(edition.find("time")["datetime"])


def verify(path, captures, retained=None, *, primary=False, retained_primary=None):
    case_raw = path.read_bytes()
    case = json.loads(case_raw.decode("utf-8-sig"))
    rows = case["observations"]
    estimate = rows.get("adjusted_eps_reference") if primary else (
        rows.get("study_eps_reference") or rows.get("adjusted_eps_reference")
    )
    if estimate is None:
        return {"case": path.stem, "input_sha256": digest(case_raw), "status": "unavailable",
                "reason": "no_verified_comparable_eps_reference"}
    source = case["sources"][estimate["source"]]
    url, fragment = urldefrag(source["url"])
    parts = urlsplit(url)
    if primary:
        publisher = "www.interactivebrokers.com"
    elif path.stem == "amd-fy23q4":
        publisher = "finance.yahoo.com"
    elif path.stem == "amd-fy26q3":
        publisher = "www.metatrader.com"
    else:
        publisher = "www.newsquawk.com"
    if parts.scheme != "https" or parts.netloc != publisher:
        raise ValueError("Unexpected consensus publisher")
    pdf_rows = {
        "nvda-fy24q3": (2, "NVDA NVIDIA Corp"),
        "nvda-fy24q4": (2, "NVDA NVIDIA Corp"),
        "nvda-fy25q4": (3, "NVDA NVIDIA Corp"),
        "nvda-fy25q1": (2, "NVDA NVIDIA Corp"),
        "nvda-fy25q3": (1, "NVDA NVIDIA Corp"),
        "nvda-fy26q3": (2, "NVDA NVDA NVIDIA NVIDIA Corp Corp"),
        "avgo-fy26q1": (2, r"AVGO AVGO Broadcom Broadcom Inc[.] Inc[.]"),
        "avgo-fy26q2": (2, r"AVGO AVGO Broadcom Broadcom Inc[.] Inc[.]"),
        "avgo-fy25q1": (3, "AVGO AVGO Broadcom Broadcom Inc Inc"),
        "avgo-fy25q2": (2, "AVGO AVGO Broadcom Broadcom Inc Inc"),
        "avgo-fy25q4": (2, "AVGO AVGO Broadcom Broadcom Inc Inc"),
        "avgo-fy25q3": (2, "AVGO AVGO Broadcom Broadcom Inc Inc"),
        "amd-fy24q3": (2, "AMD Advanced Micro Devices Inc"),
        "amd-fy26q1": (3, r"AMD AMD Advanced Advanced Micro Devices Micro Devices Inc[.] Inc[.]"),
        "amd-fy26q2": (3, r"AMD Advanced Micro Devices Inc[.]"),
        "amd-fy24q1": (4, "AMD Advanced Micro Devices Inc"),
        "amd-fy24q2": (3, "AMD Advanced Micro Devices Inc"),
        "amd-fy24q4": (3, "AMD Advanced Micro Devices Inc"),
        "amd-fy25q1": (3, "AMD AMD Advanced Advanced Micro Devices Micro Devices Inc Inc"),
        "amd-fy25q2": (3, "AMD AMD Advanced Advanced Micro Devices Micro Devices Inc Inc"),
        "amd-fy25q4": (3, r"AMD AMD Advanced Advanced Micro Devices Micro Devices Inc[.] Inc[.]"),
        "amd-fy25q3": (4, "AMD AMD Advanced Advanced Micro Devices Micro Devices Inc Inc"),
    }
    pdf_row = None if primary else pdf_rows.get(path.stem)
    is_pdf = pdf_row is not None
    if is_pdf and fragment != f"page={pdf_row[0]}":
        raise ValueError("Unexpected consensus page")
    available = source_time(source["available"])
    provenance = {}
    if retained is not None:
        if is_pdf:
            raise ValueError("Retained extracts currently support HTML consensus articles")
        value, evidence, stamp = retained_article_evidence(path.stem, retained, source["url"], primary=primary)
        body_sha256 = retained["body_sha256"]
        provenance = {"evidence_mode": "retained_extract", "matched_text": evidence}
    else:
        suffix = "pdf" if is_pdf else "html"
        reference = "primary EPS reference" if primary else "study EPS reference"
        context = f"{path.stem} {reference}"
        raw = ((captures / f"{path.stem}-consensus.{suffix}").read_bytes()
               if captures else download(url, context=context))
        body_sha256 = digest(raw)
        if is_pdf:
            publisher_stamp = None
            if index_url := source.get("publisher_index"):
                index = urlsplit(index_url)
                if index.scheme != "https" or index.netloc != publisher or not index.path.startswith("/headlines/"):
                    raise ValueError("Invalid earnings calendar publisher index")
                index_raw = ((captures / f"{path.stem}-consensus-index.html").read_bytes()
                             if captures else download(index_url, context=f"{context} publisher index"))
                publisher_stamp = linked_calendar_publication(index_raw, url)
                provenance = {"publisher_index": index_url, "publisher_index_sha256": digest(index_raw)}
            dated_calendar = publisher_stamp is not None or path.stem in {
                "avgo-fy26q1", "avgo-fy26q2",
                "nvda-fy24q3", "nvda-fy24q4", "nvda-fy25q4", "avgo-fy25q1", "avgo-fy25q2",
                "amd-fy24q1", "amd-fy24q2", "amd-fy24q4", "amd-fy25q1", "amd-fy25q2", "amd-fy25q4",
            }
            issue_date = available.date() if dated_calendar else None
            value, evidence, stamp = weekly_pdf_evidence(
                raw, *pdf_row, issue_date=issue_date, publisher_stamp=publisher_stamp,
            )
        else:
            value, evidence, stamp = article_evidence(raw, path.stem)
    if is_pdf:
        timestamp_kind = ("publisher_link_before_dated_issue" if "publisher_index" in provenance
                          else "document_creation_before_dated_issue")
        if stamp >= available:
            raise ValueError("PDF creation must predate the recorded issue availability")
    else:
        timestamp_kind = "publisher_revision" if primary else "publisher_publication"
        if stamp != available:
            raise ValueError(f"{path.stem}: published timestamp differs from the pinned case")
    if Decimal(value) != Decimal(estimate["value"]) or available >= source_time(case["cutoff"]):
        raise ValueError(f"{path.stem}: value differs or publication is beyond the cutoff")
    result = {"case": path.stem, "input_sha256": digest(case_raw), "source": source["url"], "eps_usd": value,
            "timestamp_kind": timestamp_kind, "document_timestamp": stamp.isoformat(),
            "available_for_replay": available.isoformat(), "cutoff": case["cutoff"],
            "body_sha256": body_sha256, "matched_evidence_sha256": digest(evidence.encode()), **provenance}
    if path.stem == "nvda-fy25q4" and not primary:
        result["primary_reference"] = verify(path, captures, retained=retained_primary, primary=True)
    return result


def issuer_guidance_receipt(path, sec_receipt):
    raw = path.read_bytes()
    case = json.loads(raw)
    reference = case["observations"]["adjusted_eps_reference"]
    source = case["sources"][reference["source"]]
    report = sec_receipt[path.stem]
    guidance = report["guidance"]
    available = source_time(source["available"])
    if (report["input_sha256"] != digest(raw) or guidance["url"] != source["url"]
            or Decimal(guidance["value"]) != Decimal(reference["value"])
            or source_time(guidance["accepted_at"]) != available
            or available >= source_time(case["cutoff"])):
        raise ValueError("Issuer guidance does not match the replay and cutoff")
    return {"case": path.stem, "input_sha256": digest(raw), "source": source["url"],
            "eps_usd": guidance["value"], "timestamp_kind": "sec_filing_acceptance",
            "document_timestamp": available.isoformat(), "available_for_replay": available.isoformat(),
            "cutoff": case["cutoff"], "body_sha256": guidance["body_sha256"],
            "sec_index_url": guidance["sec_index_url"], "sec_index_sha256": guidance["sec_index_sha256"],
            "matched_evidence_sha256": guidance["matched_evidence_sha256"], "line": guidance["line"]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    inputs = parser.add_mutually_exclusive_group()
    inputs.add_argument("--retained", type=Path, help="recheck approved dated article extracts offline")
    inputs.add_argument("--captures", type=Path, help="recheck previously captured source files")
    parser.add_argument("--sec-receipt", type=Path, help="include issuer guidance verified on Archil")
    args = parser.parse_args()
    cases = sorted([*EXAMPLES.glob("nvda-fy*.json"), *EXAMPLES.glob("amd-fy*.json"), *EXAMPLES.glob("avgo-fy*.json")])
    retained = json.loads(args.retained.read_bytes()) if args.retained else {}
    case_ids = {path.stem for path in cases}
    allowed_extracts = case_ids | {f"{case}:primary" for case in case_ids & PRIMARY_RETAINED_PATTERNS.keys()}
    if retained.keys() - allowed_extracts:
        parser.error("Retained extracts contain an unknown case or reference")
    receipts = [verify(path, args.captures, retained=retained.get(path.stem),
                       retained_primary=retained.get(f"{path.stem}:primary")) for path in cases]
    if args.sec_receipt:
        sec = json.loads(args.sec_receipt.read_text(encoding="utf-8"))
        receipts.extend(issuer_guidance_receipt(path, sec) for path in sorted(EXAMPLES.glob("mu-fy*.json")))
    print(json.dumps(receipts, indent=2))
