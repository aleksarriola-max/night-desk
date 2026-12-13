"""Check pinned transcript and prepared remarks receipts against fresh publisher downloads."""
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from nightdesk.transcript import download, receipt_from_bytes

EVIDENCE = {
    "amd_2023_q4_call": ("amd-fy23q4.json", "current_call", "d1io3yog0oux5.cloudfront.net",
                         "/_a1f509c1e220d5c28f1d2dcf24bab29b/amd/db/841/8897/webcast_transcript/",
                         "exceed $3 and 1/2 billion in 2024"),
    "amd_2023_q4_qa": ("amd-fy23q4.json", "call_qa", "d1io3yog0oux5.cloudfront.net",
                         "/_a1f509c1e220d5c28f1d2dcf24bab29b/amd/db/841/8897/webcast_transcript/",
                         "have a supply of more than $3.5 billion"),
    "amd_2024_q1_call": ("amd-fy24q1.json", "current_call", "d1io3yog0oux5.cloudfront.net",
                         "/_a1f509c1e220d5c28f1d2dcf24bab29b/amd/db/841/8898/webcast_transcript/",
                         "expect data center GPU revenue to exceed $4 billion in 2024"),
    "amd_2024_q1_qa": ("amd-fy24q1.json", "call_qa", "d1io3yog0oux5.cloudfront.net",
                         "/_a1f509c1e220d5c28f1d2dcf24bab29b/amd/db/841/8898/webcast_transcript/",
                         "we have supply visibility significantly beyond that"),
    "amd_2024_q2_call": ("amd-fy24q2.json", "current_call", "d1io3yog0oux5.cloudfront.net",
                         "/_a1f509c1e220d5c28f1d2dcf24bab29b/amd/db/841/8899/webcast_transcript/",
                         "expect data center GPU revenue to exceed 4.5 billion in 2024"),
    "amd_2024_q2_qa": ("amd-fy24q2.json", "call_qa", "d1io3yog0oux5.cloudfront.net",
                         "/_a1f509c1e220d5c28f1d2dcf24bab29b/amd/db/841/8899/webcast_transcript/",
                         "the overall supply chain is tight and will remain tight through 2025"),
    "amd_2024_q3_call": ("amd-fy24q3.json", "current_call", "d1io3yog0oux5.cloudfront.net",
                         "/_a1f509c1e220d5c28f1d2dcf24bab29b/amd/db/841/8900/webcast_transcript/",
                         "expect data center GPU revenue to exceed $5 billion in 2024, up from $4 and 1/2 billion we guided in July"),
    "amd_2024_q3_qa": ("amd-fy24q3.json", "call_qa", "d1io3yog0oux5.cloudfront.net",
                       "/_a1f509c1e220d5c28f1d2dcf24bab29b/amd/db/841/8900/webcast_transcript/",
                       "the early traction has been primarily with inference"),
    "amd_2024_q4_call": ("amd-fy24q4.json", "current_call", "d1io3yog0oux5.cloudfront.net",
                         "/_a1f509c1e220d5c28f1d2dcf24bab29b/amd/db/841/9090/webcast_transcript/",
                         "greater than $5 billion of data center AI revenue for the year"),
    "amd_2024_q4_qa": ("amd-fy24q4.json", "call_qa", "d1io3yog0oux5.cloudfront.net",
                         "/_a1f509c1e220d5c28f1d2dcf24bab29b/amd/db/841/9090/webcast_transcript/",
                         "the ramp was steep as we went throughout the year"),
    "amd_q3_call": ("amd-fy25q3.json", "current_call", "d1io3yog0oux5.cloudfront.net",
                    "/_260b459d4dc4564c03c1cd7f8653b1d6/amd/db/841/9182/webcast_transcript/",
                    "Data center segment revenue increased 22% year over year"),
    "amd_q3_qa": ("amd-fy25q3.json", "call_qa", "d1io3yog0oux5.cloudfront.net",
                  "/_260b459d4dc4564c03c1cd7f8653b1d6/amd/db/841/9182/webcast_transcript/",
                  "MI308 revenue in the Q4 guide"),
    "amd_2025_q4_call": ("amd-fy25q4.json", "current_call", "d1io3yog0oux5.cloudfront.net",
                         "/_a1f509c1e220d5c28f1d2dcf24bab29b/amd/db/841/9223/webcast_transcript/",
                         "approximately $390 million in revenue from MI308 sales to China"),
    "amd_2025_q4_qa": ("amd-fy25q4.json", "call_qa", "d1io3yog0oux5.cloudfront.net",
                       "/_a1f509c1e220d5c28f1d2dcf24bab29b/amd/db/841/9223/webcast_transcript/",
                       "forecasting for about $100 million of revenue in Q1"),
    "amd_2026_q2_call": ("amd-fy26q2.json", "current_call", "d1io3yog0oux5.cloudfront.net",
                        "/_a1f509c1e220d5c28f1d2dcf24bab29b/amd/db/841/9237/webcast_transcript/",
                        "deployment of the first gigawatt beginning in the first half of 2027"),
    "amd_2026_q2_qa": ("amd-fy26q2.json", "call_qa", "d1io3yog0oux5.cloudfront.net",
                      "/_a1f509c1e220d5c28f1d2dcf24bab29b/amd/db/841/9237/webcast_transcript/",
                      "it will be much more substantial in Q4"),
    "amd_2026_q3_call": ("amd-fy26q3.json", "current_call", "d1io3yog0oux5.cloudfront.net",
                          "/_a1f509c1e220d5c28f1d2dcf24bab29b/amd/db/841/9247/webcast_transcript/",
                          "Data Center revenue grew 97% year over year"),
    "amd_2026_q3_qa": ("amd-fy26q3.json", "call_qa", "d1io3yog0oux5.cloudfront.net",
                        "/_a1f509c1e220d5c28f1d2dcf24bab29b/amd/db/841/9247/webcast_transcript/",
                        "our Data Center business will be more than 80% of total company revenue"),
    "mu_q3_call": ("mu-fy26q3.json", "current_call", "s25.q4cdn.com",
                   "/621799436/files/doc_events/2026/06/", "we expect EPS to be a record $31.00 per share"),
    "mu_q4_call": ("mu-fy26q4.json", "current_call", "s25.q4cdn.com",
                   "/621799436/files/doc_financials/2026/q4/", "we expect EPS to be $38.15 per share"),
    "nvda_2026_q4_call": ("nvda-fy26q4.json", "current_call", "s201.q4cdn.com",
                         "/141608511/files/doc_financials/2026/q4/",
                         "not assuming any Data Center compute revenue from China in our outlook"),
    "nvda_2026_q4_qa": ("nvda-fy26q4.json", "call_qa", "s201.q4cdn.com",
                       "/141608511/files/doc_financials/2026/q4/",
                       "for a couple quarters, it is going to be very tight"),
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


def main():
    verified, downloads = {}, {}
    for key, (filename, source_key, hostname, prefix, excerpt) in EVIDENCE.items():
        raw = (ROOT / "examples" / filename).read_bytes()
        case = json.loads(raw.decode("utf-8-sig"))
        source = case["sources"][source_key]
        expected = source["receipt"]
        download_key = expected["source"], hostname, prefix
        if download_key not in downloads:
            downloads[download_key] = download(*download_key)
        quarter, year = case["quarter"].split(" FY")
        document_quarter = QUARTER_OVERRIDES.get(key, year + quarter)
        actual = receipt_from_bytes(
            downloads[download_key], expected["source"], expected["available_at"], expected["page"], excerpt,
            publisher_period=(case["ticker"], document_quarter),
        )
        if actual != expected:
            raise SystemExit(f"Publisher transcript or extraction receipt changed for {key}")
        verified[key] = {
            "ticker": case["ticker"],
            "cik": case["cik"],
            "document_fiscal_quarter": document_quarter,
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
