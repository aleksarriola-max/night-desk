from io import BytesIO

from nightdesk import transcript


def test_amd_discovery_keeps_fiscal_identity_and_marks_ambiguous_links(monkeypatch):
    base = "https://d1io3yog0oux5.cloudfront.net/_abc/amd/db/841/9247/webcast_transcript/"
    html = "".join(f'<a aria-label="{label}" href="{base}{pdf}">Transcript</a>' for label, pdf in (
        ("Earnings Webcast Q3 2026 Transcript PDF", "q3.pdf"),
        ("Earnings Webcast Transcript PDF Q3 2026", "q3.pdf"),
        ("Earnings Webcast Transcript PDF FY 2025", "fy.pdf"),
        ("Earnings Webcast FY 2025 Transcript PDF", "another.pdf"),
        ("Earnings Webcast Audio Q2 2026", "audio.pdf"),
    )).encode()

    class Opener:
        def open(self, request, timeout):
            assert request.full_url == transcript.AMD_RESULTS_INDEX
            return BytesIO(html)

    monkeypatch.setattr(transcript, "build_opener", lambda _: Opener())
    latest, older = transcript.discover_amd_transcripts()["documents"]
    assert latest["fiscal_quarter"] == "2026Q3" and latest["source"] == base + "q3.pdf"
    assert older["fiscal_quarter"] == "2025Q4" and older["status"] == "ambiguous"
    assert older["source"] is None and len(older["candidates"]) == 2



def test_amd_cover_quarter_reads_only_title():
    covers = [
        ("AMD Q3 2026 Earnings Call", "2026Q3"),
        ("  \n \nAMD 2Q26 Earnings Call Transcript", "2026Q2"),
        ("2025-02-04 AMD 4Q 2024 Earnings Call", "2024Q4"),
        ("AMD 1Q 2026 Earnings", "2026Q1"),
        ("AMD Fiscal Fourth Quarter and Full Year 2025 Financial Results", "2025Q4"),
        ("AMD Fiscal Third Quarter 2025 Financial Results", "2025Q3"),
        ("AMD Financial Results\nAMD Q3 2026 is mentioned later", None),
    ]
    for cover, expected in covers:
        assert transcript.amd_cover_quarter(cover) == expected



def test_publisher_cover_quarter_requires_matching_issuer_and_unique_title():
    micron = "Micron Technology, Inc.\nFiscal Q4 2026 Earnings Call Prepared Remarks"
    nvidia = "Q3 2027 Earnings Call\nNVIDIA Corp (NVDA US Equity)"
    assert transcript.publisher_cover_quarter("MU", micron) == "2026Q4"
    assert transcript.publisher_cover_quarter("NVDA", nvidia) == "2027Q3"
    assert transcript.publisher_cover_quarter("MU", nvidia) is None
    assert transcript.publisher_cover_quarter("NVDA", nvidia + "\nQ2 2027 Earnings Call") is None
