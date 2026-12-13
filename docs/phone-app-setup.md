# Phone app setup

The phone app lets you snap a receipt anywhere and see your spending per month and per category.

**How it works:** the phone never talks to your laptop. It uploads the photo straight to Supabase and marks the receipt as *waiting*. Whenever n8n is running on your laptop, it checks Supabase every 2 minutes, reads any waiting receipts with Gemini, and saves the line items. Your phone shows them next time you open the app.

```mermaid
flowchart LR
    P[Phone app] -->|photo| ST[(Supabase Storage)]
    P -->|receipt row: pending| DB[(Supabase Postgres)]
    N[n8n on laptop<br/>every 2 min] -->|claim_next_receipt| DB
    N -->|download photo| ST
    N -->|image| G[Gemini]
    G -->|items + categories| N --> DB
    DB -->|totals, monthly_spend| P
```

There are four parts to set up, each takes about 5 minutes.

---

## 1. Update the database

1. Open your project at https://supabase.com/dashboard and click **SQL Editor** in the left sidebar.
2. Click **New query**.
3. Open `supabase\migrations\005_phone_uploads.sql` from `C:\budget-tracker\budget-tracker` in Notepad, select everything (Ctrl+A), copy it (Ctrl+C) and paste it into the editor.
4. Click **Run**.

**Check:** the bottom of the screen says *Success. No rows returned.*

If it says a policy "already exists", you already ran this file. That's fine; move on.

## 2. Create your login (and lock the door behind you)

The app uses an email and password. Only you should be able to sign in, so you create your account by hand and then turn off sign-ups.

1. In Supabase, click **Authentication** in the sidebar, then **Users**.
2. Click **Add user**, then **Create new user**.
3. Type your email and a strong password. Leave **Auto Confirm User** ticked. Click **Create user**.
4. Still under **Authentication**, open **Sign In / Providers**. Turn **off** *Allow new users to sign up* and click **Save**.

**Why step 4 matters:** the app's web address will be public. With sign-ups off, nobody else can create an account, so nobody else can see your receipts.

## 3. Add the receipt queue to n8n

1. Make sure Docker Desktop is running and open http://localhost:5678.
2. Click **Create workflow** (or the **+** button), then the **⋯** menu at the top right, then **Import from File…**
3. Pick `C:\budget-tracker\budget-tracker\n8n\workflows\receipt-queue.json`.
4. Click **Save**, then switch the **Active** toggle on (in newer n8n versions this button is called **Publish**).

**Check:** within 2 minutes, the **Executions** tab shows a successful run. When nothing is waiting, the run stops early after *Got one?*. That is normal.

This workflow uses the same `.env` settings as the receipt reader you already have, so there is nothing new to fill in.

## 4. Put the app online

The app is a single web page, so it can be hosted for free. It only contains your Supabase **anon / publishable** key, which is safe to publish because the database only answers people who are signed in. Never put the `service_role` / secret key in the app.

You'll need two values from Supabase → **Project Settings** → **API**: the **Project URL** and the **anon public** key (it may be labelled *publishable*).

### With GitHub Pages (once the code is on GitHub)

1. On your repository page on GitHub, open **Settings → Secrets and variables → Actions**, select the **Variables** tab and click **New repository variable** twice:
   - `SUPABASE_URL` = your Project URL
   - `SUPABASE_ANON_KEY` = your anon public key
2. Open **Settings → Pages**. Under **Source**, choose **GitHub Actions**.
3. Open the **Actions** tab, click **Deploy phone app**, then **Run workflow**.

**Check:** after about a minute the run turns green and shows your app's address, like `https://YOUR-NAME.github.io/budget-tracker/`.

Every time you push a change to `app/`, the site updates by itself.

## 5. Install it on your phone

1. Open the app's address on your phone and sign in.
2. **iPhone (Safari):** tap the Share button, then **Add to Home Screen**.
   **Android (Chrome):** tap the **⋮** menu, then **Add to Home screen** or **Install app**.

### Using it

- **Camera button:** snap a receipt. Lay it flat, in good light, with the whole receipt in the frame.
- **Photos:** upload receipts you've already photographed (you can pick several).
- **Receipts:** new ones show *Waiting for your laptop* until n8n picks them up, then *Reading…*, then the shop and total. *Check this* means the items didn't add up to the total, so it's worth a look.
- **Overview:** the total for the month, how it compares with last month, the last 12 months as a bar chart (tap a bar to open that month), and spending per category. Set a monthly budget for a category in Supabase (`categories.monthly_budget_cents`, in cents) to see a progress bar.
- Changing an item's category teaches the reader, so the same item lands in the right place next time.

## When something goes wrong

| What you see | What to do |
|---|---|
| *Invalid login credentials* | Check the email and password from step 2. You can set a new password under Authentication → Users → ⋯ → Reset password, or delete the user and create it again. |
| *Upload failed: new row violates row-level security policy* | Step 1 hasn't been run, or the bucket isn't named exactly `receipts`. |
| Receipts stay on *Waiting for your laptop* | n8n isn't running, or the Receipt queue workflow isn't active. Start Docker Desktop and check step 3. |
| n8n shows *This model is currently experiencing high demand* | Google's free Gemini tier is busy. The default `gemini-flash-lite-latest` is rarely busy; if it is, the queue retries in 2 minutes with `gemini-3.8-flash` (change it with `RECEIPT_FALLBACK_MODEL` in `.env`), up to 3 tries. |
| *Couldn't read* | Tap the receipt, then **Read again**. If it keeps failing, retake the photo in better light. |
| *permission denied for function claim_next_receipt* in n8n | n8n is using the anon key. `SUPABASE_SERVICE_ROLE_KEY` in `.env` must be the **service_role** / secret key. |
