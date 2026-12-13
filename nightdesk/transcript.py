"""Verify page-level evidence in authorized publisher transcripts."""
import hashlib
import io
import json
import re
import time
from datetime import datetime, timezone
from html.parser import HTMLParser
from importlib.metadata import version
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .archil_io import store_transcript_receipt
from .replay import timestamp


def transcript_timing_label(receipt):
    return "verified at" if receipt.get("timing_basis") == "verified_at" else "recorded availability"


def transcript_receipt(pdf, source, available_at, page, evidence):
    """Check a locator against the supplied document without redistributing its text."""
    return receipt_from_bytes(Path(pdf).read_bytes(), source, available_at, page, evidence)


class TranscriptIdentityError(ValueError):
    """The downloaded document has no matching fiscal quarter on its cover."""


def amd_cover_quarter(text):
    title = next((" ".join(line.split()) for line in text.splitlines() if line.strip()), "")
    title = re.sub(r"^20[0-9]{2}-[0-9]{2}-[0-9]{2} ", "", title)
    match = re.match(
        r"AMD (?:Fiscal )?(First|Second|Third|Fourth) Quarter(?: and Full Year)? (20[0-9]{2})\b",
        title, flags=re.IGNORECASE,
    )
    if match:
        quarters = ("first", "second", "third", "fourth")
        return f"{match[2]}Q{quarters.index(match[1].lower()) + 1}"
    match = re.match(r"AMD (?:Q([1-4]) (20[0-9]{2})|([1-4])Q\s*(20[0-9]{2}|[0-9]{2}))\b", title, flags=re.IGNORECASE)
    if match:
        quarter, year = match.group(1, 2) if match[1] else match.group(3, 4)
        return f"{'20' if len(year) == 2 else ''}{year}Q{quarter}"
    return None


def publisher_cover_quarter(ticker, text):
    if ticker == "AMD":
        return amd_cover_quarter(text)
    if ticker == "MU":
        issuer = r"Micron Technology, Inc\."
        title = r"Fiscal Q([1-4]) (20[0-9]{2}) Earnings Call Prepared Remarks"
    elif ticker == "NVDA":
        issuer = r"NVIDIA Corp\.? \(NVDA(?: US Equity)? ?\)"
        title = r"Q([1-4]) (20[0-9]{2}) Earnings Call"
    else:
        return None
    lines = {" ".join(line.split()) for line in text.splitlines()}
    if not any(re.fullmatch(issuer, line, re.IGNORECASE) for line in lines):
        return None
    matches = {f"{match[2]}Q{match[1]}" for line in lines
               if (match := re.fullmatch(title, line, re.IGNORECASE))}
    return matches.pop() if len(matches) == 1 else None


def receipt_from_bytes(raw, source, available_at, page, evidence, *, publisher_period=None):
    from pypdf import PdfReader

    url = urlsplit(source)
    if url.scheme != "https" or not url.hostname or url.username or url.password:
        raise ValueError("Transcript source must be an HTTPS URL")
    if page < 1:
        raise ValueError("Transcript page is 1-based")
    available = timestamp(available_at)
    reader = PdfReader(io.BytesIO(raw))
    if page > len(reader.pages):
        raise ValueError(f"Transcript has only {len(reader.pages)} pages")
    if publisher_period is not None:
        ticker, quarter = publisher_period
        if publisher_cover_quarter(ticker, reader.pages[0].extract_text()) != quarter:
            raise TranscriptIdentityError("PDF cover does not match the requested issuer and fiscal quarter")
    text = re.sub(r"\s+", " ", reader.pages[page - 1].extract_text()).strip()
    if not text:
        raise ValueError("No searchable text on this page")
    normalized = re.sub(r"\s+", " ", evidence).strip()
    if not normalized or normalized not in text:
        raise ValueError("The requested evidence was not found on the cited page")
    return {
        "source": source, "available_at": available.isoformat(),
        "page": page, "page_url": url._replace(fragment=f"page={page}").geturl(),
        "pdf_sha256": hashlib.sha256(raw).hexdigest(),
        "page_text_sha256": hashlib.sha256(text.encode()).hexdigest(),
        "matched_text_sha256": hashlib.sha256(normalized.encode()).hexdigest(),
        "extractor": f"pypdf/{version('pypdf')}",
    }


MAX_PDF_BYTES = 12_000_000


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def fetch_publisher_bytes(request, *, limit):
    opener = build_opener(NoRedirect())
    for attempts in range(1, 4):
        delay = 2 ** (attempts - 1)
        try:
            with opener.open(request, timeout=15) as response:
                return response.read(limit + 1), attempts
        except HTTPError as exc:
            if attempts == 3 or exc.code not in (408, 429, 500, 502, 503, 504):
                raise
            retry_after = exc.headers.get("Retry-After") if exc.headers else None
            if retry_after:
                if not retry_after.isdecimal() or int(retry_after) > 5:
                    raise
                delay = max(delay, int(retry_after))
        except (TimeoutError, ConnectionError, URLError):
            if attempts == 3:
                raise
        time.sleep(delay)


def download(url, hostname, prefix):
    parts = urlsplit(url)
    if (parts.scheme != "https" or parts.netloc != hostname or not parts.path.startswith(prefix)
            or not parts.path.lower().endswith(".pdf") or parts.query or parts.fragment):
        raise ValueError("Transcript URL is outside the configured publisher path")
    if hostname == "investor.nvidia.com":
        # The issuer redirects these files to its designated public CDN.
        url = parts._replace(netloc="s201.q4cdn.com", path="/141608511" + parts.path).geturl()
    req = Request(url, headers={"User-Agent": "NightDesk verification/1.0", "Accept": "application/pdf"})
    raw, _ = fetch_publisher_bytes(req, limit=MAX_PDF_BYTES)
    if len(raw) > MAX_PDF_BYTES or not raw.startswith(b"%PDF-"):
        raise ValueError("Source did not return a PDF within the size limit")
    return raw


PUBLISHERS = {
    "AMD": {"d1io3yog0oux5.cloudfront.net": r"/_[a-f0-9]+/amd/db/[0-9]+/[0-9]+/webcast_transcript/"},
    "MU": {"s25.q4cdn.com": r"/621799436/files/(?:doc_financials|doc_events)/"},
    "NVDA": {
        "s201.q4cdn.com": r"/141608511/files/(?:doc_financials|content_files)/",
        "investor.nvidia.com": r"/files/content_files/",
    },
}


def publisher_target(ticker, source):
    parts = urlsplit(source)
    pattern = PUBLISHERS.get(ticker, {}).get(parts.netloc)
    prefix = re.match(pattern, parts.path) if pattern else None
    if not prefix or any(segment in (".", "..") for segment in parts.path.split("/")):
        raise ValueError("Transcript source is outside the issuer's configured publisher paths")
    if not re.fullmatch(r"/[A-Za-z0-9._/+()-]+", parts.path):
        raise ValueError("Transcript source path has unsupported characters")
    if parts.scheme != "https" or not parts.path.lower().endswith(".pdf") or parts.query or parts.fragment:
        raise ValueError("Transcript source must be a direct HTTPS PDF")
    return source, parts.netloc, prefix.group()


def inspect_publisher_document(ticker, quarter, source, evidence):
    """Find a unique publisher page and date it at this successful verification."""
    from pypdf import PdfReader

    if not re.fullmatch(r"[0-9]{4}Q[1-4]", quarter):
        raise ValueError("Fiscal quarter must use YYYYQ1 through YYYYQ4")
    normalized = " ".join(evidence.split())
    if not normalized:
        raise ValueError("Supply a nonempty evidence excerpt")
    raw = download(*publisher_target(ticker, source))
    reader = PdfReader(io.BytesIO(raw))
    if publisher_cover_quarter(ticker, reader.pages[0].extract_text()) != quarter:
        raise TranscriptIdentityError("PDF cover does not match the requested issuer and fiscal quarter")
    matches = [number for number, page in enumerate(reader.pages, 1)
               if normalized in " ".join(page.extract_text().split())]
    if not matches:
        raise ValueError("The requested evidence was not found in the publisher PDF")
    if len(matches) != 1:
        raise ValueError("Evidence is present on multiple pages. Supply a more specific excerpt")
    verified_at = datetime.now(timezone.utc).isoformat()
    return {
        "ticker": ticker, "fiscal_quarter": quarter, "timing_basis": "verified_at",
        "receipt": receipt_from_bytes(raw, source, verified_at, matches[0], normalized),
    }


PINNED_RECEIPT_FIELDS = {"pdf_sha256", "page_text_sha256", "matched_text_sha256"}


def inspected_locator(result, evidence):
    receipt = result["receipt"]
    return {
        "ticker": result["ticker"], "fiscal_quarter": result["fiscal_quarter"],
        "source": receipt["source"], "available_at": receipt["available_at"],
        "page": receipt["page"], "evidence": evidence.strip(),
        "verification": {"timing_basis": "verified_at", **{key: receipt[key] for key in sorted(PINNED_RECEIPT_FIELDS)}},
    }


def read_plan(path):
    rows = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    if not isinstance(rows, list) or not 1 <= len(rows) <= 50:
        raise ValueError("Provide a plan with 1 to 50 transcript locators")
    fields = {"ticker", "fiscal_quarter", "available_at", "page", "evidence"}
    now = datetime.now(timezone.utc)
    for index, row in enumerate(rows, 1):
        if (not isinstance(row, dict) or row.keys() - {"source", "verification"} != fields
                or any(not isinstance(row[key], str) for key in fields - {"page"})
                or type(row["page"]) is not int or row["page"] < 1
                or not row["evidence"].strip()
                or not re.fullmatch(r"[0-9]{4}Q[1-4]", row["fiscal_quarter"])):
            raise ValueError(f"Invalid transcript locator at row {index}")
        if "source" in row:
            if not isinstance(row["source"], str):
                raise ValueError(f"Invalid transcript source at row {index}")
            publisher_target(row["ticker"], row["source"])
        elif row["ticker"] != "AMD":
            raise ValueError(f"Supply a publisher PDF URL at row {index}")
        if "verification" in row:
            pin = row["verification"]
            if (not isinstance(pin, dict)
                    or pin.keys() != PINNED_RECEIPT_FIELDS | {"timing_basis"}
                    or pin["timing_basis"] != "verified_at"
                    or any(not isinstance(pin[key], str) or not re.fullmatch(r"[0-9a-f]{64}", pin[key])
                           for key in PINNED_RECEIPT_FIELDS)):
                raise ValueError(f"Invalid transcript verification pin at row {index}")
        if timestamp(row["available_at"]) > now:
            raise ValueError(f"Transcript availability is in the future at row {index}")
    return rows


def refresh_transcripts(disk, rows, discovery=None):
    """Recheck each locator and save verified receipts. Isolate errors to their source or locator."""
    if discovery is None and any("source" not in row for row in rows):
        try:
            discovery = discover_amd_transcripts()
        except (OSError, ValueError) as exc:
            discovery = {"status": "failed", "error": type(exc).__name__}
    documents = {entry["fiscal_quarter"]: entry for entry in (discovery or {}).get("documents", [])}
    downloads = {}
    results = []
    for index, row in enumerate(rows, 1):
        ticker, quarter, source = row["ticker"], row["fiscal_quarter"], row.get("source")
        result = {"row": index, "ticker": ticker, "fiscal_quarter": quarter,
                  "source": source, "page": row["page"]}
        if source is None:
            entry = documents.get(quarter, {})
            source = entry.get("source")
            if source is None:
                reason = entry.get("status", "unlisted")
                if discovery.get("status") in ("failed", "skipped"):
                    reason = "index_unavailable"
                results.append({**result, "status": "failed", "stage": "discovery", "error": reason})
                continue
            result.update(source=source, index_sha256=discovery["index_sha256"],
                          index_observed_at=discovery["observed_at"])
        if source not in downloads:
            try:
                downloads[source] = download(*publisher_target(ticker, source))
            except HTTPError as exc:
                downloads[source] = f"HTTP {exc.code}"
            except (OSError, ValueError) as exc:
                downloads[source] = type(exc).__name__
        raw = downloads[source]
        if isinstance(raw, str):
            results.append({**result, "status": "failed", "stage": "download", "error": raw})
            continue
        pin = row.get("verification")
        if pin and hashlib.sha256(raw).hexdigest() != pin["pdf_sha256"]:
            results.append({**result, "status": "failed", "stage": "verify", "error": "publisher_pdf_changed"})
            continue
        try:
            receipt = receipt_from_bytes(
                raw, source, row["available_at"], row["page"], row["evidence"],
                publisher_period=(ticker, quarter),
            )
        except Exception as exc:
            results.append({**result, "status": "failed", "stage": "verify", "error": type(exc).__name__})
            continue
        if pin:
            if any(receipt[key] != pin[key] for key in PINNED_RECEIPT_FIELDS):
                results.append({**result, "status": "failed", "stage": "verify", "error": "publisher_locator_changed"})
                continue
            receipt["timing_basis"] = pin["timing_basis"]
        try:
            archive_path = store_transcript_receipt(disk, ticker, quarter, receipt)
        except Exception as exc:
            results.append({**result, "status": "failed", "stage": "archive", "error": type(exc).__name__})
            continue
        results.append({
            **result, "status": "verified", "archive_path": archive_path,
            "evidence_kind": "Prepared remarks" if ticker == "MU" else "Publisher transcript",
            "page_url": receipt["page_url"], "available_at": receipt["available_at"],
            **({"timing_basis": receipt["timing_basis"]} if pin else {}),
        })
    return results


AMD_RESULTS_INDEX = "https://ir.amd.com/financial-information/financial-results"
NVIDIA_RESULTS_INDEX = "https://investor.nvidia.com/financial-info/financial-reports/"
AMD_TRANSCRIPT_LABEL = re.compile(
    r"Earnings Webcast (?:(Q[1-4]|FY) (20[0-9]{2}) Transcript PDF|Transcript PDF (Q[1-4]|FY) (20[0-9]{2}))"
)


class AMDTranscriptIndex(HTMLParser):
    def __init__(self):
        super().__init__()
        self.documents = {}

    def handle_starttag(self, tag, attrs):
        if tag != "a":
            return
        link = dict(attrs)
        label = AMD_TRANSCRIPT_LABEL.fullmatch(link.get("aria-label") or "")
        if not label:
            return
        before, before_year, after, after_year = label.groups()
        period, year = (before, before_year) if before else (after, after_year)
        source = link.get("href") or ""
        publisher_target("AMD", source)
        fiscal_quarter = year + ("Q4" if period == "FY" else period)
        self.documents.setdefault(fiscal_quarter, set()).add(source)


class NvidiaTranscriptIndex(HTMLParser):
    label = re.compile(r"(Q[1-4]) Transcript (20[0-9]{2})(?: \(opens in new window\))?", re.IGNORECASE)

    def __init__(self):
        super().__init__()
        self.documents = {}
        self.href = None
        self.text = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self.href = dict(attrs).get("href")
            self.text = []

    def handle_data(self, data):
        if self.href is not None:
            self.text.append(data)

    def handle_endtag(self, tag):
        if tag != "a" or self.href is None:
            return
        source, self.href = self.href, None
        match = self.label.fullmatch(" ".join("".join(self.text).split()))
        if match:
            publisher_target("NVDA", source)
            quarter, year = match.groups()
            self.documents.setdefault(year + quarter.upper(), set()).add(source)


def rendered_nvidia_index(index):
    try:
        from playwright.sync_api import Error, sync_playwright
    except ImportError as exc:
        raise ValueError("NVIDIA's interactive index requires Playwright with Chromium installed") from exc

    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            page = browser.new_page(user_agent="NightDesk verification/1.0")
            page.goto(index, wait_until="domcontentloaded", timeout=20_000)
            if urlsplit(page.url).netloc != urlsplit(index).netloc:
                raise ValueError("NVIDIA's index redirected outside the investor relations site")
            page.get_by_role("link", name=NvidiaTranscriptIndex.label).first.wait_for(state="attached", timeout=15_000)
            return page.content().encode("utf-8")
    except Error as exc:
        raise ValueError("Unable to render NVIDIA's public transcript index") from exc


def discover_publisher_transcripts(ticker, index, parser, *, render=None):
    request = Request(index, headers={"User-Agent": "NightDesk verification/1.0", "Accept": "text/html"})
    raw, attempts = fetch_publisher_bytes(request, limit=3_000_000)
    if len(raw) > 3_000_000:
        raise ValueError(f"{ticker} publisher index exceeded the size limit")
    parser.feed(raw.decode("utf-8"))
    parser.close()
    index_representation = "http_response"
    if not parser.documents and render is not None:
        raw = render(index)
        if len(raw) > 3_000_000:
            raise ValueError(f"{ticker} rendered publisher index exceeded the size limit")
        parser = type(parser)()
        parser.feed(raw.decode("utf-8"))
        parser.close()
        index_representation = "rendered_html"
    if not parser.documents:
        raise ValueError(f"{ticker} returned no recognized transcript links")
    observed = datetime.now(timezone.utc).isoformat()
    return {"ticker": ticker, "publisher_index": index, "observed_at": observed,
            "http_attempts": attempts,
            "index_sha256": hashlib.sha256(raw).hexdigest(),
            **({"index_representation": index_representation} if render is not None else {}),
            "documents": [{"fiscal_quarter": quarter, "source": next(iter(urls)) if len(urls) == 1 else None,
                           "status": "listed" if len(urls) == 1 else "ambiguous",
                           "candidates": sorted(urls)}
                          for quarter, urls in sorted(parser.documents.items(), reverse=True)]}


def discover_amd_transcripts():
    return discover_publisher_transcripts("AMD", AMD_RESULTS_INDEX, AMDTranscriptIndex())


def discover_nvidia_transcripts():
    return discover_publisher_transcripts("NVDA", NVIDIA_RESULTS_INDEX, NvidiaTranscriptIndex(),
                                          render=rendered_nvidia_index)
