**English** | [日本語](ja/GOOGLE_SHEETS_SETUP.md)

# Google Sheets setup (GochamazeVox 0.9)

If your script is in Google Sheets, this app can import it directly and write your edits back. To allow that, create an "OAuth client" in your own Google Cloud and register its JSON file in this app. You only do this once.

**Words**
- **OAuth client**: a registration that lets Google confirm that this app may read and write spreadsheets with your Google account.
- **client_secret (JSON file)**: the file you download when you create the OAuth client.

---

## 1. Safety

- Normally this app asks only for permission to **read spreadsheets**. Only when you turn on **Write back to source script** in Settings does it ask for **view and edit** permission.
- client_secret and sign-in information are saved only in `secrets\google\` in the data folder. They are never included in logs, settings exports, diagnostic information, or full backups.
- This app runs only inside this PC. It never sends the contents of your spreadsheets anywhere else.

---

## 2. Prepare Google Cloud (once)

### 2-1. Create a project and enable the APIs

1. Sign in to the [Google Cloud Console](https://console.cloud.google.com/) with your Google account.
2. From the project selector at the top, create a **new project** (for example `gochamazevox-local`).
3. In the left menu, open **APIs & Services → Library**, search for these two, and press **Enable** for each:
   - **Google Sheets API**
   - **Google Drive API** (used for the list of spreadsheets and for creating new spreadsheets)

### 2-2. Set up the OAuth consent screen

1. In the left menu, open **APIs & Services → OAuth consent screen** (it may be shown as "Google Auth Platform").
2. Choose **External** as the user type, enter an app name (for example `GochamazeVox`) and your email address, and save.
3. Add your own Google account, the one that owns (or can view) the spreadsheets, as a **test user**.
   - If only you use it, you do not need to apply to publish the app. You can keep using it in "Testing".

### 2-3. Create the OAuth client and save the JSON

1. In the left menu, open **APIs & Services → Credentials** (or "Clients").
2. Choose **+ Create credentials → OAuth client ID**.
3. Choose **Desktop app** as the application type, enter a name (for example `GochamazeVox Desktop`), and press **Create**.
4. Press **Download JSON** in the window that appears (`client_secret_….json` is saved).
   - Do not give this file to anyone else.

---

## 3. Register it in this app and sign in

1. Open **Settings** → **Google Sheets** in this app.
2. Under **Connection setup (client_secret)**, press **Choose JSON file…** and choose the JSON you saved in 2-3. It changes to "Registered".
3. If you also want to write back, turn on **Write back to source script**.
4. Press **Sign in**, and Google's sign-in page opens in your browser.
   - If it says "Google hasn't verified this app", press "Advanced" → "Go to (app name)" (this is fine, because it is the OAuth client you made yourself).
   - Check the requested permissions and allow them.
5. Back in this app, it shows "Signed in (read-only)" or "Signed in (view and edit)".

> [!NOTE]
> After switching **Write back to source script**, sign in again to change the permission.

---

## 4. Using it

1. Press the **Projects** tab at the top of this app's window, press the **⋯** button at the top left of the window, and choose **+ New project…** at the top of the menu (the first time, you can also use the **+ New project…** button in the **Getting started** box).
2. Choose **From a source script**, and under **Kind of source script** choose **Google Sheets**.
3. Paste the spreadsheet URL, choose a tab with **Find tabs**, and press **Next (review contents)**.
4. Check what will be imported, and import it.

After that, go back and forth with **Import from source script** and **Write to source script** on the Projects screen ([User Guide, section 2](USER_GUIDE.md#2-projects-and-source-scripts)).

Dictionary entries can also be imported from Google Sheets ([User Guide, section 10](USER_GUIDE.md#10-dictionaries-fixing-pronunciation)).

---

## 5. Troubleshooting

| Problem | Fix |
|---|---|
| The sign-in expires after about a week | When the OAuth consent screen is in "Testing", the sign-in expires after about 7 days. Press **Sign in** again in Settings |
| "Google did not allow access" | Check that the Google Sheets API and Google Drive API are enabled, that the signed-in account can view the spreadsheet, and that the account is a test user |
| Cannot write back | Turn on **Write back to source script** and sign in again |
| Stop using it | Press **Sign out** in Settings. To delete client_secret, delete the files in `secrets\google\` in the data folder |
