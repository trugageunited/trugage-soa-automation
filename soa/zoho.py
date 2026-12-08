"""Zoho Books API v3 client: open invoices, customers and attachment downloads."""
import time

import requests

from . import config


class Zoho:
    def __init__(self, client_id, client_secret, refresh_token, dc=None, org_id=None):
        self.dc = dc or config.ZOHO_DC
        self.org_id = org_id or config.ZOHO_ORG_ID
        self.api = f"https://www.zohoapis.{self.dc}/books/v3"
        self._cred = (client_id, client_secret, refresh_token)
        self._token = None
        self.s = requests.Session()

    # -- auth -------------------------------------------------------------
    def _refresh(self):
        cid, sec, rt = self._cred
        r = requests.post(
            f"https://accounts.zoho.{self.dc}/oauth/v2/token",
            data={"refresh_token": rt, "client_id": cid, "client_secret": sec,
                  "grant_type": "refresh_token"},
            timeout=60,
        )
        r.raise_for_status()
        j = r.json()
        if "access_token" not in j:
            raise RuntimeError(f"Zoho token refresh failed: {j.get('error', 'unknown error')}")
        self._token = j["access_token"]

    def _get(self, path, params=None, raw=False):
        if not self._token:
            self._refresh()
        p = {"organization_id": self.org_id, **(params or {})}
        for attempt in range(5):
            r = self.s.get(f"{self.api}{path}", params=p, timeout=120,
                           headers={"Authorization": f"Zoho-oauthtoken {self._token}"})
            if r.status_code == 401 and attempt == 0:
                self._refresh()
                continue
            if r.status_code == 429 or r.status_code >= 500:
                time.sleep(2 ** attempt * 3)
                continue
            r.raise_for_status()
            return r if raw else r.json()
        r.raise_for_status()

    # -- data -------------------------------------------------------------
    def open_invoices(self):
        """All unpaid and partially paid invoices (Status.Unpaid covers both)."""
        out, page = [], 1
        while True:
            j = self._get("/invoices", {"filter_by": "Status.Unpaid", "page": page, "per_page": 200})
            out += j.get("invoices", [])
            if not j.get("page_context", {}).get("has_more_page"):
                return out
            page += 1

    def invoice(self, invoice_id):
        return self._get(f"/invoices/{invoice_id}")["invoice"]

    def contact(self, contact_id):
        return self._get(f"/contacts/{contact_id}")["contact"]

    def salesorder(self, salesorder_id):
        return self._get(f"/salesorders/{salesorder_id}")["salesorder"]

    def find_salesorder_id(self, number):
        if not number:
            return None
        j = self._get("/salesorders", {"salesorder_number": number})
        for so in j.get("salesorders", []):
            if so.get("salesorder_number") == number:
                return so["salesorder_id"]
        return None

    def invoice_pdf(self, invoice_id) -> bytes:
        return self._get(f"/invoices/{invoice_id}", {"accept": "pdf"}, raw=True).content

    def invoice_document(self, invoice_id, document_id) -> bytes:
        return self._get(f"/invoices/{invoice_id}/documents/{document_id}", raw=True).content

    def salesorder_document(self, salesorder_id, document_id) -> bytes:
        return self._get(f"/salesorders/{salesorder_id}/documents/{document_id}", raw=True).content


def custom_field(obj, api_name):
    """Read a custom field from either the flat cf_* key or the custom_fields list."""
    if obj.get(api_name):
        return str(obj[api_name]).strip()
    for cf in obj.get("custom_fields") or []:
        if cf.get("api_name") == api_name or cf.get("placeholder") == api_name:
            return str(cf.get("value") or "").strip()
    return ""
