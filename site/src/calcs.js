// My Money Maths: all calculator maths. Pure functions, no DOM, so node can test them
// (site/test_site.py checks them against site/vectors.json and pipeline/vidpipe/calc.py).
// RUN[id](inputs) returns plain data that app.js turns into the page:
//   {lead, big, tone, sub, rows:[{label, value, share, tone}], note, chart, table, share, val}
// `val` holds the raw numbers the tests check. Nothing here touches HTML.
var MM = (function () {
  'use strict';
  var fin = isFinite;
  var usd = function (x) { return fin(x) ? (x < 0 ? '-' : '') + '$' + Math.round(Math.abs(x)).toLocaleString('en-US') : '–'; };
  var cents = function (x) { return fin(x) ? (x < 0 ? '-' : '') + '$' + Math.abs(x).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 }) : '–'; };
  var pct = function (x, d) { return fin(x) ? Number(x.toFixed(d == null ? 1 : d)).toLocaleString('en-US') + '%' : '–'; };
  var span = function (m) {
    if (!fin(m)) return 'never';
    var y = Math.floor(m / 12), r = m % 12;
    return [y ? y + (y > 1 ? ' years' : ' year') : '', r ? r + (r > 1 ? ' months' : ' month') : ''].filter(Boolean).join(' ') || '0 months';
  };

  // ------------------------------------------------------------------ engines
  // Month-by-month amortization of a fixed payment (plus optional extra principal).
  function amortize(principal, rate, payment, extra, cap) {
    var i = rate / 1200, bal = principal, rows = [], interest = 0;
    extra = extra || 0; cap = cap || 1200;
    if (principal <= 0) return { months: 0, interest: 0, rows: rows };
    if (payment + extra <= bal * i + 1e-9) return { months: Infinity, interest: Infinity, rows: rows };
    for (var m = 1; m <= cap && bal > 1e-6; m++) {
      var c = bal * i, pay = Math.min(payment + extra, bal + c);
      interest += c; bal = bal + c - pay; if (bal < 1e-6) bal = 0;
      rows.push({ m: m, interest: c, principal: pay - c, paid: pay, balance: Math.max(0, bal) });
    }
    return { months: bal > 1e-6 ? Infinity : rows.length, interest: interest, rows: rows };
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
  function growSeries(monthly, rate, years, lump) {
    var pts = [], put = [];
    for (var y = 0; y <= years; y++) { var g = grow(monthly, rate, y, lump); pts.push([y, g.value]); put.push([y, g.paid]); }
    return { value: pts, paid: put };
  }
  function real(amount, inflation, years) { return { value: amount / Math.pow(1 + inflation / 100, years) }; }
  function double(rate) { return { years: Math.log(2) / Math.log(1 + rate / 100), rule: 72 / rate }; }
  // Several debts: pay every minimum, put the budget left over on one target debt
  // (highest rate first = avalanche, smallest balance first = snowball). A paid-off
  // debt's minimum rolls into the target, because the monthly budget stays the same.
  function debtPlan(debts, extra, strategy, cap) {
    cap = cap || 600;
    var ds = debts.filter(function (d) { return d.balance > 0; }).map(function (d, k) {
      return { name: d.name || 'Debt ' + (k + 1), bal: d.balance, i: d.rate / 1200, min: Math.max(0, d.min), done: 0, k: k };
    });
    var budget = ds.reduce(function (a, d) { return a + d.min; }, 0) + Math.max(0, extra);
    var series = [[0, ds.reduce(function (a, d) { return a + d.bal; }, 0)]], interest = 0, m = 0;
    var order = function () {
      return ds.filter(function (d) { return d.bal > 1e-9; }).sort(strategy === 'snowball'
        ? function (a, b) { return a.bal - b.bal || b.i - a.i || a.k - b.k; }
        : function (a, b) { return b.i - a.i || a.bal - b.bal || a.k - b.k; });
    };
    while (m < cap && ds.some(function (d) { return d.bal > 1e-9; })) {
      m++;
      var left = budget;
      ds.forEach(function (d) { if (d.bal > 1e-9) { var c = d.bal * d.i; interest += c; d.bal += c; } });
      ds.forEach(function (d) { if (d.bal > 1e-9) { var p = Math.min(d.min, d.bal, left); d.bal -= p; left -= p; } });
      order().forEach(function (d) { var p = Math.min(d.bal, left); d.bal -= p; left -= p; });
      ds.forEach(function (d) { if (d.bal <= 1e-9 && !d.done) { d.bal = 0; d.done = m; } });
      series.push([m, ds.reduce(function (a, d) { return a + d.bal; }, 0)]);
      if (m > 3 && series[m][1] >= series[m - 3][1] - 1e-9) return { months: Infinity, interest: Infinity, series: series, order: [] };
    }
    var open = ds.some(function (d) { return d.bal > 1e-9; });
    return { months: open ? Infinity : m, interest: open ? Infinity : interest, series: series,
      order: ds.slice().sort(function (a, b) { return a.done - b.done; }).map(function (d) { return { name: d.name, month: d.done }; }) };
  }
  // Months until savings (growing monthly) reach a target. Infinity if they never do.
  function monthsTo(target, current, monthly, rate, cap) {
    cap = cap || 1200;
    var i = rate / 1200, b = current;
    for (var m = 0; m <= cap; m++) { if (b >= target) return m; b = b * (1 + i) + monthly; }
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
    if (!fin(a.months)) return { lead: 'Debt-free in', big: 'Never', tone: 'bad',
      sub: cents(v.payment) + ' a month doesn\'t cover the ' + cents(v.balance * v.apr / 1200) + ' of interest added each month. Pay at least ' + cents(v.balance * v.apr / 1200 + 1) + ' to start shrinking it.',
      share: usd(v.balance) + ' at ' + v.apr + '% paying ' + usd(v.payment) + ' a month never gets paid off.', val: { months: null } };
    var res = { lead: 'Debt-free in', big: span(a.months), tone: 'bad', sub: 'You\'ll pay ' + usd(a.interest) + ' in interest on top of the ' + usd(v.balance) + ' you owe.',
      rows: [row('Paying ' + usd(v.payment) + ' a month', a.months + ' months, ' + usd(a.interest) + ' interest', 100, 'ink')],
      chart: { x: 'years', series: [{ name: 'Paying ' + usd(v.payment), pts: balPts(v.balance, a.rows), tone: 'ink' }] },
      table: { title: 'Year by year', head: ['Year', 'Paid off', 'Interest', 'Balance left'], rows: byYear(a.rows), csv: 'credit-card-payoff.csv' },
      share: usd(v.balance) + ' at ' + v.apr + '% paying ' + usd(v.payment) + ' a month: ' + span(a.months) + ', ' + usd(a.interest) + ' interest.',
      val: { months: a.months, interest: a.interest } };
    if (v.extra > 0 && fin(b.months)) {
      res.rows.push(row('Paying ' + usd(v.payment + v.extra) + ' a month', b.months + ' months, ' + usd(b.interest) + ' interest', b.months / a.months * 100, 'good'));
      res.note = 'An extra ' + usd(v.extra) + ' a month saves ' + usd(a.interest - b.interest) + ' and ' + span(a.months - b.months) + '.';
      res.chart.series.push({ name: 'Paying ' + usd(v.payment + v.extra), pts: balPts(v.balance, b.rows), tone: 'good' });
      res.val.saved = a.interest - b.interest;
    }
    return res;
  };

  R.debts = function (v) {
    var ds = v.debts, total = ds.reduce(function (a, d) { return a + d.balance; }, 0);
    var av = debtPlan(ds, v.extra, 'avalanche'), sn = debtPlan(ds, v.extra, 'snowball'), base = debtPlan(ds, 0, 'avalanche');
    if (!total) return { lead: 'Debt-free in', big: '–', sub: 'Add your debts above.', val: {} };
    if (!fin(av.months)) return { lead: 'Debt-free in', big: 'Never', tone: 'bad', sub: 'Your monthly payments don\'t keep up with the interest. Raise the minimums or the extra amount.', val: { months: null } };
    var best = av.interest <= sn.interest ? av : sn, name = best === av ? 'Avalanche' : 'Snowball';
    var res = { lead: 'Debt-free in', big: span(best.months), tone: 'good',
      sub: name + ' (' + (best === av ? 'highest rate first' : 'smallest balance first') + ') clears ' + usd(total) + ' with ' + usd(best.interest) + ' in interest.',
      rows: [row('Avalanche: highest rate first', av.months + ' months, ' + usd(av.interest) + ' interest', 100, 'good'),
             row('Snowball: smallest balance first', sn.months + ' months, ' + usd(sn.interest) + ' interest', sn.months / av.months * 100, 'ink')],
      chart: { x: 'years', series: [{ name: 'Avalanche', pts: av.series.map(function (p) { return [p[0] / 12, p[1]]; }), tone: 'good' },
                                    { name: 'Snowball', pts: sn.series.map(function (p) { return [p[0] / 12, p[1]]; }), tone: 'ink' }] },
      table: { title: 'Payoff order', head: ['Debt', 'Avalanche: paid off', 'Snowball: paid off'],
               rows: av.order.map(function (o) { var s = sn.order.filter(function (x) { return x.name === o.name; })[0]; return [o.name, 'month ' + o.month, 'month ' + (s ? s.month : '–')]; }), csv: 'debt-payoff-plan.csv' },
      share: usd(total) + ' of debt, debt-free in ' + span(best.months) + ' with the ' + name.toLowerCase() + ' method.',
      val: { avalanche: { months: av.months, interest: av.interest }, snowball: { months: sn.months, interest: sn.interest } } };
    var diff = sn.interest - av.interest;
    res.note = Math.abs(diff) < 1 ? 'Both methods cost the same here. Snowball gives you quicker wins.'
      : 'Avalanche saves ' + usd(diff) + ' in interest. Snowball pays off a first debt sooner, which keeps some people going.';
    if (v.extra > 0 && fin(base.months)) res.note += ' The extra ' + usd(v.extra) + ' a month saves ' + usd(base.interest - av.interest) + ' compared with paying only the minimums.';
    return res;
  };

  R.grow = function (v) {
    var y = Math.max(1, Math.round(v.years)), g = grow(v.monthly, v.rate, y, v.lump), r = real(g.value, v.inflation, y), s = growSeries(v.monthly, v.rate, y, v.lump);
    return { lead: 'In ' + y + ' years you\'d have about', big: usd(g.value), tone: 'good',
      sub: 'You put in ' + usd(g.paid) + '; ' + usd(g.growth) + ' is growth. In today\'s money that\'s about ' + usd(r.value) + '.',
      rows: [row('What you put in', usd(g.paid), g.value ? g.paid / g.value * 100 : 0, 'ink'), row('Growth on top', usd(g.growth), g.value ? g.growth / g.value * 100 : 0, 'good')],
      chart: { x: 'years', series: [{ name: 'Total', pts: s.value, tone: 'good', area: 1 }, { name: 'What you put in', pts: s.paid, tone: 'ink' }] },
      table: { title: 'Year by year', head: ['Year', 'Put in so far', 'Growth so far', 'Total'],
               rows: s.value.slice(1).map(function (p, k) { var paid = s.paid[k + 1][1]; return [String(p[0]), usd(paid), usd(p[1] - paid), usd(p[1])]; }), csv: 'compound-interest.csv' },
      share: usd(v.monthly) + ' a month at ' + v.rate + '% for ' + y + ' years grows to about ' + usd(g.value) + '.', val: g };
  };

  function loanLike(v, principal, kind) {
    var n = Math.round(v.years * 12), pay = payment(principal, v.rate, n), a = amortize(principal, v.rate, pay, 0), b = amortize(principal, v.rate, pay, v.extra);
    return { n: n, pay: pay, a: a, b: b };
  }
  R.mortgage = function (v) {
    var down = v.price * v.down / 100, loan = v.price - down, L = loanLike(v, loan), tax = v.price * v.tax / 1200, ins = v.insurance / 12, pmi = v.down < 20 ? loan * v.pmi / 1200 : 0;
    var tot = L.pay + tax + ins + pmi + v.hoa;
    var res = { lead: 'Monthly payment', big: cents(tot), tone: '',
      sub: 'On a ' + usd(loan) + ' loan after ' + usd(down) + ' down. Over ' + v.years + ' years you\'d pay ' + usd(L.a.interest) + ' in interest.',
      rows: [row('Principal and interest', cents(L.pay), L.pay / tot * 100, 'ink'), row('Property tax', cents(tax), tax / tot * 100, 'good'),
             row('Home insurance', cents(ins), ins / tot * 100, 'good')].concat(pmi ? [row('Mortgage insurance (PMI)', cents(pmi), pmi / tot * 100, 'bad')] : [])
             .concat(v.hoa ? [row('HOA fees', cents(v.hoa), v.hoa / tot * 100, 'good')] : []),
      chart: { x: 'years', series: [{ name: 'Loan balance', pts: balPts(loan, L.a.rows), tone: 'ink' }] },
      table: { title: 'Year by year', head: ['Year', 'Principal paid', 'Interest paid', 'Balance left'], rows: byYear(v.extra > 0 ? L.b.rows : L.a.rows), csv: 'mortgage-schedule.csv' },
      share: usd(v.price) + ' home, ' + v.down + '% down, ' + v.rate + '% for ' + v.years + ' years: ' + cents(tot) + ' a month.',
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
      table: { title: 'Year by year', head: ['Year', 'Principal paid', 'Interest paid', 'Balance left'], rows: byYear(v.extra > 0 ? L.b.rows : L.a.rows), csv: 'loan-schedule.csv' },
      share: usd(v.amount) + ' at ' + v.rate + '% for ' + v.years + ' years: ' + cents(L.pay) + ' a month.', val: { payment: L.pay, interest: L.a.interest } };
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
      sub: need <= 0 ? 'What you have already grows past ' + usd(v.goal) + '. Nothing more to add.' : 'For ' + n + ' months to reach ' + usd(v.goal) + '. Interest adds ' + usd(Math.max(0, v.goal - v.current - m * n)) + ' of it.',
      chart: { x: 'years', series: [{ name: 'Savings', pts: pts, tone: 'good', area: 1 }], target: v.goal },
      share: 'To save ' + usd(v.goal) + ' in ' + v.years + ' years: ' + cents(m) + ' a month.', val: { monthly: m } };
  };

  R.retire = function (v) {
    var need = v.withdrawal > 0 ? v.spending * 100 / v.withdrawal : 0, m = monthsTo(need, v.saved, v.monthly, v.rate), pts = [], b = v.saved, i = v.rate / 1200;
    var yrs = fin(m) ? Math.ceil(m / 12) : 50;
    for (var k = 0; k <= Math.min(yrs, 60) * 12; k++) { if (k % 12 === 0) pts.push([k / 12, b]); b = b * (1 + i) + v.monthly; }
    return { lead: 'Your number', big: usd(need), tone: 'good',
      sub: fin(m) ? (m === 0 ? 'You\'re already there.' : 'Saving ' + usd(v.monthly) + ' a month at ' + v.rate + '%, you get there in about ' + span(m) + '.') : 'At this pace the savings never reach it. Try saving more or spending less.',
      chart: { x: 'years', series: [{ name: 'Savings', pts: pts, tone: 'good', area: 1 }], target: need },
      share: 'To spend ' + usd(v.spending) + ' a year: ' + usd(need) + ' needed' + (fin(m) ? ', about ' + span(m) + ' away.' : '.'), val: { need: need, months: fin(m) ? m : null } };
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
    for (var y = 0; y <= Math.round(v.years); y++) pts.push([y, real(v.amount, v.rate, y).value]);
    return { lead: 'In today\'s money that\'s about', big: usd(r.value), tone: 'bad',
      sub: usd(v.amount) + ' in ' + v.years + ' years buys what ' + usd(r.value) + ' buys today, at ' + v.rate + '% inflation a year. It loses ' + pct((1 - r.value / v.amount) * 100, 0) + ' of its value.',
      chart: { x: 'years', series: [{ name: 'What it buys in today\'s money', pts: pts, tone: 'bad', area: 1 }] },
      share: usd(v.amount) + ' in ' + v.years + ' years at ' + v.rate + '% inflation is worth ' + usd(r.value) + ' today.', val: r };
  };

  R.emergency = function (v) {
    var t = v.expenses * v.months, gap = Math.max(0, t - v.saved), m = gap && v.per > 0 ? Math.ceil(gap / v.per) : gap ? Infinity : 0;
    return { lead: 'Your emergency fund target', big: usd(t), tone: 'good',
      sub: gap ? usd(gap) + ' to go' + (fin(m) ? '. At ' + usd(v.per) + ' a month that\'s ' + span(m) + '.' : '.') : 'You\'re there.',
      rows: [row('Saved', usd(Math.min(v.saved, t)), t ? Math.min(v.saved, t) / t * 100 : 0, 'good'), row('Still to save', usd(gap), t ? gap / t * 100 : 0, 'ink')],
      share: v.months + ' months of costs: ' + usd(t) + '.', val: { target: t, months: fin(m) ? m : null } };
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
    var gain = v.end - v.start, tot = v.start ? gain / v.start * 100 : NaN, ann = v.years > 0 && v.start > 0 && v.end > 0 ? (Math.pow(v.end / v.start, 1 / v.years) - 1) * 100 : NaN;
    return { lead: 'Yearly return', big: pct(ann, 2), tone: ann >= 0 ? 'good' : 'bad',
      sub: 'A total return of ' + pct(tot, 1) + ' (' + usd(gain) + ') over ' + v.years + ' years.',
      share: usd(v.start) + ' to ' + usd(v.end) + ' in ' + v.years + ' years: ' + pct(ann, 2) + ' a year.', val: { total: tot, annual: fin(ann) ? ann : null } };
  };

  return { usd: usd, cents: cents, pct: pct, span: span, amortize: amortize, payment: payment, payoff: payoff, grow: grow,
           real: real, double: double, debtPlan: debtPlan, monthsTo: monthsTo, RUN: R };
})();
if (typeof module !== 'undefined') module.exports = MM;
