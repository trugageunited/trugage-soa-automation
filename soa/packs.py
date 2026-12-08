"""Invoice packs: pick source documents, merge, compress, and split across emails."""
import io
import logging
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from pypdf import PdfReader, PdfWriter

from . import config

log = logging.getLogger(__name__)

PDF_EXT = {".pdf"}
IMG_EXT = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".bmp"}

NOT_A_DN = re.compile(r"quot|offer|proforma", re.I)
NOT_A_PO = re.compile(r"quot|offer|proforma|\bmtc\b|certificate|compliance|test report|datasheet|data sheet", re.I)
LOOKS_LIKE_DN = re.compile(r"\bD[NC]\b|D[NC][-_ ]?\d|deliver|signed|confirmation", re.I)
LOOKS_LIKE_PO = re.compile(r"\bP\.?O\b|PO[-_ ]?\d|purchase order|\border\b", re.I)


def _alnum(s):
    return re.sub(r"[^0-9a-z]", "", (s or "").lower())


def pick_delivery_notes(documents):
    """Delivery notes are the invoice's attachments, minus quotations/offers.
    Files that look like a DN come first."""
    docs = [d for d in documents if not NOT_A_DN.search(d.get("file_name", ""))]
    return sorted(docs, key=lambda d: 0 if LOOKS_LIKE_DN.search(d.get("file_name", "")) else 1)


def pick_purchase_orders(documents, customer_po=""):
    """The PO is the sales order's attachment. Prefer files naming the PO number
    or saying PO/order; otherwise keep whatever is left after dropping quotes/MTCs."""
    docs = [d for d in documents if not NOT_A_PO.search(d.get("file_name", ""))]
    po = _alnum(customer_po)
    preferred = [d for d in docs
                 if (po and len(po) >= 4 and po in _alnum(d.get("file_name")))
                 or LOOKS_LIKE_PO.search(d.get("file_name", ""))]
    chosen = preferred or docs
    # Drop exact duplicate names like "Purchase Order - P10365 (2).pdf"
    seen, out = set(), []
    for d in chosen:
        key = re.sub(r"\s*\(\d+\)(?=\.\w+$)", "", d.get("file_name", "")).lower()
        if key not in seen:
            seen.add(key)
            out.append(d)
    return out


def to_pdf_bytes(name: str, data: bytes):
    """Return PDF bytes for a PDF or image attachment, or None if unsupported."""
    ext = Path(name).suffix.lower()
    if ext in PDF_EXT or data[:5] == b"%PDF-":
        return data
    if ext in IMG_EXT:
        import img2pdf
        from PIL import Image
        img = Image.open(io.BytesIO(data))
        if img.mode in ("RGBA", "P", "LA"):
            buf = io.BytesIO()
            img.convert("RGB").save(buf, "JPEG", quality=85)
            data = buf.getvalue()
        return img2pdf.convert(data)
    log.warning("Skipping attachment %s: not a PDF or image", name)
    return None


def merge(parts, out_path: Path):
    """parts: list of PDF bytes, in order (invoice, delivery note(s), PO)."""
    w = PdfWriter()
    for b in parts:
        try:
            w.append(PdfReader(io.BytesIO(b)))
        except Exception as e:  # damaged attachment: skip it, keep the rest
            log.warning("Could not read a PDF part for %s: %s", out_path.name, e)
    with open(out_path, "wb") as f:
        w.write(f)
    return out_path


# Compression levels: image resolution in dpi. Level 1 keeps scans crisp; level 2 is the fallback.
LEVELS = {1: 150, 2: 110}


def compress(path: Path, level: int = 1) -> int:
    """Recompress a PDF in place with Ghostscript; keep it only if smaller. Returns new size."""
    gs = shutil.which("gs")
    before = path.stat().st_size
    if not gs:
        log.warning("Ghostscript not installed; %s left uncompressed", path.name)
        return before
    dpi = LEVELS[level]
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td) / "c.pdf"
        cmd = [gs, "-q", "-dNOPAUSE", "-dBATCH", "-dSAFER", "-sDEVICE=pdfwrite",
               "-dCompatibilityLevel=1.5", "-dPDFSETTINGS=/ebook",
               "-dDetectDuplicateImages=true", "-dCompressFonts=true",
               "-dDownsampleColorImages=true", "-dColorImageDownsampleType=/Bicubic",
               f"-dColorImageResolution={dpi}",
               "-dDownsampleGrayImages=true", "-dGrayImageDownsampleType=/Bicubic",
               f"-dGrayImageResolution={dpi}",
               "-dDownsampleMonoImages=true", f"-dMonoImageResolution={dpi * 2}",
               f"-sOutputFile={tmp}", str(path)]
        r = subprocess.run(cmd, capture_output=True, timeout=600)
        if r.returncode == 0 and tmp.exists() and 0 < tmp.stat().st_size < before:
            shutil.move(str(tmp), path)
    return path.stat().st_size


def fit_attachments(soa: Path, packs: list, limit: int = config.MAX_EMAIL_ATTACH_BYTES):
    """Make one customer's attachments fit Gmail.

    1. Packs over PACK_TARGET_BYTES are compressed at level 1 (done when built).
    2. If SOA + packs are still over the limit, every pack is compressed at level 2.
    3. If still over, packs are split across several drafts, the SOA going in the first.
    Returns a list of attachment lists, one per draft, packs kept in invoice order.
    """
    size = lambda p: p.stat().st_size
    if size(soa) + sum(map(size, packs)) > limit:
        for p in packs:
            compress(p, level=2)
    if size(soa) + sum(map(size, packs)) <= limit:
        return [[soa, *packs]]
    groups, cur, cur_size = [], [soa], size(soa)
    for p in packs:  # in order; start a new draft when the next pack won't fit
        if cur_size + size(p) > limit and len(cur) > (1 if not groups else 0):
            groups.append(cur)
            cur, cur_size = [], 0
        cur.append(p)
        cur_size += size(p)
    groups.append(cur)
    for g in groups:
        if sum(map(size, g)) > limit:
            log.warning("A single draft is still over the limit (%s): Gmail may turn it into a Drive link",
                        ", ".join(p.name for p in g))
    return groups
