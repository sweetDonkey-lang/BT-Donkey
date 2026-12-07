# Setup guide: from zero to your first scanned receipt

This guide assumes you have never used Docker, Supabase or n8n before. It works on **Mac** and **Windows**. Plan for about **45 minutes** for parts 1 to 7, plus 15 minutes each for Wise and N26.

You will end up with:

- **Supabase**: a free online database that stores your receipts, line items and bank transactions.
- **n8n**: an automation tool running on your laptop (inside Docker) that does the work: reads receipt photos with AI, saves them, and syncs your bank.
- **Gemini**: Google's AI model, free tier, which reads the receipt photos.

> **About screenshots.** The sites below change their layout often, so instead of screenshots that would go stale, each step names the exact buttons to click, written like this: **Settings → API Keys**. Each part ends with a *Check* line that says what you should see before moving on. If your screen doesn't match, see [Troubleshooting](#troubleshooting).

## What you'll need

| Thing | Cost | Where |
|---|---|---|
| A laptop with 8 GB RAM or more | | Mac (Apple Silicon or Intel) or Windows 10/11 |
| Docker Desktop | Free for personal use | docker.com |
| Supabase account | Free tier | supabase.com |
| Google account (for Gemini) | Free tier | aistudio.google.com |
| Wise account (optional) | | wise.com |
| N26 account (optional) | | n26.com |

### Opening a terminal

You'll type a few commands. This is where you type them:

- **Mac:** press `Cmd + Space`, type `Terminal`, press Enter.
- **Windows:** press the Start button, type `PowerShell`, press Enter.

To paste into the terminal: `Cmd + V` on Mac, right-click or `Ctrl + V` in PowerShell.

---

## Part 1. Get the project onto your laptop

1. Download the `budget-tracker` folder from your project files to your laptop.
2. Put it somewhere easy to find, for example:
   - Mac: `Documents/budget-tracker`
   - Windows: `Documents\budget-tracker`
3. In the terminal, move into the folder. Every later command is typed from here.

   Mac:
   ```bash
   cd ~/Documents/budget-tracker
   ```
   Windows (PowerShell):
   ```powershell
   cd $HOME\Documents\budget-tracker
   ```

**Check:** type `ls` and press Enter. You should see `docker-compose.yml`, `README.md`, `n8n`, `supabase` and the others.

---

## Part 2. Install Docker Desktop

Docker runs n8n in a sealed box so you don't have to install it yourself.

### Mac

1. Go to **docker.com → Products → Docker Desktop → Download for Mac**. Pick **Apple Silicon** if your Mac is from 2021 or later (Apple menu → About This Mac shows "Chip: Apple M…"), otherwise **Intel**.
2. Open the downloaded `Docker.dmg` and drag the whale icon into **Applications**.
3. Open **Docker** from Applications. Accept the terms. You can skip signing in.

### Windows

1. Go to **docker.com → Products → Docker Desktop → Download for Windows**.
2. Run `Docker Desktop Installer.exe`. Leave **Use WSL 2 instead of Hyper-V** ticked.
3. Restart when asked. Open **Docker Desktop** from the Start menu and accept the terms. You can skip signing in.
4. If it says WSL needs updating, open PowerShell **as administrator** and run `wsl --update`, then reopen Docker Desktop.

**Check:** the whale icon in your menu bar (Mac) or system tray (Windows) is steady, and in the terminal this prints a version number:

```bash
docker compose version
```

Docker Desktop must be running whenever you want the tracker to work.

---

## Part 3. Create your Supabase database

1. Go to **supabase.com → Start your project** and sign up (signing in with GitHub or email is fine).
2. Click **New project**.
   - **Name:** `budget-tracker`
   - **Database password:** click **Generate a password** and save it in your password manager. (The tracker doesn't use it, but you'll want it later.)
   - **Region:** **Central EU (Frankfurt)**, the closest to Berlin.
   - Click **Create new project** and wait a minute or two while it sets up.

### 3a. Create the tables

1. In the left sidebar, click **SQL Editor**.
2. Click **+ New query** (or the **+** tab).
3. On your laptop, open `supabase/migrations/001_init.sql` in a text editor (Mac: TextEdit; Windows: Notepad), select everything and copy it.
4. Paste it into the Supabase editor and click **Run** (or `Cmd/Ctrl + Enter`).

**Check:** the result panel says **Success. No rows returned**. Click **Table Editor** in the sidebar and you should see `accounts`, `categories`, `category_rules`, `receipt_items`, `receipts` and `transactions`. Open `categories`: it already has 15 rows (Groceries, Transport, and so on).

> Supabase may show a warning that **Row Level Security** is off for these tables. That's expected for now: the tracker uses a private server key that bypasses it. Just never share your keys (see 3c).

Run the file **once only**. Running it a second time gives "relation already exists" errors, which are harmless.

### 3b. Create the receipts storage bucket

1. In the sidebar, click **Storage**.
2. Click **New bucket**.
   - **Name:** `receipts` (exactly this, lower case)
   - **Public bucket:** leave **off**. Your receipts stay private.
3. Click **Create** (or **Save**).

**Check:** `receipts` appears in the bucket list with no "Public" label.

### 3c. Copy your project URL and secret key

You need two values. Keep them in a note for Part 5.

1. Click the **gear icon (Project Settings)** at the bottom of the sidebar.
2. **Project URL:** under **Data API** (or **API**), copy the URL. It looks like `https://abcdefghijkl.supabase.co`.
3. **Secret key:** under **API Keys**:
   - If there's a **Legacy API keys** tab, open it and copy the **`service_role`** key (click **Reveal**). It's a long string starting with `eyJ`.
   - If there's no legacy tab, copy a **Secret key** (starts with `sb_secret_`).

> **Keep the secret key secret.** It can read and delete everything in your database. Don't paste it into chats, screenshots or a GitHub repo. The `.env` file it goes into is already excluded from git.

---

## Part 4. Get a free Gemini API key

1. Go to **aistudio.google.com/apikey** and sign in with your Google account.
2. Accept the terms if asked.
3. Click **Create API key**. If it asks for a Google Cloud project, choose the suggested default or **Create API key in new project**.
4. Copy the key (starts with `AIza`).

**Check:** the key appears in your API keys list with plan **Free**.

> On the free tier, Google may use what you send to improve its products. Receipts are mostly harmless, but if that bothers you, you can switch the reader to Claude, OpenAI or a local model later with one line (`RECEIPT_PROVIDER` in `.env`).

---

## Part 5. Fill in your settings file (.env)

The tracker reads all keys from a file called `.env` in the `budget-tracker` folder.

1. Make your own copy of the example file. In the terminal (inside the folder):

   Mac:
   ```bash
   cp .env.example .env
   open -e .env
   ```
   Windows:
   ```powershell
   copy .env.example .env
   notepad .env
   ```

   > Files starting with a dot are hidden. On Mac, press `Cmd + Shift + .` in Finder to see them. On Windows, File Explorer → **View → Show → File name extensions** helps avoid Notepad saving it as `.env.txt`.

2. Make an encryption key for n8n (a long random string that protects any passwords n8n stores):

   Mac:
   ```bash
   openssl rand -hex 32
   ```
   Windows:
   ```powershell
   -join ((1..32) | ForEach-Object { '{0:x2}' -f (Get-Random -Maximum 256) })
   ```

3. Fill in these lines in `.env`. Paste values straight after the `=`, with no spaces or quotes around them:

   ```ini
   N8N_ENCRYPTION_KEY=the-random-string-from-step-2
   SUPABASE_URL=https://abcdefghijkl.supabase.co
   SUPABASE_SERVICE_ROLE_KEY=eyJ...your-secret-key...
   RECEIPT_PROVIDER=gemini
   GEMINI_API_KEY=AIza...your-gemini-key...
   ```

   Leave everything else as it is for now. The Wise lines are filled in Part 8.

4. Save and close the file.

> Save your `N8N_ENCRYPTION_KEY` somewhere safe too. If it changes later, n8n can't open what it saved before.

---

## Part 6. Start n8n

1. In the terminal, inside the `budget-tracker` folder:

   ```bash
   docker compose up -d
   ```

   The first time, it downloads n8n (a few hundred MB), which takes a minute or two.

2. Open **http://localhost:5678** in your browser.
3. n8n asks you to **set up an owner account**: enter an email, name and password. This account only exists on your laptop.
4. Skip or close the "customize n8n" questions.

**Check:** you see the n8n **Overview** page with a **Create Workflow** button.

Useful commands (always from inside the folder):

| To | Run |
|---|---|
| Stop n8n | `docker compose down` |
| Start it again | `docker compose up -d` |
| Apply changes after editing `.env` | `docker compose up -d --force-recreate` |
| See what n8n is printing | `docker compose logs -f n8n` (press `Ctrl + C` to stop watching) |

Your workflows are saved in the `n8n_data` folder, so stopping and starting keeps them.

---

## Part 7. Turn on the receipt reader

### 7a. Import the workflow

1. In n8n, click **Create Workflow** (or **+ → Workflow**).
2. Click the **⋯ menu** at the top right of the editor and choose **Import from File…**.
3. Pick `n8n/workflows/receipt-ingest.json` from the `budget-tracker` folder.
4. You'll see a chain of boxes starting with **Receipt upload** and ending with **Respond**. Click **Save** (or `Cmd/Ctrl + S`).

You don't need to set up any credentials inside n8n: every step reads its keys from your `.env` file.

### 7b. Activate it

At the top right, click **Publish** (in older n8n versions, flip the **Inactive / Active** switch to Active). Confirm if asked.

**Check:** the workflow shows as **Published** / **Active**.

### 7c. Test it with a receipt

1. Take a clear photo of a paper receipt (flat, well lit, the whole receipt in frame) and save it into the `budget-tracker` folder as `receipt.jpg`.
2. In the terminal, inside the folder, send it:

   Mac:
   ```bash
   curl -F "receipt=@receipt.jpg" http://localhost:5678/webhook/receipt
   ```
   Windows (PowerShell; note the `.exe`):
   ```powershell
   curl.exe -F "receipt=@receipt.jpg" http://localhost:5678/webhook/receipt
   ```

3. Wait 5 to 20 seconds.

**Check:** the terminal prints something like:

```json
{"receipt":[{"id":"…","status":"extracted","merchant":"REWE","total_cents":4320,"confidence":0.95,…}],"items":12}
```

Then confirm it landed in Supabase:

- **Table Editor → receipts:** one new row with the shop name and total (in cents, so 4320 = €43.20).
- **Table Editor → receipt_items:** one row per line on the receipt, each with a category.
- **Storage → receipts:** a folder for this year and month, holding the photo.

If a receipt comes back with low confidence, the line items didn't add up to the total; it's flagged so you can review it later in the web app.

**You're done with the core setup.** Every photo you send to `http://localhost:5678/webhook/receipt` now becomes categorised line items.

---

## Part 8. Connect Wise (optional, about 15 minutes)

Wise gives you a personal, read-only key. Because you're in the EU, Wise also asks for an extra proof that it's you (Strong Customer Authentication) when reading statements. The workflow handles this automatically with a key pair you make once.

### 8a. Create a read-only API token

1. Log in at **wise.com** on a computer (not the app).
2. Click your **name / profile icon → Settings → Developer tools → API tokens** (sometimes under **Integrations and tools**).
3. Click **Add new token**, give it a name like `budget-tracker`, choose **Read only**, and confirm with your 2-step code.
4. Copy the token into `.env`:
   ```ini
   WISE_API_TOKEN=your-token
   ```

### 8b. Find your profile id

Replace `YOUR_TOKEN` with the token, then run:

Mac:
```bash
curl -H "Authorization: Bearer YOUR_TOKEN" https://api.wise.com/v2/profiles
```
Windows:
```powershell
curl.exe -H "Authorization: Bearer YOUR_TOKEN" https://api.wise.com/v2/profiles
```

The reply lists your profiles. Find the one with `"type":"PERSONAL"` and copy its `"id"` number into `.env`:

```ini
WISE_PROFILE_ID=12345678
```

### 8c. Make a key pair

This makes two files: a private key (stays on your laptop) and a public key (you give to Wise). Using Docker means it works the same on Mac and Windows.

Mac:
```bash
docker run --rm -v "$PWD:/w" -w /w alpine/openssl genrsa -out wise_private.pem 2048
docker run --rm -v "$PWD:/w" -w /w alpine/openssl rsa -pubout -in wise_private.pem -out wise_public.pem
```
Windows:
```powershell
docker run --rm -v "${PWD}:/w" -w /w alpine/openssl genrsa -out wise_private.pem 2048
docker run --rm -v "${PWD}:/w" -w /w alpine/openssl rsa -pubout -in wise_private.pem -out wise_public.pem
```

**Check:** `wise_private.pem` and `wise_public.pem` are now in the folder. Never share `wise_private.pem`.

### 8d. Give Wise your public key

1. Back on wise.com: **Settings → Developer tools → API tokens → Manage public keys**.
2. Click **Add new key** and upload `wise_public.pem`. Confirm with your 2-step code.

### 8e. Put the private key into .env

The private key has many lines, but `.env` needs it on one line.

1. Open `.env` and **delete** the empty `WISE_PRIVATE_KEY=` line. Save and close.
2. Run:

   Mac:
   ```bash
   echo "WISE_PRIVATE_KEY=\"$(awk 'NF {sub(/\r/, ""); printf "%s\\n",$0;}' wise_private.pem)\"" >> .env
   ```
   Windows:
   ```powershell
   $k = (Get-Content wise_private.pem) -join '\n'
   Add-Content .env "WISE_PRIVATE_KEY=`"$k`""
   ```

**Check:** the last line of `.env` starts with `WISE_PRIVATE_KEY="-----BEGIN` and is one very long line.

### 8f. Restart n8n and import the workflow

1. Apply the new settings:
   ```bash
   docker compose up -d --force-recreate
   ```
2. In n8n, create a new workflow, **⋯ → Import from File…**, and pick `n8n/workflows/wise-sync.json`. Save.
3. Click **Execute workflow** at the bottom of the editor to run it once by hand.

**Check:** every box gets a green tick, and **Supabase → Table Editor → transactions** fills up with your Wise transactions from the last 14 days. `accounts` has one row per Wise currency balance.

4. Click **Publish** (or switch to **Active**). From now on it runs every morning at 06:00 Berlin time while your laptop and Docker are on. It always re-reads the last 14 days, so a missed morning catches up and nothing is counted twice.

---

## Part 9. Import N26 transactions (optional, about 10 minutes)

N26 has no API for individual customers, so for now you download a CSV file and send it to the tracker. Automatic syncing through open banking is planned.

### 9a. Turn on the importer

1. In n8n, create a new workflow, **⋯ → Import from File…**, and pick `n8n/workflows/n26-csv-import.json`. Save.
2. Click **Publish** (or switch to **Active**).

### 9b. Download your statement as CSV

In the N26 app or at **app.n26.com**: go to **Me → Downloads → Bank statements**, choose **CSV**, pick a date range (for example the last 3 months), and download it. N26 sometimes renames these menus; look for **Downloads** or **Documents** and the CSV option.

Save it into the `budget-tracker` folder as `n26-export.csv`.

### 9c. Send it in

Mac:
```bash
curl -F "file=@n26-export.csv" http://localhost:5678/webhook/n26-csv
```
Windows:
```powershell
curl.exe -F "file=@n26-export.csv" http://localhost:5678/webhook/n26-csv
```

**Check:** `transactions` in Supabase gains your N26 rows, and `accounts` has an N26 row.

Do this once a month, or whenever you like. Overlapping date ranges are safe: each row has a stable id, so nothing is counted twice. Both English and German exports work.

---

## Troubleshooting

| What you see | What to do |
|---|---|
| `docker: command not found` or "Cannot connect to the Docker daemon" | Docker Desktop isn't running. Open it and wait for the whale icon to stop animating. |
| `no configuration file provided` | You're not in the `budget-tracker` folder. Run the `cd` command from Part 1. |
| localhost:5678 doesn't load | Wait 30 seconds after starting, then refresh. Check `docker compose logs -f n8n` for errors. If another app uses port 5678, close it. |
| A 404 saying the webhook "POST receipt" is not registered | The workflow isn't published / active. Do Part 7b. |
| The receipt test returns an error mentioning **401** or **Invalid API key** from Supabase | The Supabase URL or secret key in `.env` is wrong or has spaces or quotes around it. Fix it, then run `docker compose up -d --force-recreate`. If you used an `sb_secret_` key, try the legacy `service_role` key instead. |
| Error mentioning **Bucket not found** | The storage bucket isn't named exactly `receipts`. Part 3b. |
| Error mentioning `relation "categories" does not exist` or **schema cache** | The SQL in Part 3a didn't run. Run it again. |
| Error from Gemini: **API key not valid** or **429 / quota** | Check `GEMINI_API_KEY`. A 429 means you hit the free tier's per-minute limit; wait a minute. |
| Windows: `curl` asks for "Uri" or behaves oddly | Type `curl.exe`, not `curl`. |
| Windows: `.env` changes don't take effect | Notepad may have saved `.env.txt`. Turn on file name extensions in File Explorer and rename it to `.env`. |
| You changed `.env` but nothing changed | Run `docker compose up -d --force-recreate`. |
| Wise: **403** or a message about SCA / signature | The public key isn't uploaded (8d) or the private key line in `.env` is broken (8e). Check it's one line starting `WISE_PRIVATE_KEY="-----BEGIN`. |
| Something else failed in n8n | In n8n, open **Executions** (left sidebar), click the failed run, and the red box shows the exact error. |

**Seeing what happened:** every run of every workflow is listed under **Executions** in n8n. Click one to see the data that went in and out of each box.

## Good to know

- **Your laptop must be on** (with Docker running) for receipts to be read and for the Wise sync to run. Hosting n8n on a small server is a later step.
- **Costs:** with Gemini's free tier, Supabase's free tier and self-hosted n8n, the whole setup is free for personal use. Free Supabase projects pause after a week with no activity; click **Restore** in the dashboard if that happens.
- **Switching the AI reader:** set `RECEIPT_PROVIDER` in `.env` to `anthropic`, `openai` or `ollama` (and fill in its key), then `docker compose up -d --force-recreate`.
- **Keys and secrets** live only in `.env` and `wise_private.pem`. `.env` is excluded from git; `wise_private.pem` isn't yet, so never add it to a repo (or move it out of the folder once it's in `.env`). Don't share either.
