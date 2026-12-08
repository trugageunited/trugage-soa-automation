"""Chaser email text, following the approved template (soa-samples/template/chaser-email-template.md)."""
import html

from . import config
from .render import money, dfmt


def subject(total, part=None, parts=None):
    s = f"Statement of Account – Outstanding Balance SAR {money(total)} – TruGage United Solutions"
    return s + (f" (Part {part} of {parts})" if parts and parts > 1 else "")


def paragraphs(cust, invoices, today, has_packs, part=None, parts=None):
    """List of (kind, text): kind is p (paragraph), b (bold heading), li (numbered line), blk (multi-line)."""
    tb = sum(i.balance for i in invoices)
    od = sum(i.balance for i in invoices if (today - i.due_date).days > 0)
    o90 = sum(i.balance for i in invoices if (today - i.due_date).days > 90)
    if abs(od - tb) < 0.005 and tb > 0:
        pastdue = ", all of which is now past due"
    elif od > 0:
        pastdue = f", of which SAR {money(od)} is now past due"
    else:
        pastdue = ""
    out = [("p", f"Dear {cust.attn}," if cust.attn else "Dear Accounts Payable Team,"),
           ("p", "Greetings from TruGage United Solutions.")]
    if parts and parts > 1:
        out.append(("p", f"This is email {part} of {parts}. Because of the size of the attachments, "
                          "the invoice documents are split across {n} emails.".format(n=parts)))
    out += [("p", f"Please find attached your Statement of Account as of {today.strftime('%d %B %Y')}. "
                  f"Our records show a total outstanding balance of SAR {money(tb)} (inclusive of 15% VAT){pastdue}."),
            ("b", "Outstanding Invoices Breakdown:")]
    for n, i in enumerate(invoices, 1):
        po = f" for PO {i.customer_po}" if i.customer_po else ""
        out.append(("li", f"{n}. {i.number}{po} (due on {dfmt(i.due_date)}) for SAR {money(i.balance)}"))
    if o90 > 0:
        out.append(("p", f"Of this, SAR {money(o90)} has been outstanding for more than 90 days, and we would be "
                         "grateful for your priority attention to these invoices."))
    if has_packs:
        out.append(("p", "For your reference, we have also attached a document pack for each invoice containing "
                         "the tax invoice, the signed delivery note and your purchase order."))
    b = config.BANK
    out += [
        ("p", "Kindly arrange payment to the following account, quoting the invoice numbers as the payment reference:"),
        ("blk", f"Beneficiary: {b['beneficiary']}\nBank: {b['bank']}\nIBAN: {b['iban']}\nAccount No.: {b['account']}"),
        ("p", "Could you please confirm the expected remittance date for the above invoices, and let us know if any "
              "of them are held up on your side (for example pending GRN or approval) so we can assist in clearing them?"),
        ("p", "If your records differ from this statement, please let us know within 7 days so we can reconcile promptly."),
        ("blk", "\n".join(config.SIGN_OFF)),
    ]
    return out


def as_plain(paras):
    lines, prev = [], None
    for k, t in paras:
        if not (k == "li" and prev == "li"):
            lines.append("")
        lines.append(t)
        prev = k
    return "\n".join(lines).strip() + "\n"


def as_html(paras):
    e = html.escape
    parts, i = [], 0
    while i < len(paras):
        k, t = paras[i]
        if k == "li":
            items = []
            while i < len(paras) and paras[i][0] == "li":
                items.append(f"<div style=\"margin-left:18px\">{e(paras[i][1])}</div>")
                i += 1
            parts.append("<p>" + "".join(items) + "</p>")
            continue
        body = e(t).replace("\n", "<br>")
        parts.append(f"<p><b>{body}</b></p>" if k == "b" else f"<p>{body}</p>")
        i += 1
    return ("<div style=\"font-family:Calibri,Arial,sans-serif;font-size:11pt;color:#1d1d1f\">"
            + "".join(parts) + "</div>")
