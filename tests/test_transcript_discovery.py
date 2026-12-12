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
