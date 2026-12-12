"""Reproducible page-level evidence receipts for user-supplied transcripts."""
import hashlib
import io
import re
from importlib.metadata import version
from pathlib import Path
from urllib.parse import urlsplit

from .replay import timestamp


def transcript_receipt(pdf, source, available_at, page, evidence):
    """Check a locator against the supplied document without redistributing its text."""
    from pypdf import PdfReader

    url = urlsplit(source)
    if url.scheme != "https" or not url.hostname or url.username or url.password:
        raise ValueError("Transcript source must be an HTTPS URL")
    if page < 1:
        raise ValueError("Transcript page is 1-based")
    available = timestamp(available_at)
    raw = Path(pdf).read_bytes()
    reader = PdfReader(io.BytesIO(raw))
    if page > len(reader.pages):
        raise ValueError(f"Transcript has only {len(reader.pages)} pages")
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
