"""SOA PDF: fill the approved HTML template and print it with headless Chrome."""
import datetime as dt
import html
import re
import shutil
import subprocess
from pathlib import Path

from . import config

money = lambda x: f"{x:,.2f}"
dfmt = lambda d: d.strftime("%d %b %Y")


def fmt_phone(p):
    if not p:
        return ""
    d = re.sub(r"\D", "", p)
    if d.startswith("966"):
        d = d[3:]
    if d.startswith("0"):
        d = d[1:]
    return f"+966 {d[:2]} {d[2:5]} {d[5:]}" if len(d) == 9 else p


def bucket(days_overdue):
    if days_overdue <= 0:
        return "cur"
    if days_overdue <= 30:
        return "a"
    if days_overdue <= 60:
        return "b"
    if days_overdue <= 90:
        return "c"
    return "d"


def aging(invoices, today):
    b = dict(cur=0.0, a=0.0, b=0.0, c=0.0, d=0.0)
    for i in invoices:
        b[bucket((today - i.due_date).days)] += i.balance
    return b


def soa_html(cust, invoices, today: dt.date) -> str:
    tpl = config.TEMPLATE.read_text(encoding="utf-8")
    e = html.escape
    rows, tt, tb = "", 0.0, 0.0
    for i in invoices:
        od = (today - i.due_date).days
        tt += i.total
        tb += i.balance
        rows += (f"<tr><td>{e(i.number)}</td><td>{dfmt(i.date)}</td><td>{e(i.customer_po)}</td>"
                 f"<td>{e(i.sales_order)}</td><td>{dfmt(i.due_date)}</td><td class=\"c\">{max(od, 0)}</td>"
                 f"<td class=\"r\">{money(i.total)}</td><td class=\"r\"><b>{money(i.balance)}</b></td></tr>\n")
    b = aging(invoices, today)
    customer = (f"<b>{e(cust.name)}</b><br>Customer ID: {e(cust.number)}<br>VAT No.: {e(cust.vat)}"
                f"<br>{e(cust.address)}")
    line2 = " · ".join(x for x in [e(cust.email), fmt_phone(cust.phone)] if x)
    contact = (f"Attn: {e(cust.attn or 'Accounts Payable')}<br>" + (f"{line2}<br>" if line2 else "")
               + f"Payment terms: {e(cust.terms)}<br>Total outstanding: <b>SAR {money(tb)}</b>")
    rep = {
        "{{DENSE}}": "dense" if len(invoices) > 8 else "",
        "{{LOGO}}": config.LOGO.resolve().as_uri(),
        "{{DATE}}": dfmt(today),
        "{{CUSTOMER}}": customer, "{{CONTACT}}": contact, "{{ROWS}}": rows,
        "{{TT}}": money(tt), "{{TB}}": money(tb),
        "{{CUR}}": money(b["cur"]), "{{A}}": money(b["a"]), "{{B}}": money(b["b"]),
        "{{C}}": money(b["c"]), "{{D}}": money(b["d"]),
    }
    for k, v in rep.items():
        tpl = tpl.replace(k, v)
    return tpl


def chrome():
    for name in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser"):
        if shutil.which(name):
            return shutil.which(name)
    raise RuntimeError("Chrome/Chromium not found")


def html_to_pdf(html_text: str, pdf_path: Path):
    hp = pdf_path.with_suffix(".html")
    hp.write_text(html_text, encoding="utf-8")
    subprocess.run([chrome(), "--headless", "--no-sandbox", "--disable-gpu", "--no-pdf-header-footer",
                    "--allow-file-access-from-files", f"--print-to-pdf={pdf_path}", hp.resolve().as_uri()],
                   check=True, capture_output=True, timeout=180)
    hp.unlink()
    return pdf_path
