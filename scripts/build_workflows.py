"""Build importable n8n workflow JSON from the prompt and schema in extraction/.

Keeping the prompt and schema as plain files (instead of pasting them into n8n)
means they are versioned, reviewable, and shared with the eval script.

Usage: python3 scripts/build_workflows.py
"""
import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
PROMPT = (ROOT / "extraction" / "prompt.md").read_text()
SCHEMA = json.loads((ROOT / "extraction" / "receipt.schema.json").read_text())

SUPABASE_HEADERS = {
    "parameters": [
        {"name": "apikey", "value": "={{ $env.SUPABASE_SERVICE_ROLE_KEY }}"},
        {"name": "Authorization", "value": "=Bearer {{ $env.SUPABASE_SERVICE_ROLE_KEY }}"},
        {"name": "Prefer", "value": "return=representation"},
    ]
}


def node(name, type_, version, position, parameters):
    return {
        "id": name.lower().replace(" ", "-"),
        "name": name,
        "type": type_,
        "typeVersion": version,
        "position": position,
        "parameters": parameters,
    }


def http(name, position, method, url, body_expr=None, binary_field=None, headers=None):
    p = {
        "method": method,
        "url": url,
        "sendHeaders": True,
        "headerParameters": headers or SUPABASE_HEADERS,
        "options": {},
    }
    if body_expr is not None:
        p.update({"sendBody": True, "specifyBody": "json", "jsonBody": body_expr})
    if binary_field is not None:
        p.update({"sendBody": True, "contentType": "binaryData", "inputDataFieldName": binary_field})
    return node(name, "n8n-nodes-base.httpRequest", 4.2, position, p)


BUILD_REQUEST = f"""
// Build the vision request for whichever provider RECEIPT_PROVIDER names.
// Every provider gets the same prompt, schema and inputs, so they can be swapped and compared.
const PROMPT = {json.dumps(PROMPT)};
const SCHEMA = {json.dumps(SCHEMA)};

const categories = $('Load categories').all().map(i => i.json.name);
const rules = $('Load rules').all()
  .filter(i => i.json.pattern)
  .map(i => `- ${{i.json.scope}} "${{i.json.pattern}}" -> ${{i.json.categories?.name ?? i.json.category_id}}`);
const context = `Categories: ${{categories.join(', ')}}\\n\\nCategory rules:\\n${{rules.join('\\n') || '(none yet)'}}`;

const bin = $('Receipt upload').first().binary.receipt;
const mime = bin.mimeType || 'image/jpeg';
const b64 = (await this.helpers.getBinaryDataBuffer(0, 'receipt')).toString('base64');

const provider = ($env.RECEIPT_PROVIDER || 'gemini').toLowerCase();
const model = $env.RECEIPT_MODEL || {{
  gemini: 'gemini-flash-lite-latest',
  anthropic: 'claude-opus-5-5',
  openai: 'gpt-4.1-mini',
  ollama: 'qwen2.5vl',
}}[provider];

let url, headers, body;
switch (provider) {{
  case 'gemini':
    url = `https://generativelanguage.googleapis.com/v1beta/models/${{model}}:generateContent`;
    headers = {{ 'x-goog-api-key': $env.GEMINI_API_KEY }};
    body = {{
      systemInstruction: {{ parts: [{{ text: PROMPT }}] }},
      contents: [{{ role: 'user', parts: [{{ inline_data: {{ mime_type: mime, data: b64 }} }}, {{ text: context }}] }}],
      generationConfig: {{ responseMimeType: 'application/json', responseJsonSchema: SCHEMA, temperature: 0 }},
    }};
    break;
  case 'anthropic':
    url = 'https://api.anthropic.com/v1/messages';
    headers = {{ 'x-api-key': $env.ANTHROPIC_API_KEY, 'anthropic-version': '2026-10-21' }};
    body = {{
      model, max_tokens: 16000, system: PROMPT,
      output_config: {{ effort: 'low', format: {{ type: 'json_schema', schema: SCHEMA }} }},
      messages: [{{ role: 'user', content: [
        {{ type: 'image', source: {{ type: 'base64', media_type: mime, data: b64 }} }},
        {{ type: 'text', text: context }},
      ] }}],
    }};
    break;
  case 'openai':
    url = 'https://api.openai.com/v1/chat/completions';
    headers = {{ Authorization: `Bearer ${{$env.OPENAI_API_KEY}}` }};
    body = {{
      model,
      response_format: {{ type: 'json_schema', json_schema: {{ name: 'receipt', strict: true, schema: SCHEMA }} }},
      messages: [
        {{ role: 'system', content: PROMPT }},
        {{ role: 'user', content: [
          {{ type: 'image_url', image_url: {{ url: `data:${{mime}};base64,${{b64}}` }} }},
          {{ type: 'text', text: context }},
        ] }},
      ],
    }};
    break;
  case 'ollama':
    url = `${{$env.OLLAMA_URL || 'http://host.docker.internal:11434'}}/api/chat`;
    headers = {{}};
    body = {{
      model, stream: false, format: SCHEMA, options: {{ temperature: 0 }},
      messages: [
        {{ role: 'system', content: PROMPT }},
        {{ role: 'user', content: context, images: [b64] }},
      ],
    }};
    break;
  default:
    throw new Error(`Unknown RECEIPT_PROVIDER "${{provider}}"`);
}}

return [{{ json: {{ provider, model, url, headers: {{ ...headers, 'content-type': 'application/json' }}, body,
                   imagePath: $('Store image').first().json.Key }} }}];
"""

PARSE_RESULT = """
// Normalise each provider's response, then turn the JSON into rows:
// euros -> integer cents, category names -> ids, and a check that items add up to the total.
const res = $json;
const req = $('Build AI request').first().json;
const imagePath = req.imagePath;
const cents = v => (v === null || v === undefined) ? null : Math.round(v * 100);
const fail = error => [{ json: { receipt: { image_path: imagePath, status: 'failed', model: req.model, error }, items: [] } }];

let text, finished;
switch (req.provider) {
  case 'gemini':
    finished = res.candidates?.[0]?.finishReason === 'STOP';
    text = res.candidates?.[0]?.content?.parts?.map(p => p.text ?? '').join('');
    break;
  case 'anthropic':
    finished = res.stop_reason === 'end_turn';
    text = res.content?.find(b => b.type === 'text')?.text;
    break;
  case 'openai':
    finished = res.choices?.[0]?.finish_reason === 'stop';
    text = res.choices?.[0]?.message?.content;
    break;
  case 'ollama':
    finished = res.done === true;
    text = res.message?.content;
    break;
}
if (!finished || !text) return fail(`No complete answer from ${req.provider}: ${JSON.stringify(res).slice(0, 500)}`);

let r;
try { r = JSON.parse(text); } catch (e) { return fail(`Invalid JSON from ${req.provider}`); }

const catId = Object.fromEntries($('Load categories').all().map(i => [i.json.name, i.json.id]));
const itemSum = r.items.reduce((s, i) => s + cents(i.total), 0);
const totalOk = Math.abs(itemSum - cents(r.total)) <= 1;

const receipt = {
  image_path: imagePath,
  status: r.items.length ? 'extracted' : 'failed',
  merchant: r.merchant,
  merchant_address: r.merchant_address ?? null,
  purchased_at: r.purchased_at,
  total_cents: cents(r.total),
  currency: r.currency,
  payment_method: r.payment_method,
  vat_breakdown: r.vat_breakdown.map(v => ({ rate: v.rate, net_cents: cents(v.net), vat_cents: cents(v.vat), gross_cents: cents(v.gross) })),
  extraction: r,
  model: `${req.provider}/${req.model}`,
  confidence: totalOk ? r.confidence : Math.min(r.confidence, 0.5),
  error: totalOk ? null : `Items add up to ${itemSum / 100}, receipt total is ${r.total}`,
};

const items = r.items.map((i, idx) => ({
  position: idx + 1,
  raw_text: i.raw_text,
  name: i.name,
  quantity: i.quantity,
  unit_price_cents: cents(i.unit_price),
  total_cents: cents(i.total),
  vat_rate: i.vat_rate,
  item_type: i.item_type,
  category_id: catId[i.category] ?? catId['Other'],
  suggested_category_id: catId[i.category] ?? catId['Other'],
  category_source: 'ai',
}));

return [{ json: { receipt, items } }];
"""

ATTACH_IDS = """
const receiptId = $json.id;
return $('Parse extraction').first().json.items.map(i => ({ json: { ...i, receipt_id: receiptId } }));
"""

nodes = [
    node("Receipt upload", "n8n-nodes-base.webhook", 2, [0, 300], {
        "httpMethod": "POST", "path": "receipt", "responseMode": "responseNode",
        "options": {"binaryPropertyName": "receipt", "allowedOrigins": "*"},
    }),
    http("Store image", [220, 300], "POST",
         "={{ $env.SUPABASE_URL }}/storage/v1/object/receipts/{{ $now.toFormat('yyyy/MM') }}/{{ $execution.id }}.jpg",
         binary_field="receipt"),
    http("Load categories", [440, 300], "GET",
         "={{ $env.SUPABASE_URL }}/rest/v1/categories?select=id,name"),
    http("Load rules", [660, 300], "GET",
         "={{ $env.SUPABASE_URL }}/rest/v1/category_rules?select=pattern,scope,category_id,categories(name)&order=hits.desc&limit=200"),
    node("Build AI request", "n8n-nodes-base.code", 2, [880, 300],
         {"mode": "runOnceForAllItems", "jsCode": BUILD_REQUEST}),
    node("AI extract", "n8n-nodes-base.httpRequest", 4.2, [1100, 300], {
        "method": "POST",
        "url": "={{ $json.url }}",
        "sendHeaders": True,
        "specifyHeaders": "json",
        "jsonHeaders": "={{ JSON.stringify($json.headers) }}",
        "sendBody": True,
        "specifyBody": "json",
        "jsonBody": "={{ JSON.stringify($json.body) }}",
        "options": {"timeout": 120000},
    }),
    node("Parse extraction", "n8n-nodes-base.code", 2, [1320, 300],
         {"mode": "runOnceForAllItems", "jsCode": PARSE_RESULT}),
    http("Save receipt", [1540, 300], "POST", "={{ $env.SUPABASE_URL }}/rest/v1/receipts",
         body_expr="={{ JSON.stringify($json.receipt) }}"),
    node("Attach receipt id", "n8n-nodes-base.code", 2, [1760, 300],
         {"mode": "runOnceForAllItems", "jsCode": ATTACH_IDS}),
    http("Save items", [1980, 300], "POST", "={{ $env.SUPABASE_URL }}/rest/v1/receipt_items",
         body_expr="={{ JSON.stringify($json) }}"),
    node("Respond", "n8n-nodes-base.respondToWebhook", 1.1, [2200, 300], {
        "respondWith": "json",
        "responseBody": "={{ JSON.stringify({ receipt: $('Save receipt').first().json, items: $('Parse extraction').first().json.items.length }) }}",
        "options": {},
    }),
]

# Load nodes run once each, not once per row returned by the previous node
for n in nodes:
    if n["name"] in ("Load categories", "Load rules", "Build AI request", "Respond"):
        n["executeOnce"] = True


WISE_SYNC = """
// Pull the last N days of Wise transactions for every currency balance.
// EU residents' personal tokens need Strong Customer Authentication for statements:
// Wise answers 403 with a one-time token, we sign it with our private key and retry.
const crypto = require('crypto');
const API = 'https://api.wise.com';
const profileId = $env.WISE_PROFILE_ID;
const days = Number($env.WISE_SYNC_DAYS || 14);
const privateKey = ($env.WISE_PRIVATE_KEY || '').replace(/\\\\n/g, '\\n');

const call = async (path, qs = {}) => {
  const base = { method: 'GET', url: API + path, qs, json: true, returnFullResponse: true, ignoreHttpStatusErrors: true,
                 headers: { Authorization: `Bearer ${$env.WISE_API_TOKEN}` } };
  let res = await this.helpers.httpRequest(base);
  const ott = res.headers?.['x-2fa-approval'];
  if (res.statusCode === 403 && ott) {
    if (!privateKey) throw new Error('Wise asked for SCA: set WISE_PRIVATE_KEY (see docs/wise-setup.md)');
    const signature = crypto.sign('sha256', Buffer.from(ott), privateKey).toString('base64');
    res = await this.helpers.httpRequest({ ...base, headers: { ...base.headers, 'x-2fa-approval': ott, 'X-Signature': signature } });
  }
  if (res.statusCode >= 400) throw new Error(`Wise ${path} -> ${res.statusCode}: ${JSON.stringify(res.body).slice(0, 300)}`);
  return res.body;
};

const end = new Date();
const start = new Date(end.getTime() - days * 86400000);
const balances = await call(`/v4/profiles/${profileId}/balances`, { types: 'STANDARD' });

const out = [];
for (const b of balances) {
  const st = await call(`/v1/profiles/${profileId}/balance-statements/${b.id}/statement.json`, {
    currency: b.currency, intervalStart: start.toISOString(), intervalEnd: end.toISOString(), type: 'COMPACT',
  });
  for (const t of st.transactions || []) {
    const sign = t.type === 'DEBIT' ? -1 : 1;
    const cents = Math.round(Math.abs(t.amount.value) * 100) * sign;
    out.push({ json: {
      balance_id: String(b.id),
      currency: t.amount.currency,
      external_id: t.referenceNumber,
      booked_at: t.date.slice(0, 10),
      amount_cents: cents,
      amount_eur_cents: t.amount.currency === 'EUR' ? cents : null,  // filled by FX step later
      counterparty: t.details?.merchant?.name ?? t.details?.recipient?.name ?? t.details?.senderName ?? null,
      description: t.details?.description ?? null,
      raw: t,
    } });
  }
}
return out;
"""

UPSERT_WISE_ACCOUNTS = """
// One account row per Wise currency balance; returns the ids to attach to transactions.
const rows = [...new Map($input.all().map(i => [i.json.balance_id, i.json])).values()]
  .map(t => ({ provider: 'wise', name: `Wise ${t.currency}`, currency: t.currency, external_id: t.balance_id }));
const saved = await this.helpers.httpRequest({
  method: 'POST',
  url: `${$env.SUPABASE_URL}/rest/v1/accounts?on_conflict=provider,external_id`,
  headers: { apikey: $env.SUPABASE_SERVICE_ROLE_KEY, Authorization: `Bearer ${$env.SUPABASE_SERVICE_ROLE_KEY}`,
             Prefer: 'resolution=merge-duplicates,return=representation' },
  body: rows, json: true,
});
const idFor = Object.fromEntries(saved.map(a => [a.external_id, a.id]));
return $input.all().map(i => {
  const { balance_id, ...t } = i.json;
  return { json: { ...t, account_id: idFor[balance_id] } };
});
"""

wise_nodes = [
    node("Every morning", "n8n-nodes-base.scheduleTrigger", 1.2, [0, 300],
         {"rule": {"interval": [{"field": "days", "triggerAtHour": 6}]}}),
    node("Fetch Wise statements", "n8n-nodes-base.code", 2, [220, 300],
         {"mode": "runOnceForAllItems", "jsCode": WISE_SYNC}),
    node("Upsert accounts", "n8n-nodes-base.code", 2, [440, 300],
         {"mode": "runOnceForAllItems", "jsCode": UPSERT_WISE_ACCOUNTS}),
    http("Upsert transactions", [660, 300], "POST",
         "={{ $env.SUPABASE_URL }}/rest/v1/transactions?on_conflict=account_id,external_id",
         body_expr="={{ JSON.stringify($json) }}",
         headers={"parameters": SUPABASE_HEADERS["parameters"][:2] + [
             {"name": "Prefer", "value": "resolution=merge-duplicates"}]}),
]


N26_PARSE = """
// Parse an N26 CSV export (old and new English formats, plus German headers).
// N26 rows carry no transaction id, so we derive a stable one from the row contents.
const crypto = require('crypto');
const buf = await this.helpers.getBinaryDataBuffer(0, 'file');
const text = buf.toString('utf8').replace(/^\\uFEFF/, '');

function parseCsv(t) {
  const rows = []; let row = [], cur = '', q = false;
  for (let i = 0; i < t.length; i++) {
    const c = t[i];
    if (q) {
      if (c === '"' && t[i + 1] === '"') { cur += '"'; i++; }
      else if (c === '"') q = false;
      else cur += c;
    } else if (c === '"') q = true;
    else if (c === ',') { row.push(cur); cur = ''; }
    else if (c === '\\n' || c === '\\r') {
      if (c === '\\r' && t[i + 1] === '\\n') i++;
      row.push(cur); cur = '';
      if (row.some(v => v !== '')) rows.push(row);
      row = [];
    } else cur += c;
  }
  row.push(cur); if (row.some(v => v !== '')) rows.push(row);
  return rows;
}

const [header, ...rows] = parseCsv(text);
const col = (...names) => header.findIndex(h => names.includes(h.trim()));
const C = {
  date: col('Booking Date', 'Date', 'Buchungsdatum', 'Datum'),
  partner: col('Partner Name', 'Payee', 'Empfänger', 'Zahlungsempfänger'),
  reference: col('Payment Reference', 'Payment reference', 'Verwendungszweck'),
  type: col('Type', 'Transaction type', 'Transaktionstyp'),
  amount: col('Amount (EUR)', 'Betrag (EUR)'),
};
if (C.date < 0 || C.amount < 0) throw new Error(`Not an N26 CSV? Header was: ${header.join(', ')}`);

const num = v => Number(String(v || '').replace(/[^0-9,.-]/g, '').replace(',', '.'));
const seen = {};
return rows.map(r => {
  const amountCents = Math.round(num(r[C.amount]) * 100);
  const base = [r[C.date], amountCents, r[C.partner], r[C.reference]].join('|');
  seen[base] = (seen[base] || 0) + 1;  // two identical coffees on the same day stay two rows
  return { json: {
    external_id: 'csv-' + crypto.createHash('sha1').update(base + '|' + seen[base]).digest('hex').slice(0, 16),
    booked_at: r[C.date].slice(0, 10),
    amount_cents: amountCents,
    currency: 'EUR',
    amount_eur_cents: amountCents,
    counterparty: r[C.partner] || null,
    description: [r[C.type], r[C.reference]].filter(Boolean).join(' · ') || null,
    raw: Object.fromEntries(header.map((h, i) => [h, r[i]])),
  } };
});
"""

UPSERT_N26_ACCOUNT = """
const [acct] = await this.helpers.httpRequest({
  method: 'POST',
  url: `${$env.SUPABASE_URL}/rest/v1/accounts?on_conflict=provider,external_id`,
  headers: { apikey: $env.SUPABASE_SERVICE_ROLE_KEY, Authorization: `Bearer ${$env.SUPABASE_SERVICE_ROLE_KEY}`,
             Prefer: 'resolution=merge-duplicates,return=representation' },
  body: [{ provider: 'n26', name: 'N26 Main', currency: 'EUR', external_id: 'main' }], json: true,
});
return $input.all().map(i => ({ json: { ...i.json, account_id: acct.id } }));
"""

n26_nodes = [
    node("N26 CSV upload", "n8n-nodes-base.webhook", 2, [0, 300], {
        "httpMethod": "POST", "path": "n26-csv", "responseMode": "lastNode",
        "options": {"binaryPropertyName": "file"},
    }),
    node("Parse N26 CSV", "n8n-nodes-base.code", 2, [220, 300],
         {"mode": "runOnceForAllItems", "jsCode": N26_PARSE}),
    node("Upsert N26 account", "n8n-nodes-base.code", 2, [440, 300],
         {"mode": "runOnceForAllItems", "jsCode": UPSERT_N26_ACCOUNT}),
    http("Upsert N26 transactions", [660, 300], "POST",
         "={{ $env.SUPABASE_URL }}/rest/v1/transactions?on_conflict=account_id,external_id",
         body_expr="={{ JSON.stringify($json) }}",
         headers={"parameters": SUPABASE_HEADERS["parameters"][:2] + [
             {"name": "Prefer", "value": "resolution=merge-duplicates"}]}),
]

def write(name, title, nodes_):
    order = [n["name"] for n in nodes_]
    connections = {a: {"main": [[{"node": b, "type": "main", "index": 0}]]} for a, b in zip(order, order[1:])}
    wf = {"name": title, "nodes": nodes_, "connections": connections,
          "settings": {"executionOrder": "v1"}, "active": False}
    out = ROOT / "n8n" / "workflows" / f"{name}.json"
    out.write_text(json.dumps(wf, indent=2, ensure_ascii=False) + "\n")
    print(f"wrote {out.relative_to(ROOT)}")


write("receipt-ingest", "Receipt ingest: photo to categorised line items", nodes)
write("wise-sync", "Wise sync: daily statements to transactions", wise_nodes)
write("n26-csv-import", "N26 CSV import: export to transactions", n26_nodes)
