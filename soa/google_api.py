"""Google Drive (folders + uploads) and Gmail (drafts) with a stored OAuth refresh token."""
import base64
import logging
import mimetypes
from email.message import EmailMessage

from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload, MediaInMemoryUpload

log = logging.getLogger(__name__)

SCOPES = ["https://www.googleapis.com/auth/drive", "https://www.googleapis.com/auth/gmail.compose"]
FOLDER = "application/vnd.google-apps.folder"


def credentials(client_id, client_secret, refresh_token):
    return Credentials(None, refresh_token=refresh_token, client_id=client_id, client_secret=client_secret,
                       token_uri="https://oauth2.googleapis.com/token", scopes=SCOPES)


def _q(s):
    return s.replace("\\", "\\\\").replace("'", "\\'")


class Drive:
    ALL = dict(supportsAllDrives=True)

    def __init__(self, creds):
        self.svc = build("drive", "v3", credentials=creds, cache_discovery=False)

    def _find(self, parent, name, folder=None):
        q = f"'{parent}' in parents and name = '{_q(name)}' and trashed = false"
        if folder is True:
            q += f" and mimeType = '{FOLDER}'"
        elif folder is False:
            q += f" and mimeType != '{FOLDER}'"
        r = self.svc.files().list(q=q, fields="files(id,name,webViewLink)", includeItemsFromAllDrives=True,
                                  corpora="allDrives", **self.ALL).execute()
        return (r.get("files") or [None])[0]

    def folder(self, parent, name):
        """Find or create a folder under parent."""
        f = self._find(parent, name, folder=True)
        if f:
            return f["id"]
        f = self.svc.files().create(body={"name": name, "mimeType": FOLDER, "parents": [parent]},
                                    fields="id", **self.ALL).execute()
        log.info("Created Drive folder %s", name)
        return f["id"]

    def upload(self, parent, path):
        """Upload a file, replacing the content of a same-named file so re-runs don't duplicate."""
        media = MediaFileUpload(str(path), mimetype="application/pdf", resumable=True)
        existing = self._find(parent, path.name, folder=False)
        if existing:
            f = self.svc.files().update(fileId=existing["id"], media_body=media, fields="id,webViewLink",
                                        **self.ALL).execute()
        else:
            f = self.svc.files().create(body={"name": path.name, "parents": [parent]}, media_body=media,
                                        fields="id,webViewLink", **self.ALL).execute()
        return f


class Gmail:
    def __init__(self, creds):
        self.svc = build("gmail", "v1", credentials=creds, cache_discovery=False)

    def draft_exists(self, subject, to):
        q = f'in:drafts subject:"{subject}"'
        r = self.svc.users().drafts().list(userId="me", q=q, maxResults=20).execute()
        for d in r.get("drafts", []):
            m = self.svc.users().messages().get(userId="me", id=d["message"]["id"], format="metadata",
                                                metadataHeaders=["Subject", "To"]).execute()
            h = {x["name"].lower(): x["value"] for x in m["payload"].get("headers", [])}
            if h.get("subject") == subject and (h.get("to") or "") == (to or ""):
                return True
        return False

    def create_draft(self, to, cc, subject, text, html_body, attachments):
        msg = EmailMessage()
        if to:
            msg["To"] = to
        msg["Cc"] = ", ".join(cc)
        msg["Subject"] = subject
        msg.set_content(text)
        msg.add_alternative(html_body, subtype="html")
        for p in attachments:
            ctype = mimetypes.guess_type(p.name)[0] or "application/pdf"
            maintype, subtype = ctype.split("/", 1)
            msg.add_attachment(p.read_bytes(), maintype=maintype, subtype=subtype, filename=p.name)
        raw = msg.as_bytes()
        # Media upload accepts messages up to 35 MB (the JSON 'raw' route is much smaller).
        media = MediaInMemoryUpload(raw, mimetype="message/rfc822", resumable=True)
        d = self.svc.users().drafts().create(userId="me", body={}, media_body=media).execute()
        return d["id"], len(raw)


def b64size(n):
    return (n + 2) // 3 * 4
