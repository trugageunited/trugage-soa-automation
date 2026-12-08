"""Monthly SOA run.

    python -m soa.main                 # real run: only acts on the first working day of the month
    python -m soa.main --force         # run today regardless of the date
    python -m soa.main --dry-run       # build files into ./out only; no Drive upload, no Gmail drafts
    python -m soa.main --customer CUS-00003   # limit to one or more customers (repeatable)
"""
import argparse
import datetime as dt
import json
import logging
import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml

from . import config, email_body, packs, render
from .schedule import first_working_day, is_run_day
from .zoho import Zoho, custom_field

log = logging.getLogger("soa")
RIYADH = ZoneInfo("Asia/Riyadh")


@dataclass
class Invoice:
    id: str
    number: str
    date: dt.date
    due_date: dt.date
    total: float
    balance: float
    customer_po: str
    sales_order: str
    salesorder_id: str = ""
    documents: list = field(default_factory=list)


@dataclass
class Customer:
    id: str
    name: str
    number: str = ""
    vat: str = ""
    address: str = ""
    attn: str = ""
    email: str = ""
    phone: str = ""
    terms: str = ""
    to: str = ""
    skip: bool = False


def d(s):
    return dt.date.fromisoformat(s[:10])


def safe_name(s):
    return re.sub(r'[\\/:*?"<>|]+', "-", s).strip()


def load_overrides():
    if config.CUSTOMERS_FILE.exists():
        return yaml.safe_load(config.CUSTOMERS_FILE.read_text(encoding="utf-8")) or {}
    return {}


def build_customer(zoho, contact_id, name, sample_invoice, overrides):
    c = zoho.contact(contact_id)
    persons = c.get("contact_persons") or []
    primary = next((p for p in persons if p.get("is_primary_contact")), persons[0] if persons else {})
    ba = c.get("billing_address") or {}
    city = " ".join(x for x in [ba.get("city", ""), ba.get("zip", "")] if x)
    address = ", ".join(x for x in [ba.get("address"), ba.get("street2"), city, ba.get("country")] if x)
    attn = " ".join(x for x in [primary.get("first_name", ""), primary.get("last_name", "")] if x).strip()
    email = primary.get("email") or c.get("email") or ""
    cust = Customer(
        id=contact_id, name=name, number=c.get("contact_number", ""),
        vat=sample_invoice.get("tax_reg_no") or c.get("tax_reg_no") or c.get("vat_reg_no") or "",
        address=address, attn=attn, email=email,
        phone=primary.get("mobile") or primary.get("phone") or c.get("mobile") or c.get("phone") or "",
        terms=c.get("payment_terms_label", ""), to=email,
    )
    ov = overrides.get(cust.number) or overrides.get(name) or {}
    for k in ("to", "attn", "skip"):
        if k in ov:
            setattr(cust, k, ov[k])
    return cust


def build_pack(zoho, inv: Invoice, cust: Customer, outdir: Path):
    dn_docs = packs.pick_delivery_notes(inv.documents)
    po_docs = []
    so_id = inv.salesorder_id or zoho.find_salesorder_id(inv.sales_order)
    if so_id:
        so = zoho.salesorder(so_id)
        po_docs = packs.pick_purchase_orders(so.get("documents") or [], inv.customer_po)
    parts, gaps = [], []
    dn_parts = [packs.to_pdf_bytes(x["file_name"], zoho.invoice_document(inv.id, x["document_id"])) for x in dn_docs]
    po_parts = [packs.to_pdf_bytes(x["file_name"], zoho.salesorder_document(so_id, x["document_id"])) for x in po_docs]
    dn_parts, po_parts = [p for p in dn_parts if p], [p for p in po_parts if p]
    if not dn_parts:
        gaps.append("delivery note")
    if not po_parts:
        gaps.append("PO")
    if not dn_parts and not po_parts:
        return None, gaps
    parts = [zoho.invoice_pdf(inv.id), *dn_parts, *po_parts]
    po = f" PO {inv.customer_po}" if inv.customer_po else ""
    path = outdir / safe_name(f"{inv.number} for {cust.name}{po}.pdf")
    packs.merge(parts, path)
    if path.stat().st_size > config.PACK_TARGET_BYTES:
        packs.compress(path, level=1)
    return path, gaps


def zoho_from_env():
    """Zoho credentials from ZOHO_CREDENTIALS_JSON (same secret as the tusc-database repo) or separate secrets."""
    blob = os.environ.get("ZOHO_CREDENTIALS_JSON", "").strip()
    if blob:
        j = json.loads(blob)
        m = re.search(r"zohoapis\.([a-z.]+)$", (j.get("api_domain") or "").rstrip("/"))
        return Zoho(j["client_id"], j["client_secret"], j["refresh_token"], dc=m.group(1) if m else None)
    missing = [k for k in ("ZOHO_CLIENT_ID", "ZOHO_CLIENT_SECRET", "ZOHO_REFRESH_TOKEN") if not os.environ.get(k)]
    if missing:
        raise SystemExit("Missing Zoho secrets: set ZOHO_CREDENTIALS_JSON, or " + ", ".join(missing))
    return Zoho(os.environ["ZOHO_CLIENT_ID"], os.environ["ZOHO_CLIENT_SECRET"], os.environ["ZOHO_REFRESH_TOKEN"])


def run(args):
    today = dt.datetime.now(RIYADH).date() if not args.date else d(args.date)
    if not (args.force or args.dry_run) and not is_run_day(today):
        log.info("Today (%s) is not the first working day of the month (%s). Nothing to do.",
                 today, first_working_day(today.year, today.month))
        return 0

    zoho = zoho_from_env()
    drive = gmail = None
    if not args.dry_run:
        from .google_api import Drive, Gmail, credentials
        missing = [k for k in ("GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET", "GOOGLE_REFRESH_TOKEN") if not os.environ.get(k)]
        if missing:
            raise SystemExit("Missing Google secrets for a live run: " + ", ".join(missing))
        creds = credentials(os.environ["GOOGLE_CLIENT_ID"], os.environ["GOOGLE_CLIENT_SECRET"],
                            os.environ["GOOGLE_REFRESH_TOKEN"])
        drive, gmail = Drive(creds), Gmail(creds)

    overrides = load_overrides()
    month = today.strftime("%b %Y")
    out_root = Path(args.out)
    raw = [i for i in zoho.open_invoices() if float(i.get("balance") or 0) > 0.004]
    by_cust = {}
    for i in raw:
        by_cust.setdefault(i["customer_id"], []).append(i)
    log.info("%d open invoices across %d customers", len(raw), len(by_cust))

    summary, failures = [], 0
    for cid, rows in sorted(by_cust.items(), key=lambda kv: kv[1][0]["customer_name"]):
        name = rows[0]["customer_name"]
        try:
            full = [zoho.invoice(r["invoice_id"]) for r in rows]
            cust = build_customer(zoho, cid, name, full[0], overrides)
            if args.customer and cust.number not in args.customer and name not in args.customer:
                continue
            if cust.skip:
                summary.append(f"| {name} | skipped (customers.yaml) | | | |")
                continue
            invoices = sorted((Invoice(
                id=f["invoice_id"], number=f["invoice_number"], date=d(f["date"]), due_date=d(f["due_date"]),
                total=float(f["total"]), balance=float(f["balance"]),
                customer_po=custom_field(f, config.CF_CUSTOMER_PO) or f.get("reference_number", "") or "",
                sales_order=custom_field(f, config.CF_SALES_ORDER) or f.get("salesorder_number", "") or "",
                salesorder_id=f.get("salesorder_id", "") or "", documents=f.get("documents") or [],
            ) for f in full), key=lambda i: (i.due_date, i.number))

            outdir = out_root / safe_name(name)
            outdir.mkdir(parents=True, exist_ok=True)
            soa = outdir / safe_name(f"SOA - {name} ({cust.number}) - {today.isoformat()}.pdf")
            render.html_to_pdf(render.soa_html(cust, invoices, today), soa)

            pack_paths, notes = [], []
            for inv in invoices:
                p, gaps = build_pack(zoho, inv, cust, outdir)
                if p:
                    pack_paths.append(p)
                if gaps:
                    notes.append(f"{inv.number}: no {' or '.join(gaps)}" + ("" if p else " (no pack)"))

            groups = packs.fit_attachments(soa, pack_paths)
            total = sum(i.balance for i in invoices)
            drafts = 0
            if drive:
                cf = drive.folder(config.DRIVE_ROOT_FOLDER_ID, name)
                mf = drive.folder(cf, month)
                for p in [soa, *pack_paths]:
                    drive.upload(mf, p)
                for n, g in enumerate(groups, 1):
                    subj = email_body.subject(total, n, len(groups))
                    if gmail.draft_exists(subj, cust.to):
                        notes.append(f"draft {n} already existed, not duplicated")
                        continue
                    paras = email_body.paragraphs(cust, invoices, today, bool(pack_paths), n, len(groups))
                    gmail.create_draft(cust.to, config.CC, subj, email_body.as_plain(paras),
                                       email_body.as_html(paras), g)
                    drafts += 1
            else:
                for n, g in enumerate(groups, 1):
                    paras = email_body.paragraphs(cust, invoices, today, bool(pack_paths), n, len(groups))
                    (outdir / f"email-{n}.txt").write_text(
                        f"To: {cust.to}\nCc: {', '.join(config.CC)}\nSubject: {email_body.subject(total, n, len(groups))}\n"
                        f"Attachments: {', '.join(p.name for p in g)}\n\n{email_body.as_plain(paras)}", encoding="utf-8")
            if not cust.to:
                notes.append("no To address in Zoho or customers.yaml")
            mb = sum(p.stat().st_size for p in [soa, *pack_paths]) / 1048576
            summary.append(f"| {name} | SAR {render.money(total)} | {len(invoices)} inv, {len(pack_paths)} packs, "
                           f"{mb:.1f} MB | {len(groups)} email(s){'' if drive else ' (dry run)'} | {'; '.join(notes)} |")
            log.info("%s: %d invoices, %d packs, %d email(s), %d draft(s) created", name, len(invoices),
                     len(pack_paths), len(groups), drafts)
        except Exception:
            failures += 1
            log.exception("Failed for %s", name)
            summary.append(f"| {name} | FAILED | | | see log |")

    report = ["## SOA run " + today.isoformat(), "",
              "| Customer | Outstanding | Files | Drafts | Notes |", "|---|---|---|---|---|", *summary]
    text = "\n".join(report) + "\n"
    print(text)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(text)
    return 1 if failures else 0


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true", help="run even if today is not the first working day")
    ap.add_argument("--dry-run", action="store_true", help="build files only; no Drive upload or Gmail drafts")
    ap.add_argument("--customer", action="append", help="limit to this customer number or name (repeatable)")
    ap.add_argument("--date", help="statement date YYYY-MM-DD (default: today in Riyadh)")
    ap.add_argument("--out", default="out")
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    return run(args)


if __name__ == "__main__":
    sys.exit(main())
