from pathlib import Path

import pytest

from nightdesk.transcript import transcript_receipt

pypdf = pytest.importorskip("pypdf")
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject


def test_transcript_receipt_checks_only_requested_page(tmp_path):
    pdf = tmp_path / "synthetic.pdf"
    writer = pypdf.PdfWriter()
    first = writer.add_blank_page(width=400, height=200)
    writer.add_blank_page(width=400, height=200)
    font = DictionaryObject({
        NameObject("/Type"): NameObject("/Font"),
        NameObject("/Subtype"): NameObject("/Type1"),
        NameObject("/BaseFont"): NameObject("/Helvetica"),
    })
    first[NameObject("/Resources")] = DictionaryObject({
        NameObject("/Font"): DictionaryObject({NameObject("/F1"): font}),
    })
    content = DecodedStreamObject()
    content.set_data(b"BT /F1 10 Tf 20 100 Td (Growth outlook 75 percent) Tj ET")
    first[NameObject("/Contents")] = writer._add_object(content)
    writer.write(pdf)

    source = "https://example.org/call.pdf"
    time = "2026-11-19T00:00:00-05:00"
    result = transcript_receipt(pdf, source, time, 1, "Growth outlook 75 percent")
    assert result["page_url"] == source + "#page=1"
    assert result == transcript_receipt(Path(pdf), source, time, 1, "Growth outlook 75 percent")
    assert "Growth outlook" not in str(result)
    with pytest.raises(ValueError, match="No searchable text"):
        transcript_receipt(pdf, source, time, 2, "Growth outlook 75 percent")
    with pytest.raises(ValueError, match="not found"):
        transcript_receipt(pdf, source, time, 1, "Growth outlook 78 percent")


def test_archil_transcript_registration_is_idempotent_and_visible_in_packet():
    import nd_engine
    import nd_common
    from helpers import watch
    from nightdesk.archil_io import store_transcript_receipt

    class MountedDisk:
        def put_object(self, key, content, media_type):
            path = Path(nd_common.p(key))
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)

    watch("NVDA")
    receipt = {"available_at": "2026-11-19T00:00:00-05:00", "page": 8,
               "page_url": "https://example.org/call.pdf#page=8", "pdf_sha256": "a" * 64}
    disk = MountedDisk()
    key = store_transcript_receipt(disk, "nvda", "2027Q3", receipt)
    assert key == store_transcript_receipt(disk, "NVDA", "2027Q3", receipt)
    [item] = nd_engine.packet("NVDA")["transcript_receipts"]
    assert item["receipt"] == receipt and item["path"] == key
    assert item["fiscal_quarter"] == "2027Q3"
    path = Path(nd_common.p(key))
    path.write_bytes(path.read_bytes() + b" ")
    assert nd_engine.packet("NVDA")["transcript_receipts"] == []
