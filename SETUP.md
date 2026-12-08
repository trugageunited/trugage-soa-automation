# One-time setup

Everything below is done once in a browser. No credentials ever go into the code: they are stored as
**GitHub Actions secrets** in this repository (Settings > Secrets and variables > Actions > New repository secret).

| Secret | Where it comes from |
|---|---|
| `ZOHO_DC` | The ending of your Zoho Books address: `com` for books.zoho.com, `sa` for books.zoho.sa |
| `ZOHO_CLIENT_ID` | Zoho Self Client (step 1) |
| `ZOHO_CLIENT_SECRET` | Zoho Self Client (step 1) |
| `ZOHO_REFRESH_TOKEN` | Zoho token exchange (step 1) |
| `GOOGLE_CLIENT_ID` | Google Cloud OAuth client (step 2) |
| `GOOGLE_CLIENT_SECRET` | Google Cloud OAuth client (step 2) |
| `GOOGLE_REFRESH_TOKEN` | Google OAuth Playground (step 2) |

## 1. Zoho Books (read-only access)

**Shortcut:** if you already have the Zoho Self Client used by the `tusc-database` repo, add one secret
`ZOHO_CREDENTIALS_JSON` here with the same value (the contents of `.zoho_credentials.json`:
`client_id`, `client_secret`, `refresh_token`, `api_domain`) and skip the rest of this step.
Its `ZohoBooks.fullaccess.READ` scope covers everything this job reads.

1. Open the Zoho API Console on your data centre: https://api-console.zoho.com (or https://api-console.zoho.sa).
2. **Add Client > Self Client > Create**. Copy the **Client ID** and **Client Secret**.
3. In the Self Client, open **Generate Code** and enter:
   - Scope: `ZohoBooks.invoices.READ,ZohoBooks.contacts.READ,ZohoBooks.salesorders.READ`
   - Time duration: 10 minutes, description: `SOA automation`
   - Select the TruGage organisation if asked, then **Create** and copy the code.
4. Within 10 minutes, exchange the code for a refresh token. In Windows PowerShell (change `.com` to `.sa` if that is your data centre):

   ```powershell
   Invoke-RestMethod -Method Post -Uri "https://accounts.zoho.com/oauth/v2/token" -Body @{
     grant_type="authorization_code"; client_id="PASTE_ID"; client_secret="PASTE_SECRET"; code="PASTE_CODE" }
   ```

   Copy `refresh_token` from the output. It does not expire unless you revoke it.
   The scopes are read-only: the job can never change anything in Zoho.

## 2. Google Drive and Gmail

1. Go to https://console.cloud.google.com, signed in as the mailbox that should hold the drafts.
   Create a project, e.g. `TruGage SOA`.
2. **APIs & Services > Library**: enable **Gmail API** and **Google Drive API**.
3. **APIs & Services > OAuth consent screen**: choose **Internal** (only people in trugage.com can use it).
   This matters: with an *External* app left in *Testing* mode, Google expires the refresh token after 7 days.
4. **Credentials > Create credentials > OAuth client ID**, type **Web application**.
   Under *Authorized redirect URIs* add `https://developers.google.com/oauthplayground`. Copy the **Client ID** and **Client Secret**.
5. Open https://developers.google.com/oauthplayground
   - Click the gear icon (top right), tick **Use your own OAuth credentials**, and paste the Client ID and Secret.
   - In *Step 1*, type these two scopes in the box (space-separated) and click **Authorize APIs**:
     `https://www.googleapis.com/auth/drive https://www.googleapis.com/auth/gmail.compose`
   - Sign in with your TruGage account and allow access.
   - In *Step 2*, click **Exchange authorization code for tokens** and copy the **Refresh token**.

`gmail.compose` lets the job create drafts. It is never told to send: every email waits in your Drafts folder for you.
The signed-in account must be able to open the "SOA - Customers" shared folder in Drive.

## 3. Test it

1. **Actions > Monthly SOA run > Run workflow**, mode `dry-run`. When it finishes, download `soa-output-N`
   from the run page: it holds every SOA, invoice pack and the email text. Nothing is uploaded or drafted.
2. Then run it with mode `live` and customer `CUS-00003` to check one Drive upload and one Gmail draft end to end.
3. After that, nothing else is needed: the schedule runs by itself every month.

## Who the email goes to

By default **To** is the customer's primary contact email in Zoho Books, and **CC** is
mohammed.mubeen@trugage.com and accountant@trugage.com. To change the To address or skip a customer,
edit `config/customers.yaml`.
