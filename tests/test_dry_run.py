"""End-to-end dry run against a fake Zoho: files and email text are produced, nothing is uploaded."""
import shutil

import pytest

from conftest import blank_pdf
from soa import main


class FakeZoho:
    def __init__(self, *a, **k):
        pass

    def open_invoices(self):
        return [
            {"invoice_id": "1", "customer_id": "C1", "customer_name": "Acme Co", "balance": 100},
            {"invoice_id": "2", "customer_id": "C1", "customer_name": "Acme Co", "balance": 50},
            {"invoice_id": "3", "customer_id": "C1", "customer_name": "Acme Co", "balance": 0},
        ]

    def invoice(self, iid):
        docs = {"1": [{"document_id": "d1", "file_name": "DC-000001 Signed.pdf"}], "2": []}[iid]
        return {"invoice_id": iid, "invoice_number": f"INV-00000{iid}", "date": "2026-10-01",
                "due_date": "2026-10-31" if iid == "1" else "2026-12-30", "total": 100, "balance": 100 if iid == "1" else 50,
                "cf_customer_po": f"P{iid}00", "cf_sales_order": f"SO-0{iid}", "salesorder_id": f"S{iid}",
                "tax_reg_no": "300000000000003", "documents": docs}

    def contact(self, cid):
        return {"contact_number": "CUS-00099", "payment_terms_label": "Net 30",
                "billing_address": {"address": "1 Road", "city": "Jeddah", "zip": "22222", "country": "Saudi Arabia"},
                "contact_persons": [{"first_name": "Sara", "last_name": "Ali", "email": "sara@acme.test",
                                     "is_primary_contact": True}]}

    def salesorder(self, sid):
        return {"documents": [{"document_id": "p", "file_name": "Quotation.pdf"}]} if sid == "S2" else \
            {"documents": [{"document_id": "p", "file_name": "PO P100.pdf"}]}

    def find_salesorder_id(self, n):
        return None

    def invoice_pdf(self, iid):
        return blank_pdf()

    def invoice_document(self, iid, did):
        return blank_pdf(2)

    def salesorder_document(self, sid, did):
        return blank_pdf()


@pytest.mark.skipif(not shutil.which("google-chrome"), reason="no Chrome")
def test_dry_run(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "Zoho", FakeZoho)
    for k in ("ZOHO_CLIENT_ID", "ZOHO_CLIENT_SECRET", "ZOHO_REFRESH_TOKEN"):
        monkeypatch.setenv(k, "x")
    assert main.main(["--dry-run", "--date", "2026-12-08", "--out", str(tmp_path)]) == 0
    d = tmp_path / "Acme Co"
    names = sorted(p.name for p in d.iterdir())
    assert names == ["INV-000001 for Acme Co PO P100.pdf", "SOA - Acme Co (CUS-00099) - 2026-12-08.pdf", "email-1.txt"]
    t = (d / "email-1.txt").read_text()
    assert t.startswith("To: sara@acme.test\nCc: mohammed.mubeen@trugage.com, accountant@trugage.com\n")
    assert "Dear Sara Ali," in t and "SAR 150.00" in t and "of which SAR 100.00 is now past due" in t
    assert "2. INV-000002 for PO P200 (due on 30 Dec 2026) for SAR 50.00" in t


def test_zoho_credentials_json(monkeypatch):
    seen = {}
    monkeypatch.setattr(main, "Zoho", lambda *a, **k: seen.update(a=a, k=k))
    monkeypatch.setenv("ZOHO_CREDENTIALS_JSON",
                       '{"client_id":"i","client_secret":"s","refresh_token":"r","api_domain":"https://www.zohoapis.com"}')
    main.zoho_from_env()
    assert seen == {"a": ("i", "s", "r"), "k": {"dc": "com"}}


def test_missing_zoho_secrets_message(monkeypatch):
    for k in ("ZOHO_CREDENTIALS_JSON", "ZOHO_CLIENT_ID", "ZOHO_CLIENT_SECRET", "ZOHO_REFRESH_TOKEN"):
        monkeypatch.delenv(k, raising=False)
    with pytest.raises(SystemExit, match="Missing Zoho secrets"):
        main.zoho_from_env()
