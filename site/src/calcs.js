// My Money Maths: all calculator maths. Pure functions, no DOM, so node can test them
// (site/test_site.py checks them against site/vectors.json and pipeline/vidpipe/calc.py).
// RUN[id](inputs) returns plain data that app.js turns into the page:
//   {lead, big, tone, sub, rows:[{label, value, share, tone}], note, chart, table, share, val}
// `val` holds the raw numbers the tests check. Nothing here touches HTML.
var MM = (function () {
  'use strict';
  var fin = isFinite;
  // Round first, then look at the sign, so a hair below zero never prints as "-$0".
  var usd = function (x) { if (!fin(x)) return '–'; var a = Math.round(Math.abs(x)); return (x < 0 && a ? '-' : '') + '$' + a.toLocaleString('en-US'); };
  var cents = function (x) { if (!fin(x)) return '–'; var a = Math.round(Math.abs(x) * 100) / 100; return (x < 0 && a ? '-' : '') + '$' + a.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 }); };
  var pct = function (x, d) { return fin(x) ? (Number(x.toFixed(d == null ? 1 : d)) || 0).toLocaleString('en-US') + '%' : '–'; };
  var mos = function (m) { return m + (m === 1 ? ' month' : ' months'); };
  var yrs = function (y) { return y + (y === 1 ? ' year' : ' years'); };
  var span = function (m) {
    if (!fin(m)) return 'never';
    var y = Math.floor(m / 12), r = m % 12;
    return [y ? y + (y > 1 ? ' years' : ' year') : '', r ? r + (r > 1 ? ' months' : ' month') : ''].filter(Boolean).join(' ') || '0 months';
  };

  // ------------------------------------------------------------------ engines
  // A balance under half a cent is paid: nobody bills it, and it keeps float noise on a
  // big loan from adding a 361st month.
  var PAID = 0.005, CAP = 1200;   // CAP: 100 years, the longest plan worth showing
  // Month-by-month amortization of a fixed payment (plus optional extra principal).
  // months is Infinity past CAP too; `never` says the payment doesn't even cover the interest.
  // With `term`, the last scheduled payment clears whatever cents rounding left, as a lender's does.
  function amortize(principal, rate, payment, extra, cap, term) {
    var i = rate / 1200, bal = principal, rows = [], interest = 0;
    extra = extra || 0; cap = cap || CAP;
    if (principal <= 0) return { months: 0, interest: 0, rows: rows, never: false };
    if (!term && payment + extra <= bal * i + 1e-9) return { months: Infinity, interest: Infinity, rows: rows, never: true };
    for (var m = 1; m <= cap && bal > PAID; m++) {
      var c = bal * i, pay = m === term ? bal + c : Math.min(payment + extra, bal + c);
      interest += c; bal = bal + c - pay; if (bal <= PAID) bal = 0;
      rows.push({ m: m, interest: c, principal: pay - c, paid: pay, balance: Math.max(0, bal) });
    }
    return { months: bal > PAID ? Infinity : rows.length, interest: bal > PAID ? Infinity : interest, rows: rows, never: false };
  }
  function payment(principal, rate, months) {
    var i = rate / 1200;
    return months <= 0 ? 0 : i ? principal * i / (1 - Math.pow(1 + i, -months)) : principal / months;
  }
  // Matches vidpipe.calc.payoff: months by formula, interest by walking the schedule.
  function payoff(balance, rate, pay) {
    var i = rate / 1200;
    if (pay <= balance * i || pay <= 0) return { months: Infinity, interest: Infinity };
    var months = i ? Math.ceil(-Math.log(1 - balance * i / pay) / Math.log(1 + i)) : Math.ceil(balance / pay);
    var bal = balance, interest = 0;
    for (var k = 0; k < months; k++) { var c = bal * i; interest += c; bal = bal + c - Math.min(pay, bal + c); }
    return { months: months, interest: interest };
  }
  // Monthly deposits at month end, monthly compounding (as vidpipe.calc.future_value).
  function grow(monthly, rate, years, lump) {
    lump = lump || 0;
    var n = Math.round(years * 12), i = rate / 1200, g = Math.pow(1 + i, n);
    var value = lump * g + monthly * (i ? (g - 1) / i : n), paid = lump + monthly * n;
    return { value: value, paid: paid, growth: value - paid };
  }
  // 0, 1, 2 ... and the end itself when it isn't a whole year.
  function yearsTo(years) { var out = []; for (var y = 0; y < years; y++) out.push(y); out.push(years); return out; }
  function growSeries(monthly, rate, years, lump) {
    var pts = [], put = [];
    yearsTo(years).forEach(function (y) { var g = grow(monthly, rate, y, lump); pts.push([y, g.value]); put.push([y, g.paid]); });
    return { value: pts, paid: put };
  }
  function real(amount, inflation, years) { return { value: amount / Math.pow(1 + inflation / 100, years) }; }
  function double(rate) { return { years: Math.log(2) / Math.log(1 + rate / 100), rule: 72 / rate }; }
  // Several debts: pay every minimum, put the budget left over on one target debt
  // (highest rate first = avalanche, smallest balance first = snowball). A paid-off
  // debt's minimum rolls into the target, because the monthly budget stays the same.
  function debtPlan(debts, extra, strategy, cap) {
    cap = cap || CAP;
    var ds = debts.filter(function (d) { return d.balance > 0; }).map(function (d, k) {
      return { name: d.name || 'Debt ' + (k + 1), bal: d.balance, i: d.rate / 1200, min: Math.max(0, d.min), done: 0, k: k };
    });
    var budget = ds.reduce(function (a, d) { return a + d.min; }, 0) + Math.max(0, extra);
    var series = [[0, ds.reduce(function (a, d) { return a + d.bal; }, 0)]], interest = 0, m = 0;
    var order = function () {
      return ds.filter(function (d) { return d.bal > PAID; }).sort(strategy === 'snowball'
        ? function (a, b) { return a.bal - b.bal || b.i - a.i || a.k - b.k; }
        : function (a, b) { return b.i - a.i || a.bal - b.bal || a.k - b.k; });
    };
    while (m < cap && ds.some(function (d) { return d.bal > PAID; })) {
      m++;
      var left = budget;
      ds.forEach(function (d) { if (d.bal > PAID) { var c = d.bal * d.i; interest += c; d.bal += c; } });
      ds.forEach(function (d) { if (d.bal > PAID) { var p = Math.min(d.min, d.bal, left); d.bal -= p; left -= p; } });
      order().forEach(function (d) { var p = Math.min(d.bal, left); d.bal -= p; left -= p; });
      ds.forEach(function (d) { if (d.bal <= PAID && !d.done) { d.bal = 0; d.done = m; } });
      series.push([m, ds.reduce(function (a, d) { return a + d.bal; }, 0)]);
    }
    // Only running out of time means "never". The total can rise for a while and still get
    // paid: a card at 30% is cleared first, and what it cost each month then beats the mortgage.
    var open = ds.some(function (d) { return d.bal > PAID; });
    return { months: open ? Infinity : m, interest: open ? Infinity : interest, series: series,
      order: ds.slice().sort(function (a, b) { return (a.done || Infinity) - (b.done || Infinity) || a.k - b.k; }).map(function (d) { return { name: d.name, month: d.done, k: d.k }; }) };
  }
  // Months until savings (growing monthly) reach a target. Infinity if they never do.
  // With inflation the target rises with prices, so the answer is in today's money.
  function monthsTo(target, current, monthly, rate, cap, inflation) {
    cap = cap || CAP;
    var up = Math.pow(1 + (inflation || 0) / 100, 1 / 12);
    var i = rate / 1200, b = current;
    for (var m = 0; m <= cap; m++) { if (b >= target * Math.pow(up, m)) return m; b = b * (1 + i) + monthly; }
    return Infinity;
  }

  // ------------------------------------------------------------------ helpers
  var byYear = function (rows, start) {
    var out = [], acc = { interest: 0, principal: 0 };
    rows.forEach(function (r, k) {
      acc.interest += r.interest; acc.principal += r.principal;
      if (r.m % 12 === 0 || k === rows.length - 1) {
        out.push([String(Math.ceil(r.m / 12) + (start || 0)), usd(acc.principal), usd(acc.interest), usd(r.balance)]);
        acc = { interest: 0, principal: 0 };
      }
    });
    return out;
  };
  var balPts = function (start, rows) { return [[0, start]].concat(rows.map(function (r) { return [r.m / 12, r.balance]; })); };
  var row = function (label, value, share, tone) { return { label: label, value: value, share: share, tone: tone || '' }; };

  // ------------------------------------------------------------------ calculators
  var R = {};

  R.payoff = function (v) {
    if (!(v.balance > 0)) return { lead: 'Debt-free in', big: 'Paid off', tone: 'good', sub: 'Enter a balance to see your payoff date.', val: { months: 0, interest: 0 } };
    var a = amortize(v.balance, v.apr, v.payment, 0), b = amortize(v.balance, v.apr, v.payment, v.extra);
    if (!fin(a.months)) {
      var due = v.balance * v.apr / 1200, slow = a.never
        ? cents(v.payment) + ' a month doesn\'t cover the ' + cents(due) + ' of interest added each month'
        : 'at ' + cents(v.payment) + ' a month there\'s still a balance after 100 years';
      if (v.payment <= 0) slow = 'with no monthly payment the balance never goes down';
      if (v.extra > 0 && fin(b.months)) return { lead: 'With the extra, debt-free in', big: span(b.months), tone: 'good',
        sub: 'You\'ll pay ' + usd(b.interest) + ' in interest. Without the extra ' + usd(v.extra) + ', ' + slow + '.',
        rows: [row('Paying ' + usd(v.payment + v.extra) + ' a month', mos(b.months) + ', ' + usd(b.interest) + ' interest', 100, 'good')],
        chart: { x: 'years', series: [{ name: 'Paying ' + usd(v.payment + v.extra), pts: balPts(v.balance, b.rows), tone: 'good' }] },
        table: { title: 'Year by year', head: ['Year', 'Paid off', 'Interest', 'Balance left'], rows: byYear(b.rows), csv: 'credit-card-payoff.csv' },
        share: usd(v.balance) + ' at ' + v.apr + '% paying ' + usd(v.payment + v.extra) + ' a month: ' + span(b.months) + ', ' + usd(b.interest) + ' interest.',
        val: { months: null, withExtra: b.months, interest: b.interest } };
      return { lead: 'Debt-free in', big: a.never ? 'Never' : 'Over 100 years', tone: 'bad',
        sub: slow.charAt(0).toUpperCase() + slow.slice(1) + '. To clear it in five years, pay about ' + usd(Math.ceil(payment(v.balance, v.apr, 60))) + ' a month.',
        share: usd(v.balance) + ' at ' + v.apr + '% paying ' + usd(v.payment) + ' a month never gets paid off.', val: { months: null } };
    }
    var res = { lead: 'Debt-free in', big: span(a.months), tone: 'bad', sub: 'You\'ll pay ' + usd(a.interest) + ' in interest on top of the ' + usd(v.balance) + ' you owe.',
      rows: [row('Paying ' + usd(v.payment) + ' a month', mos(a.months) + ', ' + usd(a.interest) + ' interest', 100, 'ink')],
      chart: { x: 'years', series: [{ name: 'Paying ' + usd(v.payment), pts: balPts(v.balance, a.rows), tone: 'ink' }] },
      table: { title: 'Year by year', head: ['Year', 'Paid off', 'Interest', 'Balance left'], rows: byYear(a.rows), csv: 'credit-card-payoff.csv' },
      share: usd(v.balance) + ' at ' + v.apr + '% paying ' + usd(v.payment) + ' a month: ' + span(a.months) + ', ' + usd(a.interest) + ' interest.',
      val: { months: a.months, interest: a.interest } };
    if (v.extra > 0 && fin(b.months)) {
      res.rows.push(row('Paying ' + usd(v.payment + v.extra) + ' a month', mos(b.months) + ', ' + usd(b.interest) + ' interest', b.months / a.months * 100, 'good'));
      res.note = 'An extra ' + usd(v.extra) + ' a month saves ' + usd(a.interest - b.interest) + ' and ' + span(a.months - b.months) + '.';
      res.chart.series.push({ name: 'Paying ' + usd(v.payment + v.extra), pts: balPts(v.balance, b.rows), tone: 'good' });
      res.val.saved = a.interest - b.interest;
    }
    return res;
  };

  R.debts = function (v) {
    var ds = v.debts, total = ds.reduce(function (a, d) { return a + d.balance; }, 0);
    var av = debtPlan(ds, v.extra, 'avalanche'), sn = debtPlan(ds, v.extra, 'snowball'), base = debtPlan(ds, 0, 'avalanche');
    if (!total) return { lead: 'Debt-free in', big: '–', sub: 'Add a debt with a balance to see your plan.', val: {} };
    if (!fin(av.months)) return { lead: 'Debt-free in', big: 'Never', tone: 'bad', sub: 'At these payments there\'s still debt after 100 years, because most of the money goes on interest. Raise the extra amount.', val: { months: null } };
    var best = av.interest <= sn.interest ? av : sn, name = best === av ? 'Avalanche' : 'Snowball';
    var longest = fin(sn.months) ? Math.max(av.months, sn.months) : av.months;
    var line = function (p) { return fin(p.months) ? mos(p.months) + ', ' + usd(p.interest) + ' interest' : 'not within 100 years'; };
    var pts = function (p) { return p.series.map(function (q) { return [q[0] / 12, q[1]]; }); };
    var when = function (o) { return o && o.month ? 'month ' + o.month : 'never'; };
    var res = { lead: 'Debt-free in', big: span(best.months), tone: 'good',
      sub: name + ' (' + (best === av ? 'highest rate first' : 'smallest balance first') + ') clears ' + usd(total) + ' with ' + usd(best.interest) + ' in interest.',
      rows: [row('Avalanche: highest rate first', line(av), av.months / longest * 100, 'good'),
             row('Snowball: smallest balance first', line(sn), fin(sn.months) ? sn.months / longest * 100 : 100, 'ink')],
      chart: { x: 'years', series: (fin(sn.months) ? [{ name: 'Snowball', pts: pts(sn), tone: 'ink' }] : []).concat([{ name: 'Avalanche', pts: pts(av), tone: 'good' }]) },
      table: { title: 'Payoff order', head: ['Debt', 'Avalanche: paid off', 'Snowball: paid off'],
               // matched by position, not name: two cards can both be called "Card"
               rows: av.order.map(function (o) { return [o.name, when(o), when(sn.order.filter(function (x) { return x.k === o.k; })[0])]; }), csv: 'debt-payoff-plan.csv' },
      share: usd(total) + ' of debt, debt-free in ' + span(best.months) + ' with the ' + name.toLowerCase() + ' method.',
      val: { avalanche: { months: av.months, interest: av.interest }, snowball: { months: fin(sn.months) ? sn.months : null, interest: fin(sn.months) ? sn.interest : null } } };
    var diff = sn.interest - av.interest, sooner = fin(sn.months) && sn.order[0].month < av.order[0].month;
    res.note = !fin(diff) ? 'Only avalanche clears these debts at this budget.'
      : Math.abs(diff) < 1 ? 'Both methods cost the same here.' + (sooner ? ' Snowball pays off a first debt sooner.' : '')
      : 'Avalanche saves ' + usd(diff) + ' in interest.' + (sooner ? ' Snowball pays off a first debt sooner, which keeps some people going.' : '');
    if (v.extra > 0) res.note += fin(base.months) ? ' The extra ' + usd(v.extra) + ' a month saves ' + usd(base.interest - av.interest) + ' compared with paying only the minimums.'
      : ' With only the minimums, these debts are never cleared.';
    return res;
  };

  R.grow = function (v) {
    var y = Math.max(1, Math.round(v.years * 12)) / 12, yw = yrs(+y.toFixed(2)), g = grow(v.monthly, v.rate, y, v.lump), r = real(g.value, v.inflation, y), s = growSeries(v.monthly, v.rate, y, v.lump);
    return { lead: 'In ' + yw + ' you\'d have about', big: usd(g.value), tone: 'good',
      sub: 'You put in ' + usd(g.paid) + '; ' + usd(g.growth) + ' is growth. In today\'s money that\'s about ' + usd(r.value) + '.',
      rows: [row('What you put in', usd(g.paid), g.value ? g.paid / g.value * 100 : 0, 'ink'), row('Growth on top', usd(g.growth), g.value ? g.growth / g.value * 100 : 0, 'good')],
      chart: { x: 'years', series: [{ name: 'Total', pts: s.value, tone: 'good', area: 1 }, { name: 'What you put in', pts: s.paid, tone: 'ink' }] },
      table: { title: 'Year by year', head: ['Year', 'Put in so far', 'Growth so far', 'Total'],
               rows: s.value.slice(1).map(function (p, k) { var paid = s.paid[k + 1][1]; return [String(+p[0].toFixed(2)), usd(paid), usd(p[1] - paid), usd(p[1])]; }), csv: 'compound-interest.csv' },
      share: usd(v.monthly) + ' a month at ' + v.rate + '% for ' + yw + ' grows to about ' + usd(g.value) + '.', val: g };
  };

  function loanLike(v, principal, kind) {
    var n = Math.round(v.years * 12), pay = payment(principal, v.rate, n), a = amortize(principal, v.rate, pay, 0, CAP, n), b = amortize(principal, v.rate, pay, v.extra, CAP, n);
    if (n) a.interest = pay * n - principal;   // exact, where adding up 480 rows drifts at extreme rates
    return { n: n, pay: pay, a: a, b: b };
  }
  R.mortgage = function (v) {
    var down = v.price * v.down / 100, loan = v.price - down, L = loanLike(v, loan), tax = v.price * v.tax / 1200, ins = v.insurance / 12, pmi = v.down < 20 ? loan * v.pmi / 1200 : 0;
    var tot = L.pay + tax + ins + pmi + v.hoa;
    var res = { lead: 'Monthly payment', big: cents(tot), tone: '',
      sub: 'On a ' + usd(loan) + ' loan after ' + usd(down) + ' down. Over ' + yrs(v.years) + ' you\'d pay ' + usd(L.a.interest) + ' in interest.',
      rows: [row('Principal and interest', cents(L.pay), L.pay / tot * 100, 'ink'), row('Property tax', cents(tax), tax / tot * 100, 'good'),
             row('Home insurance', cents(ins), ins / tot * 100, 'good')].concat(pmi ? [row('Mortgage insurance (PMI)', cents(pmi), pmi / tot * 100, 'bad')] : [])
             .concat(v.hoa ? [row('HOA fees', cents(v.hoa), v.hoa / tot * 100, 'good')] : []),
      chart: { x: 'years', series: [{ name: 'Loan balance', pts: balPts(loan, L.a.rows), tone: 'ink' }] },
      table: { title: v.extra > 0 ? 'Year by year, with the extra' : 'Year by year', head: ['Year', 'Principal paid', 'Interest paid', 'Balance left'], rows: byYear(v.extra > 0 ? L.b.rows : L.a.rows), csv: 'mortgage-schedule.csv' },
      share: usd(v.price) + ' home, ' + v.down + '% down, ' + v.rate + '% for ' + yrs(v.years) + ': ' + cents(tot) + ' a month.',
      val: { payment: L.pay, total: tot, interest: L.a.interest } };
    if (v.extra > 0 && fin(L.b.months)) {
      res.note = 'Paying ' + usd(v.extra) + ' extra a month clears it ' + span(L.a.months - L.b.months) + ' early and saves ' + usd(L.a.interest - L.b.interest) + ' in interest.';
      res.chart.series.push({ name: 'With ' + usd(v.extra) + ' extra', pts: balPts(loan, L.b.rows), tone: 'good' });
      res.val.saved = L.a.interest - L.b.interest;
    }
    if (pmi) res.note = (res.note ? res.note + ' ' : '') + 'PMI is an estimate; it usually ends once you own 20% of the home.';
    return res;
  };
  R.loan = function (v) {
    var L = loanLike(v, v.amount);
    var res = { lead: 'Monthly payment', big: cents(L.pay), tone: '', sub: 'You\'ll pay back ' + usd(L.pay * L.n) + ' in total: ' + usd(L.a.interest) + ' of it is interest.',
      rows: [row('The loan', usd(v.amount), v.amount / (v.amount + L.a.interest) * 100, 'ink'), row('Interest on top', usd(L.a.interest), L.a.interest / (v.amount + L.a.interest) * 100, 'bad')],
      chart: { x: 'years', series: [{ name: 'Balance', pts: balPts(v.amount, L.a.rows), tone: 'ink' }] },
      table: { title: v.extra > 0 ? 'Year by year, with the extra' : 'Year by year', head: ['Year', 'Principal paid', 'Interest paid', 'Balance left'], rows: byYear(v.extra > 0 ? L.b.rows : L.a.rows), csv: 'loan-schedule.csv' },
      share: usd(v.amount) + ' at ' + v.rate + '% for ' + yrs(v.years) + ': ' + cents(L.pay) + ' a month.', val: { payment: L.pay, interest: L.a.interest } };
    if (v.extra > 0 && fin(L.b.months)) {
      res.note = 'Paying ' + usd(v.extra) + ' extra a month clears it ' + span(L.a.months - L.b.months) + ' early and saves ' + usd(L.a.interest - L.b.interest) + '.';
      res.chart.series.push({ name: 'With ' + usd(v.extra) + ' extra', pts: balPts(v.amount, L.b.rows), tone: 'good' });
    }
    return res;
  };

  R.goal = function (v) {
    var n = Math.max(1, Math.round(v.years * 12)), i = v.rate / 1200, g = Math.pow(1 + i, n), need = v.goal - v.current * g;
    var m = need <= 0 ? 0 : (i ? need * i / (g - 1) : need / n), pts = [], b = v.current;
    for (var k = 0; k <= n; k++) { if (k % 12 === 0 || k === n) pts.push([k / 12, b]); b = b * (1 + i) + m; }
    return { lead: 'Save each month', big: cents(m), tone: 'good',
      sub: need <= 0 ? 'What you have already grows past ' + usd(v.goal) + '. Nothing more to add.' : 'For ' + span(n) + ' to reach ' + usd(v.goal) + '. Interest adds ' + usd(Math.max(0, v.goal - v.current - m * n)) + ' of it.',
      chart: { x: 'years', series: [{ name: 'Savings', pts: pts, tone: 'good', area: 1 }], target: v.goal },
      share: 'To save ' + usd(v.goal) + ' in ' + yrs(v.years) + ': ' + cents(m) + ' a month.', val: { monthly: m } };
  };

  // The target is in today's money, so by default it rises with inflation while you save.
  // Comparing a 7% return with a target that stands still would promise the date years early.
  R.retire = function (v) {
    var inf = v.inflation || 0, need = v.withdrawal > 0 ? v.spending * 100 / v.withdrawal : NaN;
    var m = monthsTo(need, v.saved, v.monthly, v.rate, CAP, inf), pts = [], goal = [], b = v.saved, i = v.rate / 1200;
    var at = function (k) { return need * Math.pow(1 + inf / 100, k / 12); }, end = fin(m) ? Math.max(12, m) : 600;
    for (var k = 0; k <= end; k++) { if (k % 12 === 0 || k === end) { pts.push([k / 12, b]); goal.push([k / 12, at(k)]); } b = b * (1 + i) + v.monthly; }
    return { lead: 'Your number, in today\'s money', big: usd(need), tone: 'good',
      sub: fin(m) ? (m === 0 ? 'You\'re already there.' : 'Saving ' + usd(v.monthly) + ' a month at ' + v.rate + '%, you get there in about ' + span(m) + '.' +
        (inf > 0 ? ' With prices rising ' + inf + '% a year, that will take ' + usd(at(m)) + ' by then.' : '')) : 'At this pace the savings don\'t reach it within 100 years. Try saving more or spending less.',
      chart: { x: 'years', series: [{ name: inf > 0 ? 'Your number, rising with prices' : 'Your number', pts: goal, tone: 'ink' }, { name: 'Savings', pts: pts, tone: 'good', area: 1 }] },
      share: 'To spend ' + usd(v.spending) + ' a year in today\'s money: ' + usd(need) + ' needed' + (fin(m) ? m ? ', about ' + span(m) + ' away.' : ', and I\'m there.' : '.'), val: { need: need, months: fin(m) ? m : null } };
  };

  R.double = function (v) {
    var r = Math.max(0.1, v.rate), d = double(r), pts = [];
    for (var y = 0; y <= 30; y++) pts.push([y, v.amount * Math.pow(1 + r / 100, y)]);
    return { lead: 'Doubles in about', big: d.years.toFixed(1) + ' years', tone: 'good',
      sub: 'The Rule of 72 says ' + d.rule.toFixed(1) + ' (72 ÷ ' + r + '). It works on debt too: a balance left alone at ' + r + '% doubles just as fast.',
      chart: { x: 'years', series: [{ name: usd(v.amount) + ' at ' + r + '%', pts: pts, tone: 'good', area: 1 }] },
      share: 'At ' + r + '%, money (or debt) doubles in about ' + d.years.toFixed(1) + ' years.', val: d };
  };

  R.inflation = function (v) {
    var r = real(v.amount, v.rate, v.years), pts = [];
    yearsTo(v.years).forEach(function (y) { pts.push([y, real(v.amount, v.rate, y).value]); });
    return { lead: 'In today\'s money that\'s about', big: usd(r.value), tone: 'bad',
      sub: !(v.amount > 0) ? 'Enter an amount to see what it will buy.' : usd(v.amount) + ' in ' + yrs(v.years) + ' buys what ' + usd(r.value) + ' buys today, at ' + v.rate + '% inflation a year. It loses ' + pct((1 - r.value / v.amount) * 100, 0) + ' of its value.',
      chart: { x: 'years', series: [{ name: 'What it buys in today\'s money', pts: pts, tone: 'bad', area: 1 }] },
      share: usd(v.amount) + ' in ' + yrs(v.years) + ' at ' + v.rate + '% inflation is worth ' + usd(r.value) + ' today.', val: r };
  };

  R.emergency = function (v) {
    var t = v.expenses * v.months, gap = Math.max(0, t - v.saved), m = gap && v.per > 0 ? Math.ceil(gap / v.per) : gap ? Infinity : 0;
    return { lead: 'Your emergency fund target', big: usd(t), tone: 'good',
      sub: gap ? usd(gap) + ' to go' + (fin(m) ? '. At ' + usd(v.per) + ' a month that\'s ' + span(m) + '.' : '.') : 'You\'re there.',
      rows: [row('Saved', usd(Math.min(v.saved, t)), t ? Math.min(v.saved, t) / t * 100 : 0, 'good'), row('Still to save', usd(gap), t ? gap / t * 100 : 0, 'ink')],
      share: mos(v.months) + ' of costs: ' + usd(t) + '.', val: { target: t, months: fin(m) ? m : null } };
  };

  R.budget = function (v) {
    var a = v.income * 0.5, b = v.income * 0.3, c = v.income * 0.2;
    return { lead: 'Needs each month', big: usd(a), tone: '', sub: 'Wants ' + usd(b) + '. Savings and extra debt payments ' + usd(c) + '.',
      rows: [row('Needs: rent, bills, food, minimum payments (50%)', usd(a), 50, 'ink'), row('Wants (30%)', usd(b), 30, 'good'), row('Savings and extra debt payments (20%)', usd(c), 20, 'good')],
      share: usd(v.income) + ' a month on 50/30/20: ' + usd(a) + ' needs, ' + usd(b) + ' wants, ' + usd(c) + ' savings.', val: { needs: a, wants: b, savings: c } };
  };

  R.pay = function (v) {
    var hrs = v.hours * v.weeks, yr = v.mode === 'hourly' ? v.amount * hrs : v.amount, hr = hrs ? yr / hrs : 0;
    return { lead: v.mode === 'hourly' ? 'Yearly pay' : 'Hourly pay', big: v.mode === 'hourly' ? usd(yr) : cents(hr), tone: '',
      sub: 'Monthly ' + usd(yr / 12) + ', every two weeks ' + usd(yr / 26) + ', weekly ' + usd(yr / 52) + '. Before tax.',
      share: cents(hr) + ' an hour is ' + usd(yr) + ' a year (' + v.hours + ' hours, ' + v.weeks + ' weeks).', val: { yearly: yr, hourly: hr } };
  };

  R.cagr = function (v) {
    var gain = v.end - v.start, tot = v.start ? gain / v.start * 100 : NaN, ann = v.years > 0 && v.start > 0 ? (Math.pow(v.end / v.start, 1 / v.years) - 1) * 100 : NaN;
    if (!(v.start > 0)) return { lead: 'Yearly return', big: '–', sub: 'Enter what you started with.', val: { total: null, annual: null } };
    return { lead: 'Yearly return', big: pct(ann, 2), tone: ann >= 0 ? 'good' : 'bad',
      sub: 'A total return of ' + pct(tot, 1) + ' (' + usd(gain) + ') over ' + yrs(v.years) + '.',
      share: usd(v.start) + ' to ' + usd(v.end) + ' in ' + yrs(v.years) + ': ' + pct(ann, 2) + ' a year.', val: { total: tot, annual: fin(ann) ? ann : null } };
  };

  return { usd: usd, cents: cents, pct: pct, span: span, amortize: amortize, payment: payment, payoff: payoff, grow: grow,
           real: real, double: double, debtPlan: debtPlan, monthsTo: monthsTo, RUN: R };
})();
if (typeof module !== 'undefined') module.exports = MM;
