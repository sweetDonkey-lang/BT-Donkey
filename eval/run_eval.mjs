// Extraction accuracy eval: runs the labelled receipts through a provider with the
// exact prompt and schema the n8n workflow uses, and scores the answers.
//
// Usage:
//   GEMINI_API_KEY=... node eval/run_eval.mjs                 # default: gemini
//   RECEIPT_PROVIDER=ollama node eval/run_eval.mjs
//   RECEIPT_PROVIDER=anthropic ANTHROPIC_API_KEY=... node eval/run_eval.mjs   (npm i @anthropic-ai/sdk)
import { readFileSync, writeFileSync, mkdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..');
const PROMPT = readFileSync(join(ROOT, 'extraction/prompt.md'), 'utf8');
const SCHEMA = JSON.parse(readFileSync(join(ROOT, 'extraction/receipt.schema.json'), 'utf8'));
const TRUTH = JSON.parse(readFileSync(join(ROOT, 'eval/receipts/truth.json'), 'utf8'));
const sql = readFileSync(join(ROOT, 'supabase/migrations/001_init.sql'), 'utf8');
const CATEGORIES = [...sql.slice(sql.lastIndexOf('insert into categories')).matchAll(/\('([^']+)'\)/g)].map(m => m[1]);

const provider = (process.env.RECEIPT_PROVIDER || 'gemini').toLowerCase();
const model = process.env.RECEIPT_MODEL || {
  selftest: 'truth', gemini: 'gemini-flash-latest', anthropic: 'claude-opus-5-5', ollama: 'qwen2.5vl',
}[provider];
const context = `Categories: ${CATEGORIES.join(', ')}\n\nCategory rules:\n(none yet)`;

async function extract(b64, t) {
  if (provider === 'selftest') {  // returns the right answer: checks the scorer itself
    const total = t.lines.reduce((s, l) => s + l.total, 0);
    return { merchant: t.merchant, purchased_at: t.purchased_at, total, currency: 'EUR', items: t.lines.map(l => ({
      raw_text: l.raw, name: l.raw, quantity: l.qty, unit_price: l.unit, total: l.total, vat_rate: l.vat, item_type: l.type, category: l.category })) };
  }
  if (provider === 'gemini') {
    const res = await fetch(`https://generativelanguage.googleapis.com/v1beta/models/${model}:generateContent`, {
      method: 'POST',
      headers: { 'content-type': 'application/json', 'x-goog-api-key': process.env.GEMINI_API_KEY },
      body: JSON.stringify({
        systemInstruction: { parts: [{ text: PROMPT }] },
        contents: [{ role: 'user', parts: [{ inline_data: { mime_type: 'image/png', data: b64 } }, { text: context }] }],
        generationConfig: { responseMimeType: 'application/json', responseJsonSchema: SCHEMA, temperature: 0 },
      }),
    });
    const j = await res.json();
    if (!res.ok) throw new Error(JSON.stringify(j).slice(0, 300));
    return JSON.parse(j.candidates[0].content.parts.map(p => p.text ?? '').join(''));
  }
  if (provider === 'ollama') {
    const res = await fetch(`${process.env.OLLAMA_URL || 'http://localhost:11434'}/api/chat`, {
      method: 'POST',
      body: JSON.stringify({ model, stream: false, format: SCHEMA, options: { temperature: 0 },
        messages: [{ role: 'system', content: PROMPT }, { role: 'user', content: context, images: [b64] }] }),
    });
    return JSON.parse((await res.json()).message.content);
  }
  if (provider === 'anthropic') {
    const { default: Anthropic } = await import('@anthropic-ai/sdk');
    const client = new Anthropic();
    const msg = await client.messages.create({
      model, max_tokens: 16000, system: PROMPT,
      output_config: { effort: 'low', format: { type: 'json_schema', schema: SCHEMA } },
      messages: [{ role: 'user', content: [
        { type: 'image', source: { type: 'base64', media_type: 'image/png', data: b64 } },
        { type: 'text', text: context },
      ] }],
    });
    if (msg.stop_reason !== 'end_turn') throw new Error(`stop_reason=${msg.stop_reason}`);
    return JSON.parse(msg.content.find(b => b.type === 'text').text);
  }
  throw new Error(`Unknown provider ${provider}`);
}

const cents = v => Math.round(Number(v) * 100);
const norm = s => String(s).toLowerCase().replace(/[^a-z0-9äöüß]/g, '');

function score(truth, got) {
  const truthTotal = truth.lines.reduce((s, l) => s + cents(l.total), 0);
  // Match each true line to the predicted line with the same raw text (or failing that, same amount)
  const pool = [...got.items];
  let found = 0, amountOk = 0, vatOk = 0, typeOk = 0, catOk = 0;
  for (const l of truth.lines) {
    let i = pool.findIndex(p => norm(p.raw_text) === norm(l.raw));
    if (i < 0) i = pool.findIndex(p => cents(p.total) === cents(l.total));
    if (i < 0) continue;
    const p = pool.splice(i, 1)[0];
    found++;
    if (cents(p.total) === cents(l.total)) amountOk++;
    if (Number(p.vat_rate) === l.vat) vatOk++;
    if (p.item_type === l.type) typeOk++;
    if (p.category === l.category) catOk++;
  }
  const n = truth.lines.length;
  return {
    total: cents(got.total) === truthTotal,
    itemsAddUp: got.items.reduce((s, i) => s + cents(i.total), 0) === cents(got.total),
    date: String(got.purchased_at || '').slice(0, 16) === truth.purchased_at.slice(0, 16),
    lineRecall: found / n,
    extraLines: pool.length,
    amount: amountOk / n, vat: vatOk / n, type: typeOk / n, category: catOk / n,
  };
}

const results = [];
for (const t of TRUTH) {
  const b64 = readFileSync(join(ROOT, 'eval/receipts', t.file)).toString('base64');
  const started = Date.now();
  try {
    const got = await extract(b64, t);
    results.push({ file: t.file, ms: Date.now() - started, ...score(t, got), output: got });
  } catch (e) {
    results.push({ file: t.file, error: e.message });
  }
  const r = results.at(-1);
  console.log(r.error ? `${t.file}: ERROR ${r.error}` :
    `${t.file}: total ${r.total ? '✓' : '✗'}  lines ${(r.lineRecall * 100).toFixed(0)}%  amounts ${(r.amount * 100).toFixed(0)}%  ` +
    `VAT ${(r.vat * 100).toFixed(0)}%  type ${(r.type * 100).toFixed(0)}%  category ${(r.category * 100).toFixed(0)}%  (${r.ms} ms)`);
}

const ok = results.filter(r => !r.error);
const avg = k => ok.length ? ok.reduce((s, r) => s + Number(r[k]), 0) / ok.length : 0;
const summary = {
  provider, model, receipts: results.length, errors: results.length - ok.length,
  totalCorrect: avg('total'), itemsAddUp: avg('itemsAddUp'), date: avg('date'),
  lineRecall: avg('lineRecall'), amount: avg('amount'), vat: avg('vat'), type: avg('type'), category: avg('category'),
  avgMs: Math.round(avg('ms')),
};
console.log('\nSummary', Object.fromEntries(Object.entries(summary).map(([k, v]) => [k, typeof v === 'number' && v <= 1 && !['receipts', 'errors', 'avgMs'].includes(k) ? `${(v * 100).toFixed(0)}%` : v])));

mkdirSync(join(ROOT, 'eval/results'), { recursive: true });
writeFileSync(join(ROOT, `eval/results/${provider}-${model.replace(/[^\w.-]/g, '_')}.json`), JSON.stringify({ summary, results }, null, 2));
