# TruGage monthly Statement of Account run

Runs on GitHub Actions on the **first working day of each month** (Riyadh time, 08:00). When the 1st is a
Friday or Saturday it runs on the Sunday instead.

For every customer with unpaid or partially paid invoices in Zoho Books it:

1. Builds the **SOA PDF** in the approved letterhead layout (`templates/soa.html`).
2. Builds one **invoice pack** per open invoice: the Zoho invoice PDF, then the signed delivery note
   (attached to the invoice), then the customer PO (attached to the sales order), named
   `<Invoice #> for <Customer Name> PO <Customer PO#>.pdf`. A missing document is left out and noted;
   an invoice with neither a delivery note nor a PO gets no pack.
3. **Compresses** any pack over 1.5 MB (Ghostscript, 150 dpi). If one customer's files are still over
   18 MB (Gmail's 25 MB limit counts the encoded size), it compresses again at 110 dpi, and if that is
   still not enough it splits the packs across two or more drafts ("Part 1 of 2").
4. Uploads the SOA and packs to Google Drive: `SOA - Customers / <Customer> / <Mon YYYY>`
   (folders are created when missing; re-runs replace files rather than duplicate them).
5. Creates a **Gmail draft** per customer with the approved chaser email, the SOA and the packs attached,
   CC mohammed.mubeen@trugage.com and accountant@trugage.com. **Nothing is ever sent automatically.**

The run page shows a summary table (outstanding total, files, drafts, and any missing delivery notes or POs),
and keeps all generated files as a download for 30 days.

- First-time setup: [SETUP.md](SETUP.md)
- Per-customer To address or skip: `config/customers.yaml`
- Manual run: Actions > Monthly SOA run > Run workflow (`dry-run` builds files only, `live` does everything)

## Local test

```
pip install -r requirements.txt   # plus ghostscript, poppler-utils and Chrome
pytest -q
```
