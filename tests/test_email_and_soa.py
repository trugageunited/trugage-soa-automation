import datetime as dt
import shutil
import subprocess

import pytest
from pypdf import PdfReader

from soa import email_body, render
from soa.main import Customer, Invoice

D = dt.date
TODAY = D(2026, 12, 8)
CUST = Customer(id="1", name="Power Transmission & Telecommunication Equipment Factory Company", number="CUS-00003",
                vat="300127581500003", address="8131, Plot No 25, 3rd Industrial City, Jeddah 22772, Saudi Arabia",
                attn="Altaf Ahmed", email="altaf@pte-sa.com", phone="0535696710", terms="Net 30")
INV = [
    Invoice("a", "INV-000090", D(2026, 5, 19), D(2026, 6, 18), 11500.00, 5481.99, "P10365", "SO-000080"),
    Invoice("b", "INV-000112", D(2026, 7, 23), D(2026, 8, 22), 897.00, 897.00, "P10752", "SO-000106"),
    Invoice("c", "INV-000127", D(2026, 8, 29), D(2026, 8, 29), 4082.50, 4082.50, "P10875", "SO-000116"),
    Invoice("d", "INV-000138", D(2026, 10, 1), D(2026, 10, 31), 22248.02, 22248.02, "P10398", "SO-000087"),
]

APPROVED = """Dear Altaf Ahmed,

Greetings from TruGage United Solutions.

Please find attached your Statement of Account as of 08 December 2026. Our records show a total outstanding balance of SAR 32,709.51 (inclusive of 15% VAT), all of which is now past due.

Outstanding Invoices Breakdown:

1. INV-000090 for PO P10365 (due on 18 Jun 2026) for SAR 5,481.99
2. INV-000112 for PO P10752 (due on 22 Aug 2026) for SAR 897.00
3. INV-000127 for PO P10875 (due on 29 Aug 2026) for SAR 4,082.50
4. INV-000138 for PO P10398 (due on 31 Oct 2026) for SAR 22,248.02

Of this, SAR 10,461.49 has been outstanding for more than 90 days, and we would be grateful for your priority attention to these invoices.

For your reference, we have also attached a document pack for each invoice containing the tax invoice, the signed delivery note and your purchase order.

Kindly arrange payment to the following account, quoting the invoice numbers as the payment reference:

Beneficiary: Trugage United Solutions Company
Bank: Saudi Awwal Bank (SAB)
IBAN: SA9045000000262405764001
Account No.: 262405764001

Could you please confirm the expected remittance date for the above invoices, and let us know if any of them are held up on your side (for example pending GRN or approval) so we can assist in clearing them?

If your records differ from this statement, please let us know within 7 days so we can reconcile promptly.

Best regards,
TruGage Accounts
TruGage United Solutions Company
+966 12 268 0595
"""


def test_email_matches_approved_power_transmission_draft():
    assert email_body.subject(32709.51) == \
        "Statement of Account – Outstanding Balance SAR 32,709.51 – TruGage United Solutions"
    assert email_body.as_plain(email_body.paragraphs(CUST, INV, TODAY, True)) == APPROVED


def test_split_email_says_part():
    p = email_body.paragraphs(CUST, INV, TODAY, True, 2, 2)
    assert email_body.subject(1, 2, 2).endswith("(Part 2 of 2)")
    assert "This is email 2 of 2" in email_body.as_plain(p)


def test_partly_overdue_and_no_contact():
    c = Customer(id="2", name="X", attn="")
    inv = [Invoice("e", "INV-1", TODAY, D(2026, 12, 30), 100, 100, "", ""),
           Invoice("f", "INV-2", TODAY, D(2026, 12, 1), 50, 50, "PO9", "")]
    t = email_body.as_plain(email_body.paragraphs(c, inv, TODAY, False))
    assert t.startswith("Dear Accounts Payable Team,")
    assert "of which SAR 50.00 is now past due" in t
    assert "1. INV-1 (due on 30 Dec 2026) for SAR 100.00" in t
    assert "more than 90 days" not in t and "document pack" not in t


def test_html_body_has_bold_heading():
    h = email_body.as_html(email_body.paragraphs(CUST, INV, TODAY, True))
    assert "<b>Outstanding Invoices Breakdown:</b>" in h and "IBAN: SA9045000000262405764001" in h


def test_aging_matches_approved_soa():
    b = render.aging(INV, TODAY)
    assert round(b["b"], 2) == 22248.02 and round(b["d"], 2) == 10461.49 and b["cur"] == b["a"] == b["c"] == 0


@pytest.mark.skipif(not any(shutil.which(c) for c in ("google-chrome", "chromium")), reason="no Chrome")
@pytest.mark.skipif(not shutil.which("pdftotext"), reason="no pdftotext")
def test_soa_pdf_renders(tmp_path):
    pdf = render.html_to_pdf(render.soa_html(CUST, INV, TODAY), tmp_path / "soa.pdf")
    assert len(PdfReader(pdf).pages) == 1
    text = subprocess.run(["pdftotext", "-layout", str(pdf), "-"], capture_output=True, text=True).stdout
    for s in ("STATEMENT OF ACCOUNT", "08 Dec 2026", "CUS-00003", "300127581500003", "INV-000138",
              "SO-000087", "38,727.52", "32,709.51", "10,461.49", "SA9045000000262405764001", "+966 53 569 6710"):
        assert s in text, s
