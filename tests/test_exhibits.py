from pathlib import Path

import nd_engine as engine
import nd_filings as filings


def test_archived_exhibit_is_pinned_and_repeatable(monkeypatch):
    accession = "0001045810-26-000088"
    root = "https://www.sec.gov/Archives/edgar/data/1045810/000104581026000088"
    index = root + f"/{accession}-index.htm"
    release = root + "/q3fy27pr.htm"
    table = b"""<div><div class="infoHead">Accepted</div><div class="info">2026-11-17 16:20:51</div></div><table summary="Document Format Files">
      <tr><td>2</td><td>Release</td><td><a href="q3fy27pr.htm">release</a></td><td>EX-99.1</td></tr>
      <tr><td>3</td><td>Other</td><td><a href="https://other.example/doc.htm">other</a></td><td>EX-99.2</td></tr>
    </table>"""
    documents = {index: table, release: b"<p>Reported diluted earnings per share: $2.70.</p>"}
    fetched = []

    def get(url):
        fetched.append(url)
        return documents[url]

    monkeypatch.setattr(filings, "get", get)
    entry = {"acc": accession, "filed": "2026-11-17", "url": root + "/nvda.htm"}
    filings.archive_earnings_exhibits("NVDA", entry)
    filings.archive_earnings_exhibits("NVDA", entry)
    assert fetched == [index, release]
    manifest = filings.jload(filings.p("corpus", "NVDA", "exhibits", accession + ".json"))
    assert manifest["accepted_eastern"] == "2026-11-17T16:20:51"
    assert manifest["index_sha256"] == filings.sha(table)
    [item] = manifest["exhibits"]
    archived = Path(filings.p(item["path"])).read_bytes()
    assert item["type"] == "EX-99.1" and item["url"] == release
    assert b"$2.70" in archived
    assert item["sha256"] == filings.sha(archived)

    assert engine.verify_all()["earnings_exhibits"] == {"verified": 1, "errors": []}
    path = Path(filings.p(item["path"]))
    path.write_bytes(archived.replace(b"$2.70", b"$2.17"))
    report = engine.verify_all()
    assert not report["ok"]
    assert report["earnings_exhibits"]["errors"] == [
        {"path": item["path"], "reason": "archive hash or line count changed"},
    ]
    path.unlink()
    assert engine.verify_all()["earnings_exhibits"]["errors"][0]["reason"] == "archive missing or unreadable"
