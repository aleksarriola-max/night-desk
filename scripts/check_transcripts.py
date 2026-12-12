"""Check pinned transcript and prepared remarks receipts against fresh publisher downloads."""
import hashlib
import json
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from nightdesk.transcript import transcript_receipt

MAX_PDF_BYTES = 12_000_000
EVIDENCE = {
    "amd_2024_q3_call": ("amd-fy24q3.json", "current_call", "d1io3yog0oux5.cloudfront.net",
                         "/_a1f509c1e220d5c28f1d2dcf24bab29b/amd/db/841/8900/webcast_transcript/",
                         "expect data center GPU revenue to exceed $5 billion in 2024, up from $4 and 1/2 billion we guided in July"),
    "amd_2024_q3_qa": ("amd-fy24q3.json", "call_qa", "d1io3yog0oux5.cloudfront.net",
                       "/_a1f509c1e220d5c28f1d2dcf24bab29b/amd/db/841/8900/webcast_transcript/",
                       "the early traction has been primarily with inference"),
    "amd_q3_call": ("amd-fy25q3.json", "current_call", "d1io3yog0oux5.cloudfront.net",
                    "/_260b459d4dc4564c03c1cd7f8653b1d6/amd/db/841/9182/webcast_transcript/",
                    "Data center segment revenue increased 22% year over year"),
    "amd_q3_qa": ("amd-fy25q3.json", "call_qa", "d1io3yog0oux5.cloudfront.net",
                  "/_260b459d4dc4564c03c1cd7f8653b1d6/amd/db/841/9182/webcast_transcript/",
                  "MI308 revenue in the Q4 guide"),
    "mu_q3_call": ("mu-fy26q3.json", "current_call", "s25.q4cdn.com",
                   "/621799436/files/doc_events/2026/06/", "we expect EPS to be a record $31.00 per share"),
    "mu_q4_call": ("mu-fy26q4.json", "current_call", "s25.q4cdn.com",
                   "/621799436/files/doc_financials/2026/q4/", "we expect EPS to be $38.15 per share"),
    "q1_call": ("nvda-fy27q1.json", "current_call", "s201.q4cdn.com",
                "/141608511/files/doc_financials/2027/q1/", "Hyperscale revenue of $38 billion"),
    "q1_qa": ("nvda-fy27q1.json", "call_qa", "s201.q4cdn.com",
              "/141608511/files/doc_financials/2027/q1/", "we should be growing faster than hyperscale CapEx"),
    "q2_call": ("nvda-fy27q2.json", "current_call", "investor.nvidia.com",
                "/files/content_files/", "approximately 70%"),
    "q2_qa": ("nvda-fy27q2.json", "call_qa", "investor.nvidia.com",
              "/files/content_files/", "what gives you the confidence to guide a full year out"),
    "prior_call": ("nvda-fy27q3.json", "prior_call", "investor.nvidia.com", "/files/content_files/", "approximately 70%"),
    "q3_qa": ("nvda-fy27q3.json", "call_qa", "s201.q4cdn.com",
              "/141608511/files/content_files/", "next year outlook for 75% growth"),
    "current_call": ("nvda-fy27q3.json", "current_call", "s201.q4cdn.com", "/141608511/files/content_files/", "75% growth"),
}


# A prior-call source refers to a different fiscal quarter than its replay.
QUARTER_OVERRIDES = {"prior_call": "2027Q2"}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def download(url, hostname, prefix):
    parts = urlsplit(url)
    if (parts.scheme != "https" or parts.netloc != hostname or not parts.path.startswith(prefix)
            or not parts.path.lower().endswith(".pdf") or parts.query or parts.fragment):
        raise ValueError("Transcript URL is outside the configured publisher path")
    if hostname == "investor.nvidia.com":
        # The issuer redirects these files to its designated public CDN.
        url = parts._replace(netloc="s201.q4cdn.com", path="/141608511" + parts.path).geturl()
    req = Request(url, headers={"User-Agent": "NightDesk verification/1.0", "Accept": "application/pdf"})
    with build_opener(NoRedirect()).open(req, timeout=30) as response:
        raw = response.read(MAX_PDF_BYTES + 1)
    if len(raw) > MAX_PDF_BYTES or not raw.startswith(b"%PDF-"):
        raise ValueError("Source did not return a PDF within the size limit")
    return raw


def main():
    verified, downloads = {}, {}
    with tempfile.TemporaryDirectory() as temp:
        for key, (filename, source_key, hostname, prefix, excerpt) in EVIDENCE.items():
            raw = (ROOT / "examples" / filename).read_bytes()
            case = json.loads(raw.decode("utf-8-sig"))
            source = case["sources"][source_key]
            expected = source["receipt"]
            download_key = expected["source"], hostname, prefix
            if download_key not in downloads:
                pdf = Path(temp) / f"{key}.pdf"
                pdf.write_bytes(download(*download_key))
                downloads[download_key] = pdf
            pdf = downloads[download_key]
            actual = transcript_receipt(pdf, expected["source"], expected["available_at"], expected["page"], excerpt)
            if actual != expected:
                raise SystemExit(f"Publisher transcript or extraction receipt changed for {key}")
            quarter, year = case["quarter"].split(" FY")
            verified[key] = {
                "ticker": case["ticker"],
                "cik": case["cik"],
                "document_fiscal_quarter": QUARTER_OVERRIDES.get(key, year + quarter),
                "case": Path(filename).stem,
                "input_sha256": hashlib.sha256(raw).hexdigest(),
                "source_key": source_key,
                "receipt": actual,
            }
            if "timing" in source:
                verified[key]["timing"] = source["timing"]
    print(json.dumps(verified, indent=2))


if __name__ == "__main__":
    main()
