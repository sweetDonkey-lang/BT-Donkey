# Receipt-to-Budget: AI receipt tracker for life in Germany

Snap a photo of a receipt and every line item lands in your budget, already categorised. Bank transactions from N26 and Wise sync in automatically and get matched to their receipts, so a €43.20 REWE shop shows up once, broken down into groceries, drugstore and Pfand.

Built with **n8n** (automation), a **vision AI model** for extraction (Gemini Flash on the free tier by default; Claude, OpenAI or a local Ollama model with one setting), and **Supabase** (Postgres + storage).

**Live app:** https://sweetdonkey-lang.github.io/BT-Donkey/ (sign-in required)

<p>
  <img src="docs/screenshots/overview.png" width="260" alt="Overview: month total, 12-month chart, spend per category">
  <img src="docs/screenshots/receipts.png" width="260" alt="Receipts list with reading status">
</p>

## Architecture

```mermaid
flowchart LR
    subgraph Inputs
        A[Phone web app<br/>camera upload]
        T[Telegram bot]
        W[Wise API<br/>personal token]
        N[N26 via PSD2<br/>open banking / CSV]
    end

    subgraph n8n [n8n workflows]
        Q[Receipt queue<br/>every 2 min]
        R[Receipt ingest<br/>webhook]
        S[Bank sync<br/>daily schedule]
        M[Receipt ↔ transaction<br/>matching]
        D[Weekly digest]
    end

    C[Vision model<br/>Gemini / Claude / OpenAI / Ollama<br/>structured JSON]

    subgraph Supabase
        DB[(Postgres)]
        ST[(Receipt images)]
    end

    A -->|photo + pending receipt| ST
    A --> DB
    DB -->|claim pending| Q
    T --> R
    Q -->|image + categories + learned rules| C
    R --> C
    C -->|merchant, items, VAT, categories| Q
    Q --> DB
    R --> ST
    R --> DB
    W --> S --> DB
    N --> S
    DB --> M --> DB
    DB --> D -->|summary| T
    DB --> A
```

## How a receipt is processed

1. The phone app uploads the photo straight to Supabase Storage and adds a `pending` receipt. The phone never needs to reach the machine running n8n, so n8n can live on a laptop behind any Wi-Fi.
2. Every 2 minutes the *Receipt queue* workflow calls `claim_next_receipt()`, which locks one pending receipt with `FOR UPDATE SKIP LOCKED` so overlapping runs never read the same one. Receipts stuck mid-read are retried up to 3 times. (Telegram or `curl` can also post straight to the `receipt` webhook.)
3. n8n loads your categories plus the rules learned from your past corrections.
4. The vision model (set by `RECEIPT_PROVIDER`) reads the image and returns JSON constrained to [`extraction/receipt.schema.json`](extraction/receipt.schema.json) (structured outputs).
5. A validation step converts euros to integer cents, checks that line items add up to the total, and lowers confidence when they don't.
6. The receipt and its line items are saved; anything low-confidence is flagged for review.

German receipt handling lives in [`extraction/prompt.md`](extraction/prompt.md): comma decimals, A/B tax codes mapped to 7% / 19% MwSt, Pfand and Leergut, discounts, and abbreviated item names like `BIO VOLLM. 1,5%`.

## Swappable AI providers

Every provider gets the same prompt, the same JSON schema and the same inputs, and the parse step normalises their responses, so switching is one line in `.env`:

| `RECEIPT_PROVIDER` | Default model | Cost |
|---|---|---|
| `gemini` (default) | `gemini-flash-lite-latest` (retries with `gemini-3.8-flash`) | Free tier covers personal use |
| `anthropic` | `claude-opus-5-5` | Paid per receipt |
| `openai` | `gpt-4.1-mini` | Paid per receipt |
| `ollama` | `qwen2.5vl` | Free, runs on your own machine |

`RECEIPT_MODEL` overrides the model.

## Measuring accuracy

`eval/` holds labelled receipts (REWE with Pfand and Leergut, dm, Lidl with a Preisvorteil and multi-buy, a cash bakery receipt). `node eval/render_receipts.mjs` renders them to images, and `node eval/run_eval.mjs` sends them through a provider with the same prompt and schema as the workflow, then scores:

| Metric | Meaning |
|---|---|
| total | Receipt total read correctly |
| itemsAddUp | Extracted lines sum to the extracted total |
| lineRecall | Share of real lines found |
| amount / vat / type | Per-line amount, 7/19% MwSt rate, and product/Pfand/discount type correct |
| category | Per-line budget category matches the label |

Run it per provider (`RECEIPT_PROVIDER=gemini`, `ollama`, `anthropic`) to compare cost against accuracy; results land in `eval/results/`.

## Repository layout

| Path | What it is |
|---|---|
| `docker-compose.yml` | Self-hosted n8n |
| `supabase/migrations/` | Database schema, starter categories, `monthly_spend` view, app access, phone upload queue |
| `extraction/` | Prompt and JSON schema for receipt extraction (single source of truth) |
| `scripts/build_workflows.py` | Generates the n8n workflow JSON from the prompt and schema |
| `scripts/build_receipt_queue.py` | Derives the queue workflow from the ingest workflow, so the AI steps exist once |
| `n8n/workflows/` | Importable n8n workflows (receipt queue, receipt ingest, Wise sync, N26 CSV import) |
| `app/` | Installable phone web app: snap receipts, monthly total, 12-month chart, spend per category, fix categories |
| `.github/workflows/deploy-app.yml` | Publishes `app/` to GitHub Pages |
| `eval/` | Labelled German receipts and an accuracy test that scores any provider |

## Running it

1. Create a free Supabase project, run the files in `supabase/migrations/` in order in the SQL editor, and create a private storage bucket called `receipts`.
2. `cp .env.example .env` and fill in the keys.
3. `docker compose up -d`, then open http://localhost:5678.
4. Import `n8n/workflows/receipt-queue.json` (and optionally `receipt-ingest.json` for the webhook) and activate it.
5. Phone app: see [docs/phone-app-setup.md](docs/phone-app-setup.md). It is hosted on GitHub Pages; for local testing copy `app/config.example.js` to `app/config.js` and run `npx serve app`.

## Roadmap

- [x] Schema, receipt extraction workflow
- [x] Wise sync (scheduled, with SCA signing), see [docs/wise-setup.md](docs/wise-setup.md)
- [x] N26 CSV import, see [docs/n26-setup.md](docs/n26-setup.md)
- [ ] N26 live sync via Enable Banking (PSD2)
- [ ] Receipt ↔ transaction matching
- [x] Mobile web app: snap, review and recategorise items (corrections become rules)
- [x] Phone uploads via Supabase queue, so n8n can run on a laptop the phone can't reach
- [x] Monthly analytics: month total, 12-month trend, spend per category against budget
- [x] Extraction accuracy eval on labelled German receipts
- [ ] Add real photographed receipts to the eval set
- [ ] Telegram bot input and weekly digest
