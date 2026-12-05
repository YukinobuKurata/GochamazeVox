**English** | [日本語](ja/GOOGLE_SHEETS_SETUP.md)

# Google Sheets Read-Only OAuth2 Setup Guide

GochamazeVox supports **read-only OAuth2 integration** to import dialogue scripts and dictionaries directly from Google Sheets.

## Security Design

- **Read-Only Scope Only**: Requests only `https://www.googleapis.com/auth/spreadsheets.readonly`. No write operations to Google Sheets exist in the codebase.
- **Credentials Stored Outside Git**: `client_secret.json` and `token.json` are stored exclusively under `user-data/config/google_oauth/`.
- **Excluded from Exports & Backups**: Settings JSON, project exports, full backup ZIPs, and logs never include OAuth credentials or tokens.

---

## One-Time Setup Steps

### 1. Create a Google Cloud Project & Enable the API
1. Sign in to [Google Cloud Console](https://console.cloud.google.com/).
2. Create a **New Project** (e.g., `gochamazevox-local`).
3. Go to **APIs & Services → Library**, search for **Google Sheets API**, and click **Enable**.

### 2. Configure the OAuth Consent Screen (Testing Mode)
1. Go to **APIs & Services → OAuth consent screen** (or **Google Auth Platform → Audience**).
2. Select **External**, enter an app name (e.g., `GochamazeVox`) and your email address, and save.
3. Under **Test users**, add the Google account that owns or has view access to your spreadsheets.
   - For personal local use, you do not need to publish or verify the app; keeping it in **Testing** status is sufficient.

### 3. Create a Desktop App OAuth Client ID
1. Go to **APIs & Services → Credentials** (or **Clients**).
2. Click **+ Create Credentials → OAuth client ID**.
3. Choose **Desktop app**, enter a name (e.g., `GochamazeVox Desktop`), and click **Create**.
4. Click **Download JSON** (`client_secret_xxxx.json`).

### 4. Register & Sign In Inside GochamazeVox
1. Open the **Settings & Diagnostics** tab (`設定・診断`) and scroll to **Google Sheets Integration (Read-Only OAuth2)**.
2. Click **Register `client_secret.json`** and select the JSON file you downloaded.
3. Click **Sign in with Google (Read-Only)** to open Google's sign-in screen in your browser.
4. If Google shows the testing-mode notice ("Google hasn't verified this app"), click **Advanced → Go to <app name>** and grant read-only access to Google Sheets.
5. GochamazeVox automatically switches to **Connected (Read-Only)**.

---

## Usage

1. In the **Dialogues** tab, click **Import Script** (`台本インポート`).
2. Open the **Google Sheets** tab and paste a spreadsheet URL (`https://docs.google.com/spreadsheets/d/.../edit#gid=...`).
3. Click **Fetch Sheet List** — the sheet matching `#gid=` is auto-selected (you may also specify a cell range such as `A1:P200`).
4. Proceed through **Column Mapping → Validation Preview → Run Import**.
   - Importing does not automatically start voice generation.
   - Previous import sources are saved per project for 1-click re-import.

---

## Troubleshooting

- **Token expired after ~7 days (`invalid_grant`)**: Google OAuth apps in Testing mode expire refresh tokens after ~7 days. Disconnect and sign in again from Settings.
- **403 Error (No view permission / API not enabled)**: Verify **Google Sheets API** is enabled in your Google Cloud project and that the signed-in Google account has view access to the spreadsheet.
- **Completely remove credentials**: Disconnect in Settings and, if desired, delete `client_secret.json` and `token.json` from `user-data/config/google_oauth/`.
