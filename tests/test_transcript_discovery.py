from io import BytesIO

from nightdesk import transcript


def test_transcript_index_archive_rejects_changed_content():
    from pathlib import PurePosixPath
    from types import SimpleNamespace

    import pytest
    from nightdesk.archil_io import read_transcript_index, store_transcript_index

    objects = {}
    disk = SimpleNamespace(put_object=lambda path, raw, _: objects.__setitem__(path, raw),
                           get_object=objects.__getitem__)
    observation = {"ticker": "NVDA", "status": "completed", "documents": []}
    path = store_transcript_index(disk, observation)
    digest = PurePosixPath(path).stem
    assert store_transcript_index(disk, observation) == path and len(objects) == 1
    assert read_transcript_index(disk, "NVDA", digest) == {**observation, "archive_path": path}
    objects[path] += b" "
    with pytest.raises(ValueError, match="integrity check"):
        read_transcript_index(disk, "NVDA", digest)


def test_nvidia_discovery_uses_labeled_links_and_does_not_infer_missing_quarters(monkeypatch, capsys):
    import json
    import sys

    from nightdesk.cli import main

    prefix = "https://s201.q4cdn.com/141608511/files/content_files/"
    source = prefix + "NVDA-3Q27-Earnings-Transcript.pdf"
    raw = f"""
      <a href="{source}">Q3 <span>Transcript</span> 2027 <span>(opens in new window)</span></a>
      <a href="{source}">Q3 Transcript 2027</a>
      <a href="{prefix}unverified.pdf">Q4 Audio Webcast 2027</a>
      <a href="{prefix}q2.pdf">Q2 Transcript 2027</a>
      <a href="{prefix}second-q2.pdf">Q2 Transcript 2027</a>
    """.encode()

    def fetch(request, *, limit):
        assert request.full_url == transcript.NVIDIA_RESULTS_INDEX
        return raw, 1

    monkeypatch.setattr(transcript, "fetch_publisher_bytes", fetch)
    newest, older = transcript.discover_nvidia_transcripts()["documents"]
    assert newest["source"] == source and newest["fiscal_quarter"] == "2027Q3"
    assert older["source"] is None and older["status"] == "ambiguous"
    monkeypatch.setattr(sys, "argv", ["nightdesk", "transcript-discover", "--ticker", "NVDA", "--fiscal-quarter", "2027Q4"])
    main()
    assert json.loads(capsys.readouterr().out)["status"] == "unlisted"
    monkeypatch.setattr(transcript, "fetch_publisher_bytes", lambda *args, **kwargs: (b"<main></main>", 1))

    def render(index):
        assert index == transcript.NVIDIA_RESULTS_INDEX
        return raw

    monkeypatch.setattr(transcript, "rendered_nvidia_index", render)
    rendered = transcript.discover_nvidia_transcripts()
    assert rendered["index_representation"] == "rendered_html" and rendered["documents"][0] == newest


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



def test_amd_discovery_retries_temporary_errors_and_preserves_permanent_denials(monkeypatch):
    from urllib.error import HTTPError

    import pytest

    source = "https://d1io3yog0oux5.cloudfront.net/_abc/amd/db/841/9247/webcast_transcript/q3.pdf"
    html = f'<a aria-label="Earnings Webcast Transcript PDF Q3 2026" href="{source}">Transcript</a>'.encode()
    sleeps = []
    monkeypatch.setattr(transcript.time, "sleep", sleeps.append)
    responses = iter([HTTPError(transcript.AMD_RESULTS_INDEX, 429, "Busy", {"Retry-After": "3"}, None),
                      TimeoutError("temporary"), html])

    class Opener:
        def open(self, request, timeout):
            result = next(responses)
            if isinstance(result, Exception):
                raise result
            return BytesIO(result)

    monkeypatch.setattr(transcript, "build_opener", lambda _: Opener())
    result = transcript.discover_amd_transcripts()
    assert result["http_attempts"] == 3
    assert result["documents"][0]["source"] == source
    assert sleeps == [3, 2]

    responses = iter([HTTPError(transcript.AMD_RESULTS_INDEX, 403, "Forbidden", {}, None)])
    with pytest.raises(HTTPError, match="Forbidden"):
        transcript.discover_amd_transcripts()
    assert sleeps == [3, 2]


def test_transcript_pdf_recovers_a_temporary_server_error(monkeypatch):
    from urllib.error import HTTPError

    url = "https://d1io3yog0oux5.cloudfront.net/_abc/amd/db/841/9247/webcast_transcript/q3.pdf"
    responses = iter([HTTPError(url, 503, "Unavailable", {}, None), b"%PDF-test"])
    sleeps = []
    monkeypatch.setattr(transcript.time, "sleep", sleeps.append)

    class Opener:
        def open(self, request, timeout):
            assert request.full_url == url
            response = next(responses)
            if isinstance(response, HTTPError):
                raise response
            return BytesIO(response)

    monkeypatch.setattr(transcript, "build_opener", lambda _: Opener())
    assert transcript.download(*transcript.publisher_target("AMD", url)) == b"%PDF-test"
    assert sleeps == [1]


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
