{
const P = JSON.parse(document.getElementById('page').textContent);
const $ = id => document.getElementById(id);
const esc = H.esc;
const store = (k, v) => { try { if (v === undefined) return JSON.parse(localStorage.getItem(k)); localStorage.setItem(k, JSON.stringify(v)); } catch (e) { return null; } };
const copy = async (text, msg) => { try { await navigator.clipboard.writeText(text); msg.textContent = 'Copied.'; } catch (e) { msg.textContent = text; } };

// ------------------------------------------------------------ calculator pages
if (P.type === 'calc') {
  const box = $('calc'), F = P.fields, today = H.iso(new Date());
  const saved = store('c:' + P.slug) || {};
  const def = k => { const f = F.find(f => f[0] === k); return f[2] === 'today' ? today : f[2]; };
  for (const f of F) { const el = $('i-' + f[0]); if (el && saved[f[0]] != null && saved[f[0]] !== '') el.value = saved[f[0]]; else if (el && f[2] === 'today') el.value = today; }
  const read = () => Object.assign({}, ...F.map(([k, , , kind]) => { const raw = $('i-' + k).value;
    return { [k]: kind === 's' || kind === 'd' || kind === 't' || kind === 'x' ? raw : Math.max(0, parseFloat(raw) || 0) }; }));
  let last = '';
  const draw = () => { const v = read(), o = RUN[P.run](v);
    $('lead').textContent = o.lead; $('big').textContent = o.big; $('big').className = 'big' + (o.red ? ' r' : '');
    $('sub').textContent = o.sub || ''; $('bars').innerHTML = o.bars || ''; last = o.copy || ''; store('c:' + P.slug, v); };
  box.addEventListener('input', draw); box.addEventListener('change', draw);
  $('reset').addEventListener('click', () => { for (const f of F) $('i-' + f[0]).value = def(f[0]); draw(); });
  $('copy').addEventListener('click', () => copy(last + ' ' + location.href.split('#')[0], $('msg')));
  draw();
}

// ------------------------------------------------------------ unit converter
const U = P.units;
const toBase = CONV.toBase, fromBase = CONV.fromBase;
const fmt = x => !isFinite(x) ? '–' : Math.abs(x) >= 1e12 || (x !== 0 && Math.abs(x) < 1e-6) ? x.toPrecision(6) : String(Number(x.toPrecision(10)));
if (P.type === 'convert') {
  const a = $('ca'), b = $('cb'), fa = $('fa'), fb = $('fb');
  const conv = (src, dst, su, du) => { const x = parseFloat(src.value); dst.value = src.value === '' || !isFinite(x) ? '' : fmt(fromBase(U.units[du.value], toBase(U.units[su.value], x))); line(); };
  const low = n => n.replace(/\s*\(.*?\)/g, '').split(' ').map(w => w.length > 1 && w === w.toUpperCase() ? w : w.toLowerCase()).join(' ');
  const one = n => { n = low(n); const [h, ...t] = n.split(' per '), w = h.split(' '), l = w.pop();
    return [...w, ({ feet: 'foot', inches: 'inch' })[l] || (l.endsWith('s') && l !== 'celsius' ? l.slice(0, -1) : l)].join(' ') + (t.length ? ' per ' + t.join(' per ') : ''); };
  const name = (x, u) => Number(x) === 1 ? one(U.units[u][0]) : low(U.units[u][0]);
  const line = () => { const x = parseFloat(a.value); $('cline').textContent = isFinite(x) && b.value !== '' ? `${fmt(x)} ${name(x, fa.value)} = ${b.value} ${name(b.value, fb.value)}` : ''; };
  a.addEventListener('input', () => conv(a, b, fa, fb)); b.addEventListener('input', () => conv(b, a, fb, fa));
  fa.addEventListener('change', () => conv(a, b, fa, fb)); fb.addEventListener('change', () => conv(a, b, fa, fb));
  $('swap').addEventListener('click', () => { const t = fa.value; fa.value = fb.value; fb.value = t; conv(a, b, fa, fb); });
  conv(a, b, fa, fb);
}

// ------------------------------------------------------------ keypad calculator
const kp = $('keypad');
if (kp) {
  const d = $('kd'), r = $('kr'), hist = $('kh');
  let deg = store('kp:deg') !== false, H2 = store('kp:hist') || [];
  const live = () => { try { r.textContent = d.value.trim() ? '= ' + EXPR.show(EXPR.evaluate(d.value, deg)) : ''; } catch (e) { r.textContent = ''; } };
  const drawHist = () => { hist.innerHTML = H2.slice(-5).reverse().map(h => `<li><button type="button" data-e="${esc(h[0])}">${esc(h[0])} = <b>${esc(h[1])}</b></button></li>`).join(''); };
  const ins = t => { const s = d.selectionStart ?? d.value.length, e = d.selectionEnd ?? d.value.length; d.value = d.value.slice(0, s) + t + d.value.slice(e); d.focus(); d.setSelectionRange(s + t.length, s + t.length); live(); };
  const equals = () => { try { const v = EXPR.show(EXPR.evaluate(d.value, deg)); if (d.value.trim()) { H2.push([d.value, v]); H2 = H2.slice(-20); store('kp:hist', H2); drawHist(); } d.value = v === 'Error' ? '' : v; r.textContent = v === 'Error' ? 'Error' : ''; } catch (e) { r.textContent = 'Check the brackets and signs'; } };
  kp.addEventListener('click', e => { const k = e.target.closest('button'); if (!k) return; const v = k.dataset.k;
    if (v === '=') equals(); else if (v === 'C') { d.value = ''; live(); } else if (v === 'del') { d.value = d.value.slice(0, -1); live(); }
    else if (v === 'deg') { deg = !deg; store('kp:deg', deg); k.textContent = deg ? 'Deg' : 'Rad'; live(); }
    else if (v === 'sci') { kp.classList.toggle('sci'); k.setAttribute('aria-pressed', kp.classList.contains('sci')); }
    else if (v) ins(v); });
  hist.addEventListener('click', e => { const b = e.target.closest('button'); if (b) { d.value = b.dataset.e; live(); } });
  d.addEventListener('input', live);
  d.addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === '=') { e.preventDefault(); equals(); } else if (e.key === 'Escape') { d.value = ''; live(); } });
  const dk = kp.querySelector('[data-k=deg]'); if (dk) dk.textContent = deg ? 'Deg' : 'Rad';
  drawHist();
}

// ------------------------------------------------------------ search
const q = $('q');
if (q && P.items) {
  const out = $('qr');
  const run = () => { const t = q.value.trim().toLowerCase(); if (!t) { out.innerHTML = ''; return; }
    const words = t.split(/\s+/), hits = P.items.filter(it => words.every(w => it.k.includes(w))).slice(0, 8);
    out.innerHTML = hits.length ? hits.map(it => `<li><a href="${esc(it.u)}">${esc(it.n)}</a></li>`).join('') : '<li class="note">No match. Try a shorter word.</li>'; };
  q.addEventListener('input', run);
  $('search').addEventListener('submit', e => { e.preventDefault(); const a = out.querySelector('a'); if (a) location.href = a.href; });
}
}
