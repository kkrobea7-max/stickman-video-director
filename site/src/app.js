// My Money Maths page behaviour. Builds every result with DOM calls and textContent only:
// no innerHTML, no eval, no inline styles (the site's CSP forbids them). Inputs come from
// the page's own form or the URL and are parsed to bounded numbers before any maths runs.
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
  var num = function (raw, f) {
    var x = parseFloat(String(raw).replace(/[,$%\s]/g, ''));
    if (!isFinite(x)) x = 0;
    var cap = f.cap != null ? f.cap : f.hi * 100;
    return Math.min(Math.max(x, 0), cap);
  };
  var optOk = function (f, val) { return f.opts.some(function (o) { return o[0] === val; }); };
  var cleanName = function (t, k) { t = String(t || '').replace(/[\u0000-\u001f\u007f<>]/g, '').trim().slice(0, 30); return t || 'Debt ' + (k + 1); };

  // ---------------------------------------------------------------- debts editor
  var debtBox = $('debt-rows');
  var debtField = F.filter(function (f) { return f.kind === 'debts'; })[0];
  function debtRow(d) {
    var tr = h('div', 'drow'), cells = [['name', 'Name', 'text', d[0]], ['bal', 'Balance ($)', 'text', d[1]], ['apr', 'Rate (%)', 'text', d[2]], ['min', 'Minimum ($)', 'text', d[3]]];
    cells.forEach(function (c) {
      var lab = h('label', 'dcell'); lab.appendChild(h('span', null, c[1]));
      var inp = h('input'); inp.type = 'text'; inp.value = c[3]; inp.dataset.f = c[0]; inp.maxLength = c[0] === 'name' ? 30 : 12;
      if (c[0] !== 'name') inp.inputMode = 'decimal';
      lab.appendChild(inp); tr.appendChild(lab);
    });
    var del = h('button', 'ghost del', 'Remove'); del.type = 'button';
    del.addEventListener('click', function () { if (debtBox.children.length > 1) { tr.remove(); update(); } });
    tr.appendChild(del);
    return tr;
  }
  function setDebts(list) { clear(debtBox); list.slice(0, 12).forEach(function (d) { debtBox.appendChild(debtRow(d)); }); }
  function readDebts() {
    return Array.prototype.map.call(debtBox.children, function (tr, k) {
      var g = function (n) { return tr.querySelector('[data-f=' + n + ']').value; };
      return { name: cleanName(g('name'), k), balance: num(g('bal'), { hi: 1e5 }), rate: num(g('apr'), { hi: 1, cap: 100 }), min: num(g('min'), { hi: 1e4 }) };
    });
  }
  if (debtBox) {
    $('add-debt').addEventListener('click', function () { if (debtBox.children.length < 12) { debtBox.appendChild(debtRow(['', '', '', ''])); debtBox.lastChild.querySelector('input').focus(); } });
  }

  // ---------------------------------------------------------------- read / write the form
  function read() {
    var v = {};
    F.forEach(function (f) {
      if (f.kind === 'debts') v.debts = readDebts();
      else if (f.kind === 'select') { var x = $('i-' + f.k).value; v[f.k] = /^\d+(\.\d+)?$/.test(x) ? Number(x) : x; }
      else v[f.k] = num($('i-' + f.k).value, f);
    });
    return v;
  }
  function setField(f, val) {
    if (f.kind === 'debts') return setDebts(val);
    $('i-' + f.k).value = String(val);
    var r = $('r-' + f.k); if (r) r.value = String(val);
  }
  function fromURL() {
    var q = new URLSearchParams(location.search);
    F.forEach(function (f) {
      if (f.kind === 'debts') {
        var d = q.get('d'); if (!d) return;
        var list = d.split('|').slice(0, 12).map(function (part, k) {
          var a = part.split('~');
          return [cleanName(a[0], k), num(a[1], { hi: 1e5 }), num(a[2], { hi: 1, cap: 100 }), num(a[3], { hi: 1e4 })];
        });
        if (list.length) setDebts(list);
      } else if (q.has(f.k)) {
        var raw = q.get(f.k);
        if (f.kind === 'select') { if (optOk(f, raw)) setField(f, raw); }
        else setField(f, num(raw, f));
      }
    });
  }
  var urlTimer;
  function toURL(v) {
    clearTimeout(urlTimer);
    urlTimer = setTimeout(function () {
      var q = new URLSearchParams();
      F.forEach(function (f) {
        if (f.kind === 'debts') q.set('d', v.debts.map(function (d) { return [d.name.replace(/[~|]/g, ' '), d.balance, d.rate, d.min].join('~'); }).join('|'));
        else if (String(v[f.k]) !== String(f.d)) q.set(f.k, String(v[f.k]));
      });
      var qs = q.toString();
      history.replaceState(null, '', location.pathname + (qs ? '?' + qs : ''));
    }, 250);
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

  var lastShare = '';
  function update() {
    var v = read(), o = MM.RUN[P.run](v);
    $('lead').textContent = o.lead; $('big').textContent = o.big; $('big').className = 'big' + (o.tone ? ' t-' + o.tone : '');
    $('sub').textContent = o.sub || ''; $('note').textContent = o.note || ''; $('note').hidden = !o.note;
    bars(o.rows); chart(o.chart); table(o.table);
    lastShare = o.share || ''; toURL(v);
  }

  F.forEach(function (f) {
    if (f.kind !== 'num') return;
    var box = $('i-' + f.k), r = $('r-' + f.k);
    if (r) r.addEventListener('input', function () { box.value = r.value; update(); });
    box.addEventListener('input', function () { if (r) r.value = String(num(box.value, f)); });
    box.addEventListener('blur', function () { var x = num(box.value, f); box.value = String(x); if (r) r.value = String(x); });
  });
  form.addEventListener('input', update);
  form.addEventListener('change', update);
  form.addEventListener('submit', function (e) { e.preventDefault(); update(); });
  $('reset').addEventListener('click', function () { F.forEach(function (f) { setField(f, f.d); }); update(); });
  $('share').addEventListener('click', function () {
    var link = location.href, msg = $('msg');
    var done = function (t) { msg.textContent = t; setTimeout(function () { msg.textContent = ''; }, 4000); };
    if (navigator.share) { navigator.share({ title: document.title, text: lastShare, url: link }).catch(function () {}); return; }
    if (navigator.clipboard) navigator.clipboard.writeText(lastShare + ' ' + link).then(function () { done('Link copied. It opens with your numbers.'); }, function () { done(link); });
    else done(link);
  });

  if (debtBox) setDebts(debtField.d);
  fromURL();
  update();
})();
