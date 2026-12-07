// Renders the labelled receipts in receipts/truth.json to PNG photos-of-paper,
// so the eval has images whose correct answer we know exactly.
// Usage: node eval/render_receipts.mjs
import { createRequire } from 'node:module';
const { chromium } = createRequire(import.meta.url)('playwright'); // npm i -D playwright if missing
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const dir = join(dirname(fileURLToPath(import.meta.url)), 'receipts');
const receipts = JSON.parse(readFileSync(join(dir, 'truth.json'), 'utf8'));
const de = n => n.toFixed(2).replace('.', ',');
const code = v => (v === 7 ? 'A' : 'B');

function html(r) {
  const total = r.lines.reduce((s, l) => s + l.total, 0);
  const vat = [7, 19].map(rate => {
    const gross = r.lines.filter(l => l.vat === rate).reduce((s, l) => s + l.total, 0);
    const net = gross / (1 + rate / 100);
    return { rate, gross, net, tax: gross - net };
  }).filter(v => Math.abs(v.gross) > 0.001);
  const d = new Date(r.purchased_at);
  const lines = r.lines.map(l => {
    const qtyLine = l.qty !== 1 ? `<div class="r"><span>&nbsp;&nbsp;${l.qty} x ${de(l.unit)}</span><span></span></div>` : '';
    return `${qtyLine}<div class="r"><span>${l.raw}</span><span>${de(l.total)} ${code(l.vat)}</span></div>`;
  }).join('');
  const paid = r.payment === 'cash'
    ? `<div class="r"><span>BAR</span><span>${de(Math.ceil(total / 5) * 5)}</span></div><div class="r"><span>Rückgeld</span><span>${de(Math.ceil(total / 5) * 5 - total)}</span></div>`
    : `<div class="r"><span>Geg. EC-Karte</span><span>EUR ${de(total)}</span></div>`;
  return `<!doctype html><meta charset="utf-8"><style>
    body{margin:0;background:#8a8378;padding:40px;width:fit-content}
    .p{width:330px;background:#fbfaf5;padding:24px 20px;font:13px/1.35 "Courier New",monospace;color:#222;transform:rotate(${(Math.random() * 3 - 1.5).toFixed(2)}deg);box-shadow:0 4px 18px rgba(0,0,0,.35);filter:contrast(.92) blur(.25px)}
    .c{text-align:center;white-space:pre-line;margin-bottom:12px}.r{display:flex;justify-content:space-between;gap:8px}
    .b{font-weight:bold;font-size:15px;border-top:1px dashed #555;border-bottom:1px dashed #555;margin:8px 0;padding:4px 0}
    .s{margin-top:12px;font-size:11px}
  </style><div class="p"><div class="c"><b>${r.merchant.toUpperCase()}</b>\n${r.address}</div>
  <div class="r"><span></span><span>EUR</span></div>${lines}
  <div class="r b"><span>SUMME</span><span>${de(total)}</span></div>${paid}
  <div class="s"><div class="r"><span>Steuer</span><span>%</span><span>Netto</span><span>Steuer</span><span>Brutto</span></div>
  ${vat.map(v => `<div class="r"><span>${code(v.rate)}=</span><span>${v.rate},0%</span><span>${de(v.net)}</span><span>${de(v.tax)}</span><span>${de(v.gross)}</span></div>`).join('')}</div>
  <div class="c" style="margin-top:12px">${d.toLocaleDateString('de-DE')} ${d.toTimeString().slice(0, 5)}  Bon 4711 Kasse 3\nVielen Dank für Ihren Einkauf!</div></div>`;
}

const browser = await chromium.launch();
const page = await browser.newPage({ deviceScaleFactor: 2 });
for (const r of receipts) {
  await page.setContent(html(r));
  await page.locator('body').screenshot({ path: join(dir, r.file) });
  console.log('rendered', r.file);
}
await browser.close();
