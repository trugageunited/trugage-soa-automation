from soa import packs
from conftest import blank_pdf


def names(docs):
    return [d["file_name"] for d in docs]


def test_delivery_notes_drop_quotations():
    docs = [{"file_name": "QTM-00089 Quotation.pdf"}, {"file_name": "scan.pdf"}, {"file_name": "DC-000101 Signed.pdf"}]
    assert names(packs.pick_delivery_notes(docs)) == ["DC-000101 Signed.pdf", "scan.pdf"]


def test_po_prefers_matching_po_and_drops_quotes_mtc():
    docs = [{"file_name": "Quotation QTM-0012.pdf"}, {"file_name": "MTC.pdf"},
            {"file_name": "Purchase Order - P10875.pdf"}, {"file_name": "drawing.pdf"}]
    assert names(packs.pick_purchase_orders(docs, "P10875")) == ["Purchase Order - P10875.pdf"]


def test_po_drops_numbered_duplicates():
    docs = [{"file_name": "Purchase Order - P10365.pdf"}, {"file_name": "Purchase Order - P10365 (2).pdf"}]
    assert names(packs.pick_purchase_orders(docs, "P10365")) == ["Purchase Order - P10365.pdf"]


def test_po_single_unnamed_scan_is_kept():
    docs = [{"file_name": "202611101242_0001.pdf"}]
    assert names(packs.pick_purchase_orders(docs, "QDC-PO-026159")) == ["202611101242_0001.pdf"]


def test_po_numeric_match():
    docs = [{"file_name": "Approved PO _ 400002434 - JED.pdf"}, {"file_name": "Offer 55.pdf"}]
    assert names(packs.pick_purchase_orders(docs, "400002434")) == ["Approved PO _ 400002434 - JED.pdf"]


def test_merge_order(tmp_path):
    out = packs.merge([blank_pdf(1), blank_pdf(2), blank_pdf(3)], tmp_path / "x.pdf")
    from pypdf import PdfReader
    assert len(PdfReader(out).pages) == 6


def _file(tmp_path, name, size):
    p = tmp_path / name
    p.write_bytes(b"%PDF-1.4\n" + b"0" * (size - 9))
    return p


def test_fit_single_email_when_under_limit(tmp_path):
    soa = _file(tmp_path, "soa.pdf", 100)
    ps = [_file(tmp_path, f"p{i}.pdf", 300) for i in range(3)]
    assert packs.fit_attachments(soa, ps, limit=1000) == [[soa, *ps]]


def test_fit_splits_in_order_with_soa_first(tmp_path, monkeypatch):
    monkeypatch.setattr(packs, "compress", lambda p, level=1: p.stat().st_size)
    soa = _file(tmp_path, "soa.pdf", 100)
    ps = [_file(tmp_path, f"p{i}.pdf", 400) for i in range(5)]
    groups = packs.fit_attachments(soa, ps, limit=1000)
    assert groups == [[soa, ps[0], ps[1]], [ps[2], ps[3]], [ps[4]]]
    assert all(sum(p.stat().st_size for p in g) <= 1000 for g in groups)


def test_fit_tries_harder_compression_before_splitting(tmp_path, monkeypatch):
    soa = _file(tmp_path, "soa.pdf", 100)
    ps = [_file(tmp_path, f"p{i}.pdf", 600) for i in range(2)]
    def shrink(p, level=1):
        p.write_bytes(b"%PDF-1.4\n" + b"0" * 291)
        return 300
    monkeypatch.setattr(packs, "compress", shrink)
    assert packs.fit_attachments(soa, ps, limit=1000) == [[soa, *ps]]
