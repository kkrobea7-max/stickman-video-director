// My Money Maths page behaviour. Builds every result with DOM calls and textContent only:
// no innerHTML, no eval, no inline styles (the site's CSP forbids them). Inputs come from
// the page's own form or the address and are parsed to bounded numbers before any maths runs.
(function () {
  'use strict';
  var dataEl = document.getElementById('page');
  if (!dataEl) return;
  var P = JSON.parse(dataEl.textContent);
  var $ = function (id) { return document.getElementById(id); };
  var h = function (tag, cls, text) { var e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = String(text); return e; };
  var SVG = 'http://www.w3.org/2000/svg';
  var s = function (tag, attrs) { var e = document.createElementNS(SVG, tag); for (var k in attrs) e.setAttribute(k, attrs[k]); return e; };
  var clear = function (e) { while (e.firstChild) e.removeChild(e.firstChild); return e; };

  // ---------------------------------------------------------------- menu (all pages)
  var menu = $('menu-btn');
  if (menu) menu.addEventListener('click', function () { var o = document.body.classList.toggle('menu-open'); menu.setAttribute('aria-expanded', String(o)); });

  if (P.type !== 'calc') return;
  var F = P.fields, form = $('calc');

  // ---------------------------------------------------------------- parsing (the only way values enter)
  // Returns {x, why}: a number inside the field's limits, and what was wrong if it had to be changed.
  // x is null when the text isn't a number at all. Accepts $, %, spaces, 1,234.50, 6,5 and 5k or 1.2m.
  var parse = function (raw, f) {
    var t = String(raw == null ? '' : raw).replace(/[$%\s]/g, '').replace(/^\u2212/, '-').toLowerCase();
    if (t === '') return { x: Math.max(0, f.min || 0), why: '' };
    var m = /^([+-]?)(\d[\d,]*\.?\d*|\.\d+)([km]?)$/.exec(t);
    if (!m) return { x: null, why: 'Enter a number, like ' + pretty(f.d == null ? 100 : f.d, f) + '.' };
    var d = /^\d+,\d{1,2}$/.test(m[2]) ? m[2].replace(',', '.') : m[2].replace(/,/g, '');   // 6,5 is six and a half
    var x = parseFloat(d) * (m[3] === 'k' ? 1e3 : m[3] === 'm' ? 1e6 : 1) * (m[1] === '-' ? -1 : 1), lo = f.min || 0;
    if (x < lo) return { x: lo, why: 'The lowest this takes is ' + pretty(lo, f) + ', so that\'s what the answer uses.' };
    if (x > f.cap) return { x: f.cap, why: 'The most this takes is ' + pretty(f.cap, f) + ', so that\'s what the answer uses.' };
    return { x: x, why: '' };
  };
  // How a number is written back into its box: thousands separators for money, plain otherwise.
  var show = function (x, f) { return f.unit === '$' ? Number(x).toLocaleString('en-US', { maximumFractionDigits: 2 }) : String(x); };
  var pretty = function (x, f) { return (f.unit === '$' ? '$' : '') + show(x, f) + (f.unit === '%' ? '%' : ''); };
  var DEBT = { bal: { unit: '$', cap: 1e7 }, apr: { unit: '%', cap: 500, d: 20 }, min: { unit: '$', cap: 1e6 } };
  // Mark a box as wrong (or right again) and say why underneath it.
  function flag(input, why) {
    var id = input.id + '-err', e = $(id);
    if (!why) { input.removeAttribute('aria-invalid'); input.removeAttribute('aria-describedby'); if (e) e.remove(); return; }
    if (!e) { e = h('p', 'err'); e.id = id; (input.closest('.fld, .dcell') || input.parentNode).appendChild(e); }
    if (e.textContent !== why) e.textContent = why;
    input.setAttribute('aria-invalid', 'true'); input.setAttribute('aria-describedby', id);
  }
  var good = {};   // the last usable number in each box, so a typo doesn't wreck the answer
  function readBox(input, f) {
    var p = parse(input.value, f);
    flag(input, p.why);
    if (p.x !== null) good[input.id] = p.x;
    return p.x !== null ? p.x : good[input.id] != null ? good[input.id] : Math.max(0, f.min || 0);
  }
  var optOk = function (f, val) { return f.opts.some(function (o) { return o[0] === val; }); };
  var cleanName = function (t, k) { t = String(t || '').replace(/[\u0000-\u001f\u007f<>]/g, '').trim().slice(0, 30); return t || 'Debt ' + (k + 1); };

  // ---------------------------------------------------------------- debts editor
  var debtBox = $('debt-rows');
  var debtField = F.filter(function (f) { return f.kind === 'debts'; })[0];
  var debtId = 0;
  function debtRow(d) {
    debtId++;
    var tr = h('div', 'drow'), cells = [['name', 'Name', 'text', d[0]], ['bal', 'Balance ($)', 'text', d[1]], ['apr', 'Rate (%)', 'text', d[2]], ['min', 'Minimum ($)', 'text', d[3]]];
    cells.forEach(function (c) {
      var lab = h('label', 'dcell'); lab.appendChild(h('span', null, c[1]));
      var inp = h('input'); inp.type = 'text'; inp.id = 'debt-' + debtId + '-' + c[0]; inp.value = c[0] === 'name' || c[3] === '' ? c[3] : show(c[3], DEBT[c[0]]); inp.dataset.f = c[0]; inp.maxLength = c[0] === 'name' ? 30 : 14; inp.autocomplete = 'off';
      if (c[0] !== 'name') {
        inp.inputMode = 'decimal';
        inp.addEventListener('blur', function () { var p = parse(inp.value, DEBT[c[0]]); if (p.x !== null && !p.why && inp.value.trim()) inp.value = show(p.x, DEBT[c[0]]); });
      }
      lab.appendChild(inp); tr.appendChild(lab);
    });
    var del = h('button', 'ghost del', 'Remove'); del.type = 'button';
    del.addEventListener('click', function () {
      if (debtBox.children.length < 2) return;
      var next = tr.nextElementSibling || tr.previousElementSibling;
      tr.remove(); rowsChanged(); edited(); next.querySelector('.del').focus();
    });
    tr.appendChild(del);
    return tr;
  }
  // Name each Remove button after its debt, and switch off what can't be used.
  function rowsChanged() {
    var rows = debtBox.children;
    Array.prototype.forEach.call(rows, function (tr, k) {
      var del = tr.querySelector('.del');
      del.disabled = rows.length < 2;
      del.setAttribute('aria-label', 'Remove ' + cleanName(tr.querySelector('[data-f=name]').value, k));
    });
    $('add-debt').disabled = rows.length >= 12;
  }
  function setDebts(list) { clear(debtBox); list.slice(0, 12).forEach(function (d) { debtBox.appendChild(debtRow(d)); }); rowsChanged(); }
  function readDebts() {
    return Array.prototype.map.call(debtBox.children, function (tr, k) {
      var g = function (n) { return tr.querySelector('[data-f=' + n + ']'); };
      return { name: cleanName(g('name').value, k), balance: readBox(g('bal'), DEBT.bal), rate: readBox(g('apr'), DEBT.apr), min: readBox(g('min'), DEBT.min) };
    });
  }
  if (debtBox) {
    $('add-debt').addEventListener('click', function () { if (debtBox.children.length < 12) { debtBox.appendChild(debtRow(['', '', '', ''])); rowsChanged(); debtBox.lastChild.querySelector('input').focus(); } });
    debtBox.addEventListener('input', rowsChanged);
  }

  // ---------------------------------------------------------------- read / write the form
  function read() {
    var v = {};
    F.forEach(function (f) {
      if (f.kind === 'debts') v.debts = readDebts();
      else if (f.kind === 'select') { var x = $('i-' + f.k).value; v[f.k] = /^\d+(\.\d+)?$/.test(x) ? Number(x) : x; }
      else v[f.k] = readBox($('i-' + f.k), f);
    });
    return v;
  }
  function setField(f, val) {
    if (f.kind === 'debts') return setDebts(val);
    if (f.kind === 'select') { $('i-' + f.k).value = String(val); return; }
    $('i-' + f.k).value = show(val, f);
    var r = $('r-' + f.k); if (r) r.value = String(val);
  }
  // A field with `alt` changes its slider when a select changes (salary or hourly rate).
  function tune() {
    F.forEach(function (f) {
      if (!f.alt) return;
      var on = $('i-' + f.alt.field).value === f.alt.value, r = $('r-' + f.k), x = r.value;
      r.max = String(on ? f.alt.hi : f.hi); r.step = String(on ? f.alt.step : f.step); r.value = x;
    });
  }

  // The visitor's numbers live after the # in the address. Browsers never send that part to
  // a server, not on reload and not as a referrer, so "nothing leaves your device" stays true.
  // Older links used ?; they still open, and are rewritten straight away.
  function fromURL(raw) {
    var q = new URLSearchParams(raw), any = false;
    F.forEach(function (f) {
      if (f.kind === 'debts') {
        var d = q.get('d'); if (!d) return;
        var one = function (t, spec) { var p = parse(t, spec); return p.x === null ? 0 : p.x; };
        setDebts(d.split('|').slice(0, 12).map(function (part, k) {
          var a = part.split('~');
          return [cleanName(a[0], k), one(a[1], DEBT.bal), one(a[2], DEBT.apr), one(a[3], DEBT.min)];
        }));
        any = true;
      } else if (q.has(f.k)) {
        var val = q.get(f.k);
        if (f.kind === 'select') { if (optOk(f, val)) { setField(f, val); any = true; } }
        else { var p = parse(val, f); if (val !== '' && p.x !== null) { setField(f, p.x); any = true; } }   // nonsense keeps the default
      }
    });
    tune();
    F.forEach(function (f) {
      if (f.alt && q.get(f.alt.field) === f.alt.value && !q.has(f.k)) setField(f, f.alt.d);
      else if (f.kind === 'num') $('r-' + f.k).value = String(parse($('i-' + f.k).value, f).x);
    });
    return any;
  }
  // Every field goes in, defaults too, so a link keeps its answer if a default changes later.
  function toURL(v) {
    var q = new URLSearchParams();
    F.forEach(function (f) {
      if (f.kind === 'debts') q.set('d', v.debts.map(function (d) { return [d.name.replace(/[~|]/g, ' '), d.balance, d.rate, d.min].join('~'); }).join('|'));
      else q.set(f.k, String(v[f.k]));
    });
    return location.pathname + '#' + q.toString();
  }
  var urlTimer;
  function saveURL(v) {
    clearTimeout(urlTimer);
    urlTimer = setTimeout(function () { history.replaceState(null, '', toURL(v)); }, 250);
  }

  // ---------------------------------------------------------------- results
  function bars(rows) {
    var box = clear($('rows'));
    (rows || []).forEach(function (r) {
      var d = h('div', 'row'), top = h('div', 'rtop');
      top.appendChild(h('span', null, r.label)); top.appendChild(h('b', null, r.value)); d.appendChild(top);
      var trk = h('div', 'trk'), fill = h('i', 't-' + (r.tone || 'ink'));
      fill.style.width = Math.max(0, Math.min(100, r.share || 0)) + '%';   // CSSOM, allowed by CSP
      trk.appendChild(fill); d.appendChild(trk); box.appendChild(d);
    });
  }

  var compact = function (y) {
    var a = Math.abs(y);
    return (y < 0 ? '-' : '') + '$' + (a >= 1e6 ? +(a / 1e6).toFixed(a >= 1e7 ? 0 : 1) + 'M' : a >= 1e3 ? +(a / 1e3).toFixed(a >= 1e4 ? 0 : 1) + 'k' : Math.round(a));
  };
  var nice = function (max) {
    if (max <= 0) return 1;
    var p = Math.pow(10, Math.floor(Math.log10(max))), m = max / p;
    return (m <= 1 ? 1 : m <= 2 ? 2 : m <= 2.5 ? 2.5 : m <= 5 ? 5 : 10) * p;
  };
  var lastChart = null;
  function chart(spec) {
    var fig = $('chart'); lastChart = spec;
    if (!fig) return;
    fig.hidden = !spec;
    if (!spec) return;
    var svg = clear($('chart-svg')), leg = clear($('legend')), tip = $('tip');
    var W = Math.max(280, svg.parentNode.clientWidth), H = W < 500 ? 220 : 280, L = 52, Rr = 12, T = 12, B = 28;
    svg.setAttribute('viewBox', '0 0 ' + W + ' ' + H); svg.setAttribute('height', H);
    var all = []; spec.series.forEach(function (se) { se.pts.forEach(function (p) { all.push(p); }); });
    var xmax = Math.max.apply(null, all.map(function (p) { return p[0]; }).concat([1]));
    var ymax = nice(Math.max.apply(null, all.map(function (p) { return p[1]; }).concat([spec.target || 0, 1])) * 1.04);
    var X = function (x) { return L + (W - L - Rr) * x / xmax; }, Y = function (y) { return T + (H - T - B) * (1 - y / ymax); };
    for (var k = 0; k <= 4; k++) {
      var yv = ymax * k / 4, yy = Y(yv);
      svg.appendChild(s('line', { x1: L, x2: W - Rr, y1: yy, y2: yy, 'class': 'grid' }));
      var t = s('text', { x: L - 6, y: yy + 4, 'text-anchor': 'end', 'class': 'ax' }); t.textContent = compact(yv); svg.appendChild(t);
    }
    var stepX = xmax <= 6 ? 1 : xmax <= 12 ? 2 : xmax <= 30 ? 5 : 10;
    for (var xv = 0; xv <= xmax + 1e-9; xv += stepX) {
      var tx = s('text', { x: X(xv), y: H - 8, 'text-anchor': X(xv) > W - Rr - 20 ? 'end' : 'middle', 'class': 'ax' }); tx.textContent = xv === 0 ? 'Now' : 'Yr ' + xv; svg.appendChild(tx);
    }
    if (spec.target) {
      svg.appendChild(s('line', { x1: L, x2: W - Rr, y1: Y(spec.target), y2: Y(spec.target), 'class': 'target' }));
      var tt = s('text', { x: W - Rr, y: Y(spec.target) - 6, 'text-anchor': 'end', 'class': 'ax tlab' }); tt.textContent = 'Goal ' + MM.usd(spec.target); svg.appendChild(tt);
    }
    spec.series.forEach(function (se) {
      var d = se.pts.map(function (p, i) { return (i ? 'L' : 'M') + X(p[0]).toFixed(1) + ' ' + Y(p[1]).toFixed(1); }).join(' ');
      if (se.area && se.pts.length) svg.appendChild(s('path', { d: d + ' L' + X(se.pts[se.pts.length - 1][0]).toFixed(1) + ' ' + Y(0) + ' L' + X(se.pts[0][0]).toFixed(1) + ' ' + Y(0) + ' Z', 'class': 'area a-' + se.tone }));
      svg.appendChild(s('path', { d: d, 'class': 'ln l-' + se.tone }));
      var li = h('span', 'lg'); li.appendChild(h('i', 'sw s-' + se.tone)); li.appendChild(document.createTextNode(se.name)); leg.appendChild(li);
    });
    var guide = s('line', { y1: T, y2: H - B, 'class': 'guide' }); guide.style.display = 'none'; svg.appendChild(guide);
    var dots = spec.series.map(function (se) { var c = s('circle', { r: 4, 'class': 'dot l-' + se.tone }); c.style.display = 'none'; svg.appendChild(c); return c; });
    var near = function (pts, x) { var best = pts[0]; pts.forEach(function (p) { if (Math.abs(p[0] - x) < Math.abs(best[0] - x)) best = p; }); return best; };
    var move = function (e) {
      var r = svg.getBoundingClientRect(), px = (e.clientX - r.left) * W / r.width, x = Math.max(0, Math.min(xmax, (px - L) / (W - L - Rr) * xmax));
      clear(tip); var p0 = near(spec.series[0].pts, x);
      tip.appendChild(h('b', null, p0[0] === 0 ? 'Now' : 'Year ' + (+p0[0].toFixed(1))));
      spec.series.forEach(function (se, i) { var p = near(se.pts, p0[0]); dots[i].setAttribute('cx', X(p[0])); dots[i].setAttribute('cy', Y(p[1])); dots[i].style.display = '';
        tip.appendChild(h('span', null, se.name + ': ' + MM.usd(p[1]))); });
      guide.setAttribute('x1', X(p0[0])); guide.setAttribute('x2', X(p0[0])); guide.style.display = '';
      tip.hidden = false; var left = X(p0[0]) / W * r.width; tip.style.left = Math.min(r.width - 170, Math.max(0, left - 85)) + 'px';
    };
    svg.onpointermove = move; svg.onpointerdown = move;
    svg.onpointerleave = function () { tip.hidden = true; guide.style.display = 'none'; dots.forEach(function (d) { d.style.display = 'none'; }); };
  }
  var resizeObs = new ResizeObserver(function () { if (lastChart) chart(lastChart); });
  if ($('chart')) resizeObs.observe($('chart'));

  var lastTable = null;
  function table(t) {
    var box = $('table-box'); lastTable = t;
    if (!box) return;
    box.hidden = !t || !t.rows.length;
    if (box.hidden) return;
    $('table-title').textContent = t.title;
    var tb = clear($('tbl'));
    var thead = h('thead'), tr = h('tr'); t.head.forEach(function (c) { tr.appendChild(h('th', null, c)); }); thead.appendChild(tr); tb.appendChild(thead);
    var body = h('tbody');
    t.rows.forEach(function (r) { var row = h('tr'); r.forEach(function (c) { row.appendChild(h('td', null, c)); }); body.appendChild(row); });
    tb.appendChild(body);
  }
  var csvCell = function (c) { c = String(c); if (/^[=+\-@\t\r]/.test(c)) c = "'" + c; return '"' + c.replace(/"/g, '""') + '"'; };
  if ($('csv')) $('csv').addEventListener('click', function () {
    if (!lastTable) return;
    var text = [lastTable.head].concat(lastTable.rows).map(function (r) { return r.map(csvCell).join(','); }).join('\r\n');
    var a = h('a'); a.href = URL.createObjectURL(new Blob([text], { type: 'text/csv' })); a.download = lastTable.csv;
    document.body.appendChild(a); a.click(); setTimeout(function () { URL.revokeObjectURL(a.href); a.remove(); }, 1000);
  });

  var lastShare = '', now = null;
  function update() {
    var v = read(), o = MM.RUN[P.run](v);
    now = v;
    $('lead').textContent = o.lead; $('big').textContent = o.big; $('big').className = 'big' + (o.tone ? ' t-' + o.tone : '');
    $('sub').textContent = o.sub || ''; $('note').textContent = o.note || ''; $('note').hidden = !o.note;
    $('peek-lead').textContent = o.lead; $('peek-big').textContent = o.big;
    bars(o.rows); chart(o.chart); table(o.table);
    lastShare = o.share || '';
  }
  // A change made by the visitor: new answer, and remember the numbers in the address.
  function edited() { update(); saveURL(now); }

  F.forEach(function (f) {
    if (f.kind !== 'num') return;
    var box = $('i-' + f.k), r = $('r-' + f.k);
    // the slider's own event goes on to the form, which updates the answer once
    r.addEventListener('input', function () { box.value = show(r.value, f); });
    box.addEventListener('input', function () { var p = parse(box.value, f); if (p.x !== null) r.value = String(p.x); });
    // tidy a good number when leaving the box; leave a bad one there, next to its message
    box.addEventListener('blur', function () { var p = parse(box.value, f); if (p.x !== null && !p.why) box.value = show(p.x, f); });
    if (f.alt) $('i-' + f.alt.field).addEventListener('change', function () {
      // same pay, said the other way: $60,000 a year becomes $28.85 an hour, not $60,000 an hour
      var hrs = now.hours * now.weeks, hourly = this.value === f.alt.value;
      if (hourly === (now[f.alt.field] === f.alt.value)) return;
      tune(); setField(f, Math.round(now[f.k] * (hourly ? 1 / hrs : hrs) * 100) / 100);
    });
  });
  form.addEventListener('input', function (e) { if (e.target.tagName !== 'SELECT') edited(); });
  form.addEventListener('change', function (e) { if (e.target.tagName === 'SELECT') edited(); });
  form.addEventListener('submit', function (e) { e.preventDefault(); edited(); if (document.activeElement) document.activeElement.blur(); });
  $('reset').addEventListener('click', function () {
    F.forEach(function (f) { setField(f, f.d); }); tune(); clearTimeout(urlTimer);
    F.forEach(function (f) { if (f.kind === 'num') $('r-' + f.k).value = String(f.d); });
    update(); history.replaceState(null, '', location.pathname);
  });
  $('share').addEventListener('click', function () {
    var link = location.origin + toURL(now), msg = $('msg');
    var done = function (t) { msg.textContent = t; setTimeout(function () { msg.textContent = ''; }, 4000); };
    if (navigator.share) { navigator.share({ title: document.title, text: lastShare, url: link }).catch(function () {}); return; }
    if (navigator.clipboard) navigator.clipboard.writeText(lastShare + ' ' + link).then(function () { done('Link copied. It opens with your numbers.'); }, function () { done(link); });
    else done(link);
  });

  // On a phone the answer sits below the inputs: keep it in view in a bar until it's on screen.
  var peek = $('peek'), result = document.querySelector('.result');
  peek.addEventListener('click', function () { result.scrollIntoView({ block: 'start' }); $('big').focus({ preventScroll: true }); });
  if ('IntersectionObserver' in window) new IntersectionObserver(function (es) {
    var e = es[es.length - 1]; peek.hidden = e.isIntersecting || e.boundingClientRect.top < 0;
  }, { rootMargin: '0px 0px -120px 0px' }).observe(result);

  if (debtBox) setDebts(debtField.d);
  var old = location.search.length > 1, given = old ? location.search : location.hash.slice(1);
  if (given.indexOf('=') > 0) fromURL(given);
  update();
  if (old) history.replaceState(null, '', toURL(now));
  // a second shared link opened in the same tab only changes the part after the #
  window.addEventListener('hashchange', function () { var t = location.hash.slice(1); if (t.indexOf('=') > 0 && fromURL(t)) update(); });
})();
