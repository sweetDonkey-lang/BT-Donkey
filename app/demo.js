// Demo mode: an in-memory stand-in for the small part of the Supabase client the app uses,
// filled with made-up sample data. Nothing leaves the browser and nothing is saved:
// reloading the page starts the demo fresh. Open the app with ?demo to use it.
(function () {
  const now = new Date();
  const at = (daysAgo, h, m) => { const d = new Date(now); d.setDate(d.getDate() - daysAgo); d.setHours(h, m, 0, 0); return d.toISOString(); };
  const day = daysAgo => at(daysAgo, 12, 0).slice(0, 10);
  const monthKey = d => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-01`;
  const cents = eur => Math.round(eur * 100);
  let seq = 0; const id = p => `${p}-${++seq}`;

  // Starter categories from supabase/migrations/001_init.sql, a few with a monthly budget.
  const budgets = { Groceries: 300, 'Eating out': 120, 'Coffee & snacks': 40, 'Drugstore & household': 60, Transport: 60 };
  const categories = ['Groceries', 'Drugstore & household', 'Eating out', 'Coffee & snacks', 'Transport', 'Rent & utilities',
    'Internet & phone', 'Health', 'Clothing', 'Entertainment', 'Travel', 'Subscriptions', 'Admin & fees', 'Gifts', 'Other']
    .map(name => ({ id: 'cat-' + name.toLowerCase().replace(/[^a-z]+/g, '-'), name, monthly_budget_cents: budgets[name] ? cents(budgets[name]) : null }));
  const cat = name => categories.find(c => c.name === name).id;

  const accounts = { n26: { provider: 'n26' }, wise: { provider: 'wise' } };
  const transactions = [];
  const tx = (daysAgo, eur, counterparty, account, category, receipt) => {
    const t = { id: id('tx'), booked_at: day(daysAgo), amount_cents: cents(eur), currency: 'EUR', counterparty, accounts: accounts[account], category_id: category ? cat(category) : null };
    transactions.push(t); return t.id;
  };

  const receipts = [], items = [], photos = {};
  // Lines: [printed text, readable name, qty, line total €, VAT %, type, category]
  function addReceipt({ merchant, address, daysAgo, h, m, payment, photo, lines, confidence = 0.96, txId = null, status = 'extracted' }) {
    const r = {
      id: id('r'), status, image_path: photo ? `receipts/${photo}` : 'receipts/none', source: 'app', merchant, merchant_address: address,
      purchased_at: at(daysAgo, h, m), created_at: at(daysAgo, h, m + 3), currency: 'EUR', payment_method: payment,
      total_cents: lines.reduce((a, l) => a + cents(l[3]), 0), transaction_id: txId, confidence, error: null, model: 'gemini-flash-lite-latest', attempts: 0,
    };
    receipts.push(r);
    lines.forEach(([raw, name, qty, total, vat, type, category], i) => items.push({
      id: id('i'), receipt_id: r.id, position: i + 1, raw_text: raw, name, quantity: qty, unit_price_cents: cents(total / qty),
      total_cents: cents(total), vat_rate: vat, item_type: type, category_id: cat(category), suggested_category_id: cat(category), category_source: 'ai',
    }));
    return r;
  }

  // The four labelled receipts from eval/receipts, as the reader extracts them.
  addReceipt({ merchant: 'REWE', address: 'Torstraße 112, 10119 Berlin', daysAgo: 1, h: 18, m: 42, payment: 'card', photo: 'demo/01-rewe.png',
    txId: tx(1, -6.00, 'REWE Markt GmbH', 'n26'), lines: [
      ['BIO VOLLM. 1,5%', 'Organic milk 1.5%', 1, 1.19, 7, 'product', 'Groceries'],
      ['BANANE CHIQUITA', 'Bananas', 1, 1.79, 7, 'product', 'Groceries'],
      ['VOLVIC 1,5L', 'Volvic water 1.5 l', 2, 1.78, 19, 'product', 'Groceries'],
      ['PFAND 0,25 EUR', 'Bottle deposit', 2, 0.50, 19, 'deposit', 'Groceries'],
      ['SPUELM. ZITRONE', 'Washing-up liquid, lemon', 1, 1.45, 19, 'product', 'Drugstore & household'],
      ['LEERGUT', 'Empties returned', 1, -2.00, 19, 'deposit_return', 'Groceries'],
      ['KUEHNE SENF MITTELSCH.', 'Kühne mustard, medium hot', 1, 1.29, 7, 'product', 'Groceries']] });
  addReceipt({ merchant: 'dm-drogerie markt', address: 'Schönhauser Allee 80, 10439 Berlin', daysAgo: 3, h: 11, m: 5, payment: 'card', photo: 'demo/02-dm.png',
    txId: tx(3, -8.12, 'dm-drogerie markt', 'n26'), lines: [
      ['Balea Duschgel Men', 'Balea shower gel', 1, 0.95, 19, 'product', 'Drugstore & household'],
      ['dmBio Haferdrink', 'Organic oat drink', 3, 2.97, 7, 'product', 'Groceries'],
      ['Denkmit Allzweckrein.', 'All-purpose cleaner', 1, 1.25, 19, 'product', 'Drugstore & household'],
      ['Ibuprofen 400 akut', 'Ibuprofen 400 mg', 1, 2.95, 19, 'product', 'Health']] });
  addReceipt({ merchant: 'Lidl', address: 'Frankfurter Allee 71, 10247 Berlin', daysAgo: 5, h: 19, m: 17, payment: 'card', photo: 'demo/03-lidl.png',
    txId: tx(5, -14.20, 'Lidl sagt Danke', 'n26'), lines: [
      ['Rinderhackfl. 500g', 'Minced beef 500 g', 1, 4.49, 7, 'product', 'Groceries'],
      ['Preisvorteil', 'Discount', 1, -0.90, 7, 'discount', 'Groceries'],
      ['Brezel', 'Pretzel', 4, 1.40, 7, 'product', 'Groceries'],
      ['Toilettenpap. 3lg', 'Toilet paper, 3-ply', 1, 3.99, 19, 'product', 'Drugstore & household'],
      ['Pils 0,5l', 'Pilsner 0.5 l', 6, 4.74, 19, 'product', 'Groceries'],
      ['Pfand', 'Bottle deposit', 6, 0.48, 19, 'deposit', 'Groceries']] });
  addReceipt({ merchant: 'Bäckerei Siebert', address: 'Schliemannstr. 25, 10437 Berlin', daysAgo: 6, h: 8, m: 12, payment: 'cash', photo: 'demo/04-baeckerei.png',
    lines: [
      ['Cappuccino', 'Cappuccino', 1, 3.20, 19, 'product', 'Coffee & snacks'],
      ['Franzbrötchen', 'Cinnamon pastry', 1, 2.40, 7, 'product', 'Coffee & snacks'],
      ['Roggenbrot 750g', 'Rye bread 750 g', 1, 4.10, 7, 'product', 'Groceries']] });
  // One the reader was unsure about, so the app flags it for a check.
  addReceipt({ merchant: 'Späti am Kiez', address: 'Kastanienallee 12, 10435 Berlin', daysAgo: 2, h: 22, m: 40, payment: 'cash', confidence: 0.62,
    lines: [
      ['Club Mate 0,5', 'Club-Mate 0.5 l', 2, 3.00, 19, 'product', 'Coffee & snacks'],
      ['Pfand', 'Bottle deposit', 2, 0.16, 19, 'deposit', 'Coffee & snacks'],
      ['Chips Paprika', 'Paprika crisps', 1, 1.79, 7, 'product', 'Coffee & snacks']] });

  // Card payments without a receipt: categorised from the bank feed alone.
  tx(0, -12.90, 'Kebab Haus am Kiez', 'n26', 'Eating out');
  tx(2, -58.00, 'BVG Deutschlandticket', 'n26', 'Transport');
  tx(4, -10.99, 'Spotify', 'wise', 'Subscriptions');
  tx(4, -34.50, 'Pho Corner Mitte', 'n26', 'Eating out');
  tx(7, -19.99, 'Vodafone', 'n26', 'Internet & phone');
  tx(8, 250.00, 'Top-up from N26', 'wise');
  tx(9, -42.30, 'EDEKA Ostseestraße', 'n26', 'Groceries');
  tx(11, -9.90, 'Kino am Platz', 'wise', 'Entertainment');

  // Spending in earlier months, as if the app had been in use since the spring.
  const history = [];
  const base = { Groceries: 225, 'Eating out': 80, 'Coffee & snacks': 26, 'Drugstore & household': 34, Transport: 58,
    Subscriptions: 11, 'Internet & phone': 20, Entertainment: 24, Health: 9, Other: 12 };
  for (let back = 1; back <= 7; back++) {
    const month = monthKey(new Date(now.getFullYear(), now.getMonth() - back, 1));
    Object.entries(base).forEach(([name, eur], k) => {
      const wobble = 1 + 0.28 * Math.sin(back * 1.9 + k * 2.3);
      history.push({ month, category_id: cat(name), spent_cents: cents(eur * wobble) });
    });
    if (back === 3) history.push({ month, category_id: cat('Travel'), spent_cents: cents(186.4) });
    if (back === 5) history.push({ month, category_id: cat('Clothing'), spent_cents: cents(64.95) });
  }

  // Same rules as the monthly_spend view: receipt lines, plus outgoing bank payments no receipt explains.
  function monthlySpend() {
    const rows = [...history], add = (month, category_id, spent_cents) => rows.push({ month, category_id, spent_cents });
    for (const i of items) {
      const r = receipts.find(r => r.id === i.receipt_id);
      if (r && (r.status === 'extracted' || r.status === 'reviewed')) add(monthKey(new Date(r.purchased_at)), i.category_id, i.total_cents);
    }
    for (const t of transactions) if (t.amount_cents < 0 && !receipts.some(r => r.transaction_id === t.id)) add(monthKey(new Date(t.booked_at + 'T12:00')), t.category_id, -t.amount_cents);
    return rows;
  }

  // What the simulated reader "finds" on a photo snapped in the demo.
  const samples = [
    { merchant: 'EDEKA', address: 'Ostseestraße 8, 10409 Berlin', payment: 'card', lines: [
      ['GOUDA JUNG 400G', 'Young Gouda 400 g', 1, 3.29, 7, 'product', 'Groceries'],
      ['TOMATEN RISPEN', 'Vine tomatoes', 1, 2.49, 7, 'product', 'Groceries'],
      ['BARILLA SPAGH. 500G', 'Barilla spaghetti 500 g', 2, 3.58, 7, 'product', 'Groceries'],
      ['ZEWA KUECHENROLLE', 'Kitchen roll', 1, 2.95, 19, 'product', 'Drugstore & household']] },
    { merchant: 'Rossmann', address: 'Greifswalder Str. 2, 10405 Berlin', payment: 'card', lines: [
      ['ISANA ZAHNCREME', 'Toothpaste', 1, 0.95, 19, 'product', 'Drugstore & household'],
      ['ALTERRA SHAMPOO', 'Shampoo', 1, 2.49, 19, 'product', 'Drugstore & household'],
      ['ENERGY BALLS', 'Energy balls', 1, 1.99, 7, 'product', 'Coffee & snacks']] },
  ];
  let sampleIndex = 0;
  function simulateRead(r) {
    setTimeout(() => { if (r.status === 'pending') r.status = 'processing'; }, 2500);
    setTimeout(() => {
      if (r.status !== 'processing' || !receipts.includes(r)) return;
      const s = samples[sampleIndex++ % samples.length];
      for (let k = items.length - 1; k >= 0; k--) if (items[k].receipt_id === r.id) items.splice(k, 1);
      s.lines.forEach(([raw, name, qty, total, vat, type, category], i) => items.push({
        id: id('i'), receipt_id: r.id, position: i + 1, raw_text: raw, name, quantity: qty, unit_price_cents: cents(total / qty),
        total_cents: cents(total), vat_rate: vat, item_type: type, category_id: cat(category), suggested_category_id: cat(category), category_source: 'ai',
      }));
      Object.assign(r, { status: 'extracted', merchant: s.merchant, merchant_address: s.address, payment_method: s.payment,
        purchased_at: new Date().toISOString(), total_cents: s.lines.reduce((a, l) => a + cents(l[3]), 0), confidence: 0.95 });
    }, 6000);
  }

  const tables = { categories, receipts, receipt_items: items, transactions };
  const copy = o => JSON.parse(JSON.stringify(o));

  // A thenable query builder that understands the calls index.html makes.
  function query(table) {
    let op = 'select', payload = null, one = false, limit = Infinity, order = null;
    const filters = [];
    const q = {
      select() { return q; },
      insert(row) { op = 'insert'; payload = row; return q; },
      update(patch) { op = 'update'; payload = patch; return q; },
      delete() { op = 'delete'; return q; },
      eq(col, val) { filters.push(r => r[col] === val); return q; },
      order(col, { ascending = true } = {}) { order = { col, dir: ascending ? 1 : -1 }; return q; },
      limit(n) { limit = n; return q; },
      single() { one = true; return q; },
      then(resolve, reject) { return Promise.resolve().then(run).then(resolve, reject); },
    };
    function run() {
      if (table === 'monthly_spend') return { data: monthlySpend(), error: null };
      const rows = tables[table];
      const match = rows.filter(r => filters.every(f => f(r)));
      if (op === 'insert') {
        const r = { id: id('r'), created_at: new Date().toISOString(), purchased_at: null, merchant: null, total_cents: null, confidence: null, error: null, attempts: 0, transaction_id: null, ...payload };
        rows.push(r); if (table === 'receipts') simulateRead(r);
        return { data: null, error: null };
      }
      if (op === 'update') {
        match.forEach(r => { Object.assign(r, payload); if (table === 'receipts' && payload.status === 'pending') simulateRead(r); });
        return { data: null, error: null };
      }
      if (op === 'delete') {
        match.forEach(r => rows.splice(rows.indexOf(r), 1));
        if (table === 'receipts') for (let k = items.length - 1; k >= 0; k--) if (match.some(r => r.id === items[k].receipt_id)) items.splice(k, 1);
        return { data: null, error: null };
      }
      let out = [...match];
      if (order) out.sort((a, b) => (a[order.col] > b[order.col] ? 1 : a[order.col] < b[order.col] ? -1 : 0) * order.dir);
      out = copy(out.slice(0, limit));
      if (one) return out.length ? { data: out[0], error: null } : { data: null, error: { message: 'Not found' } };
      return { data: out, error: null };
    }
    return q;
  }

  const user = { id: 'demo-user', email: 'demo@example.com' };
  window.createDemoClient = () => ({
    from: query,
    rpc: async (name, args) => {
      if (name === 'recategorise_item') {
        const i = items.find(i => i.id === args.item_id);
        if (i) Object.assign(i, { category_id: args.new_category, category_source: 'user' });
      }
      return { data: null, error: null };
    },
    auth: {
      getSession: async () => ({ data: { session: { user } } }),
      getUser: async () => ({ data: { user } }),
      signInWithPassword: async () => ({ error: null }),
      signOut: async () => ({ error: null }),
      onAuthStateChange: () => ({ data: { subscription: { unsubscribe() {} } } }),
    },
    storage: {
      from: () => ({
        upload: async (path, blob) => { photos[path] = URL.createObjectURL(blob); return { error: null }; },
        createSignedUrl: async path => ({ data: photos[path] ? { signedUrl: photos[path] } : path.startsWith('demo/') ? { signedUrl: path } : null }),
        remove: async paths => { paths.forEach(p => delete photos[p]); return { error: null }; },
      }),
    },
  });
})();
