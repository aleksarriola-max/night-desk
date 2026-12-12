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
