"""Fixed business settings for the monthly SOA run.

Nothing secret lives here: credentials come from environment variables
(GitHub Actions secrets), see SETUP.md.
"""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE = ROOT / "templates" / "soa.html"
LOGO = ROOT / "assets" / "logo.png"
CUSTOMERS_FILE = ROOT / "config" / "customers.yaml"

# Zoho Books
ZOHO_ORG_ID = os.environ.get("ZOHO_ORG_ID", "900600992")
# Data centre suffix of the Zoho account: "com" (books.zoho.com), "sa" (books.zoho.sa), "eu", "in" ...
ZOHO_DC = os.environ.get("ZOHO_DC", "com").strip() or "com"
CF_CUSTOMER_PO = "cf_customer_po"
CF_SALES_ORDER = "cf_sales_order"

# Google Drive: shared folder "SOA - Customers"
DRIVE_ROOT_FOLDER_ID = os.environ.get("DRIVE_ROOT_FOLDER_ID", "1gmRcwpk9iSe1NIKbLwiVDeq-ZOw3-aiT")

# Gmail
CC = ["mohammed.mubeen@trugage.com", "accountant@trugage.com"]

# Attachments: Gmail's 25 MB limit counts the base64-encoded size (+~37%),
# so keep the raw total of one email's attachments under this.
MAX_EMAIL_ATTACH_BYTES = 18 * 1024 * 1024
# Packs at or below this are left alone; larger ones are recompressed.
PACK_TARGET_BYTES = int(1.5 * 1024 * 1024)

BANK = {
    "beneficiary": "Trugage United Solutions Company",
    "bank": "Saudi Awwal Bank (SAB)",
    "iban": "SA9045000000262405764001",
    "account": "262405764001",
}
SIGN_OFF = ["Best regards,", "TruGage Accounts", "TruGage United Solutions Company", "+966 12 268 0595"]
