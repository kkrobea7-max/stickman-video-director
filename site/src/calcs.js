// Every calculator's maths and result. Each RUN entry takes the field values and returns
// {lead, big, red, sub, bars, copy, val}; `val` holds the raw numbers the tests check
// (site/vectors.json). Field definitions, explanations and FAQs live in site/catalog.py.
var H = (function () {
  var esc = function (s) { return String(s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); };
  var num = function (x, d) { if (!isFinite(x)) return '–'; d = d == null ? 2 : d; var r = Number(x.toFixed(d)); return r.toLocaleString('en-US', { maximumFractionDigits: d }); };
  var usd = function (x) { return isFinite(x) ? (x < 0 ? '-' : '') + '$' + Math.round(Math.abs(x)).toLocaleString('en-US') : '–'; };
  var cents = function (x) { return isFinite(x) ? '$' + x.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 }) : '–'; };
  var yrs = function (m) { var y = Math.floor(m / 12), r = m % 12; return [y ? y + (y > 1 ? ' years' : ' year') : '', r ? r + (r > 1 ? ' months' : ' month') : ''].filter(Boolean).join(' ') || '0 months'; };
  var bar = function (lab, val, parts) { return '<div class="row"><b><span>' + esc(lab) + '</span><span>' + esc(val) + '</span></b><div class="trk">' + parts.map(function (p) { return '<i class="' + p[1] + '" style="width:' + Math.max(0, Math.min(100, p[0])) + '%"></i>'; }).join('') + '</div></div>'; };
  var split = function (a, b, la, lb, fa, fb) { var t = a + b, p = t ? a / t * 100 : 0; return bar(la, fa(a), [[p, 'k']]) + bar(lb, fb(b), [[p, ''], [100 - p, 'g']]); };
  var date = function (s) { var m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(s || ''); return m ? new Date(+m[1], m[2] - 1, +m[3]) : null; };
  var iso = function (d) { return d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0'); };
  var nice = function (d) { return d.toLocaleDateString('en-US', { weekday: 'long', year: 'numeric', month: 'long', day: 'numeric' }); };
  var DAY = 86400000;
  var days = function (a, b) { return Math.round((Date.UTC(b.getFullYear(), b.getMonth(), b.getDate()) - Date.UTC(a.getFullYear(), a.getMonth(), a.getDate())) / DAY); };
  return { esc: esc, num: num, usd: usd, cents: cents, yrs: yrs, bar: bar, split: split, date: date, iso: iso, nice: nice, days: days };
})();

var CALC = (function () {
  function grow(monthly, rate, years, lump) {
    lump = lump || 0;
    var n = Math.round(years * 12), i = rate / 100 / 12, g = Math.pow(1 + i, n);
    var value = lump * g + monthly * (i ? (g - 1) / i : n), paid = lump + monthly * n;
    return { value: value, paid: paid, growth: value - paid };
  }
  function real(amount, inflation, years) { return { value: amount / Math.pow(1 + inflation / 100, years) }; }
  function loan(principal, rate, years) {
    var n = Math.round(years * 12), i = rate / 100 / 12;
    var pay = n ? (i ? principal * i / (1 - Math.pow(1 + i, -n)) : principal / n) : 0;
    return { payment: pay, interest: pay * n - principal, months: n };
  }
  function payoff(balance, rate, payment) {
    var i = rate / 100 / 12;
    if (payment <= balance * i || payment <= 0) return { months: Infinity, interest: Infinity };
    var months = i ? Math.ceil(-Math.log(1 - balance * i / payment) / Math.log(1 + i)) : Math.ceil(balance / payment);
    var bal = balance, interest = 0;
    for (var k = 0; k < months; k++) { var c = bal * i; interest += c; bal = bal + c - Math.min(payment, bal + c); }
    return { months: months, interest: interest };
  }
  function double(rate) { return { years: Math.log(2) / Math.log(1 + rate / 100), rule: 72 / rate }; }
  return { grow: grow, real: real, loan: loan, payoff: payoff, double: double };
})();

var RUN = (function () {
  var u = H.usd, n = H.num, bar = H.bar;
  var R = {};
  R.grow = function (v) {
    var y = Math.max(1, v.years), g = CALC.grow(v.monthly, v.rate, y, v.lump), r = CALC.real(g.value, v.inflation, y);
    return { lead: 'In ' + y + ' years you\'d have about', big: u(g.value), red: 1, sub: 'You put in ' + u(g.paid) + '. In today\'s dollars that\'s about ' + u(r.value) + '.',
      bars: H.split(g.paid, g.growth, 'What you put in', 'Growth on top', u, u),
      copy: u(v.monthly) + ' a month at ' + v.rate + '% for ' + y + ' years: ' + u(g.value) + ' (' + u(g.paid) + ' put in).', val: g };
  };
  R.payoff = function (v) {
    var a = CALC.payoff(v.amount, v.rate, v.payment), c = CALC.payoff(v.amount, v.rate, v.payment + v.extra);
    if (!isFinite(a.months)) return { lead: 'Debt-free in', big: 'Never', sub: u(v.payment) + ' doesn\'t cover the ' + u(v.amount * v.rate / 1200) + ' of interest added each month.', bars: '',
      copy: u(v.amount) + ' at ' + v.rate + '%: paying ' + u(v.payment) + ' a month never pays it off.', val: { months: null } };
    var h = bar('Paying ' + u(v.payment), a.months + ' months, ' + u(a.interest) + ' interest', [[100, 'k']]);
    if (v.extra > 0 && isFinite(c.months)) h += bar('Paying ' + u(v.payment + v.extra), c.months + ' months, ' + u(c.interest) + ' interest', [[c.months / a.months * 100, 'g']]) +
      '<p class="note"><b>The extra ' + u(v.extra) + ' a month saves ' + u(a.interest - c.interest) + ' and ' + H.yrs(a.months - c.months) + '.</b></p>';
    return { lead: 'Debt-free in', big: H.yrs(a.months), sub: 'and ' + u(a.interest) + ' in interest.', bars: h,
      copy: u(v.amount) + ' at ' + v.rate + '% paying ' + u(v.payment) + '/mo: ' + H.yrs(a.months) + ', ' + u(a.interest) + ' interest.', val: a };
  };
  R.loan = function (v) {
    var l = CALC.loan(v.amount, v.rate, Math.max(1 / 12, v.years));
    return { lead: 'Your monthly payment', big: H.cents(l.payment), sub: 'Over ' + v.years + ' years you pay ' + u(l.payment * l.months) + ', of which ' + u(l.interest) + ' is interest.',
      bars: H.split(v.amount, l.interest, 'The loan', 'Interest on top', u, u),
      copy: u(v.amount) + ' at ' + v.rate + '% for ' + v.years + ' years: ' + H.cents(l.payment) + ' a month, ' + u(l.interest) + ' interest.', val: l };
  };
  R.mortgage = function (v) {
    var p = v.price * (1 - v.down / 100), l = CALC.loan(p, v.rate, Math.max(1, v.years)), tax = v.price * v.tax / 100 / 12, ins = v.insurance / 12, tot = l.payment + tax + ins;
    return { lead: 'Monthly payment', big: H.cents(tot), sub: 'Loan of ' + u(p) + ' after a ' + v.down + '% down payment of ' + u(v.price - p) + '. Total interest over ' + v.years + ' years: ' + u(l.interest) + '.',
      bars: bar('Principal and interest', H.cents(l.payment), [[l.payment / tot * 100, 'k']]) + bar('Property tax', H.cents(tax), [[tax / tot * 100, 'g']]) + bar('Insurance', H.cents(ins), [[ins / tot * 100, 'g']]),
      copy: u(v.price) + ' home, ' + v.down + '% down, ' + v.rate + '% for ' + v.years + ' years: ' + H.cents(tot) + ' a month.', val: { payment: l.payment, total: tot, interest: l.interest } };
  };
  R.inflation = function (v) {
    var r = CALC.real(v.amount, v.rate, v.years);
    return { lead: 'In today\'s money that\'s about', big: u(r.value), red: 1, sub: u(v.amount) + ' in ' + v.years + ' years, at ' + v.rate + '% inflation a year.',
      bars: bar('The number on paper', u(v.amount), [[100, 'k']]) + bar('What it really buys', u(r.value), [[v.amount ? r.value / v.amount * 100 : 0, 'g']]),
      copy: u(v.amount) + ' in ' + v.years + ' years at ' + v.rate + '% inflation buys what ' + u(r.value) + ' buys today.', val: r };
  };
  R.double = function (v) {
    var r = Math.max(0.1, v.rate), d = CALC.double(r), h = '', k = 0, t = 0, end = v.amount * Math.pow(2, Math.floor(30 / d.years));
    while (t + d.years <= 30.0001 && k < 12) { k++; t += d.years; var val = v.amount * Math.pow(2, k); h += bar('Year ' + t.toFixed(1), u(val), [[end ? val / end * 100 : 0, k % 2 ? 'g' : 'k']]); }
    return { lead: 'Money (or debt) doubles in about', big: d.years.toFixed(1) + ' years', red: 1, sub: 'The Rule of 72 says ' + d.rule.toFixed(1) + '. Exact, with yearly compounding: ' + d.years.toFixed(1) + '.',
      bars: h ? '<p class="note">' + u(v.amount) + ' left alone at ' + r + '% over 30 years:</p>' + h : '',
      copy: 'At ' + r + '%, money (or debt) doubles in about ' + d.years.toFixed(1) + ' years.', val: d };
  };
  R['savings-goal'] = function (v) {
    var n = Math.round(v.years * 12), i = v.rate / 1200, g = Math.pow(1 + i, n), need = v.goal - v.current * g;
    var m = need <= 0 ? 0 : (i ? need * i / (g - 1) : need / Math.max(1, n));
    return { lead: 'Save each month', big: H.cents(m), sub: need <= 0 ? 'What you have already grows past the goal.' : 'For ' + n + ' months to reach ' + u(v.goal) + ', with ' + u(v.current) + ' to start.',
      bars: H.split(v.current + m * n, Math.max(0, v.goal - v.current - m * n), 'You put in', 'Growth does the rest', u, u),
      copy: 'To reach ' + u(v.goal) + ' in ' + v.years + ' years at ' + v.rate + '%: ' + H.cents(m) + ' a month.', val: { monthly: m } };
  };
  R['simple-interest'] = function (v) {
    var i = v.amount * v.rate / 100 * v.years;
    return { lead: 'Interest', big: H.cents(i), sub: 'Total after ' + v.years + ' years: ' + H.cents(v.amount + i) + '.', bars: H.split(v.amount, i, 'Principal', 'Interest', u, u),
      copy: u(v.amount) + ' at ' + v.rate + '% simple interest for ' + v.years + ' years: ' + H.cents(i) + ' interest.', val: { interest: i } };
  };
  R.salary = function (v) {
    var yr = v.hourly * v.hours * v.weeks;
    return { lead: 'Yearly pay', big: u(yr), sub: 'Monthly ' + u(yr / 12) + ', every two weeks ' + u(yr / 26) + ', weekly ' + u(v.hourly * v.hours) + '. Before tax.', bars: '',
      copy: H.cents(v.hourly) + ' an hour, ' + v.hours + ' hours a week: ' + u(yr) + ' a year.', val: { yearly: yr } };
  };
  R['hourly-wage'] = function (v) {
    var h = v.hours * v.weeks ? v.salary / (v.hours * v.weeks) : 0;
    return { lead: 'Hourly pay', big: H.cents(h), sub: 'From ' + u(v.salary) + ' a year at ' + v.hours + ' hours a week for ' + v.weeks + ' weeks. Before tax.', bars: '',
      copy: u(v.salary) + ' a year is ' + H.cents(h) + ' an hour.', val: { hourly: h } };
  };
  R.retirement = function (v) {
    var need = v.withdrawal ? v.spending / (v.withdrawal / 100) : 0, gap = Math.max(0, need - v.saved);
    return { lead: 'You\'d need about', big: u(need), red: 1, sub: 'To spend ' + u(v.spending) + ' a year at a ' + v.withdrawal + '% withdrawal rate. ' + (gap ? u(gap) + ' to go.' : 'You\'re there.'),
      bars: H.split(Math.min(v.saved, need), gap, 'Saved so far', 'Still to save', u, u), copy: 'Spending ' + u(v.spending) + ' a year at ' + v.withdrawal + '%: ' + u(need) + ' needed.', val: { need: need } };
  };
  R.roi = function (v) {
    var gain = v.final - v.invested, roi = v.invested ? gain / v.invested * 100 : 0, ann = v.years > 0 && v.invested > 0 && v.final > 0 ? (Math.pow(v.final / v.invested, 1 / v.years) - 1) * 100 : NaN;
    return { lead: 'Return on investment', big: n(roi, 2) + '%', red: roi >= 0 ? 1 : 0, sub: 'Gain of ' + u(gain) + (isFinite(ann) ? '. That\'s ' + n(ann, 2) + '% a year over ' + v.years + ' years.' : '.'), bars: '',
      copy: u(v.invested) + ' to ' + u(v.final) + ': ' + n(roi, 2) + '% return.', val: { roi: roi, annual: isFinite(ann) ? ann : null } };
  };
  R.tip = function (v) {
    var t = v.bill * v.tip / 100, tot = v.bill + t, ppl = Math.max(1, Math.round(v.people));
    return { lead: ppl > 1 ? 'Each person pays' : 'Total with tip', big: H.cents(tot / ppl), sub: 'Tip ' + H.cents(t) + ', total ' + H.cents(tot) + (ppl > 1 ? ', split ' + ppl + ' ways.' : '.'), bars: '',
      copy: H.cents(v.bill) + ' with a ' + v.tip + '% tip: ' + H.cents(tot) + '.', val: { tip: t, total: tot, each: tot / ppl } };
  };
  R['sales-tax'] = function (v) {
    var t = v.price * v.tax / 100;
    return { lead: 'Price with tax', big: H.cents(v.price + t), sub: 'Tax is ' + H.cents(t) + '.', bars: '', copy: H.cents(v.price) + ' plus ' + v.tax + '% tax: ' + H.cents(v.price + t) + '.', val: { total: v.price + t, tax: t } };
  };
  R.discount = function (v) {
    var off = v.price * v.off / 100;
    return { lead: 'You pay', big: H.cents(v.price - off), red: 1, sub: 'You save ' + H.cents(off) + '.', bars: H.split(v.price - off, off, 'You pay', 'You save', H.cents, H.cents),
      copy: H.cents(v.price) + ' with ' + v.off + '% off: ' + H.cents(v.price - off) + '.', val: { price: v.price - off, saved: off } };
  };
  R.budget = function (v) {
    var a = v.income * .5, b = v.income * .3, c = v.income * .2;
    return { lead: 'Needs each month', big: u(a), sub: 'Wants ' + u(b) + ', savings and debt payments ' + u(c) + '.',
      bars: bar('Needs (50%)', u(a), [[50, 'k']]) + bar('Wants (30%)', u(b), [[30, 'g']]) + bar('Savings and debt (20%)', u(c), [[20, 'g']]),
      copy: u(v.income) + ' a month on 50/30/20: ' + u(a) + ' needs, ' + u(b) + ' wants, ' + u(c) + ' savings.', val: { needs: a, wants: b, savings: c } };
  };
  R['emergency-fund'] = function (v) {
    var t = v.expenses * v.months, gap = Math.max(0, t - v.saved), m = v.per > 0 ? Math.ceil(gap / v.per) : Infinity;
    return { lead: 'Your emergency fund target', big: u(t), sub: gap ? u(gap) + ' to go' + (isFinite(m) ? ', about ' + H.yrs(m) + ' at ' + u(v.per) + ' a month.' : '.') : 'You\'re there.',
      bars: H.split(Math.min(v.saved, t), gap, 'Saved', 'To go', u, u), copy: v.months + ' months of ' + u(v.expenses) + ': ' + u(t) + '.', val: { target: t } };
  };
  R['percent-of'] = function (v) {
    var r = v.pct / 100 * v.of;
    return { lead: v.pct + '% of ' + n(v.of, 6) + ' is', big: n(r, 6), sub: '', bars: '', copy: v.pct + '% of ' + n(v.of, 6) + ' = ' + n(r, 6), val: { result: r } };
  };
  R['what-percent'] = function (v) {
    var r = v.of ? v.part / v.of * 100 : NaN;
    return { lead: n(v.part, 6) + ' is this much of ' + n(v.of, 6), big: n(r, 4) + '%', sub: '', bars: '', copy: n(v.part, 6) + ' is ' + n(r, 4) + '% of ' + n(v.of, 6), val: { result: r } };
  };
  R['percent-change'] = function (v) {
    var r = v.from ? (v.to - v.from) / Math.abs(v.from) * 100 : NaN;
    return { lead: r >= 0 ? 'Increase' : 'Decrease', big: (r > 0 ? '+' : '') + n(r, 4) + '%', red: r < 0 ? 1 : 0, sub: 'From ' + n(v.from, 6) + ' to ' + n(v.to, 6) + ', a difference of ' + n(v.to - v.from, 6) + '.', bars: '',
      copy: n(v.from, 6) + ' to ' + n(v.to, 6) + ': ' + n(r, 4) + '%', val: { result: r } };
  };
  R.average = function (v) {
    var xs = String(v.list).split(/[\s,;]+/).map(Number).filter(function (x) { return isFinite(x) && x !== ''; });
    xs = String(v.list).split(/[\s,;]+/).filter(Boolean).map(Number).filter(isFinite);
    if (!xs.length) return { lead: 'Average', big: '–', sub: 'Type some numbers, separated by commas or spaces.', bars: '', copy: '', val: {} };
    var s = xs.slice().sort(function (a, b) { return a - b; }), sum = xs.reduce(function (a, b) { return a + b; }, 0), mean = sum / xs.length, mid = s.length / 2;
    var med = s.length % 2 ? s[Math.floor(mid)] : (s[mid - 1] + s[mid]) / 2, cnt = {}, best = 0, mode = [];
    s.forEach(function (x) { cnt[x] = (cnt[x] || 0) + 1; if (cnt[x] > best) best = cnt[x]; });
    if (best > 1) mode = Object.keys(cnt).filter(function (k) { return cnt[k] === best; }).map(Number);
    var sd = Math.sqrt(xs.reduce(function (a, x) { return a + (x - mean) * (x - mean); }, 0) / xs.length);
    return { lead: 'Average (mean) of ' + xs.length + ' numbers', big: n(mean, 4), sub: 'Median ' + n(med, 4) + ', mode ' + (mode.length ? mode.map(function (x) { return n(x, 4); }).join(', ') : 'none') + ', range ' + n(s[s.length - 1] - s[0], 4) + ', sum ' + n(sum, 4) + ', standard deviation ' + n(sd, 4) + '.',
      bars: '', copy: 'Mean ' + n(mean, 4) + ', median ' + n(med, 4), val: { mean: mean, median: med, sum: sum, sd: sd } };
  };
  R.power = function (v) {
    var r = Math.pow(v.base, v.exp);
    return { lead: n(v.base, 6) + ' to the power ' + n(v.exp, 6), big: Math.abs(r) >= 1e15 || (r && Math.abs(r) < 1e-6) ? r.toExponential(6) : n(r, 8), sub: '', bars: '', copy: n(v.base, 6) + '^' + n(v.exp, 6) + ' = ' + n(r, 8), val: { result: r } };
  };
  R.root = function (v) {
    var k = v.degree || 2, r = v.x < 0 && k % 2 === 1 ? -Math.pow(-v.x, 1 / k) : Math.pow(v.x, 1 / k);
    return { lead: (k === 2 ? 'Square root' : k === 3 ? 'Cube root' : 'Root ' + k) + ' of ' + n(v.x, 6), big: isFinite(r) ? n(r, 8) : 'Not a real number', sub: '', bars: '', copy: 'Root ' + k + ' of ' + n(v.x, 6) + ' = ' + n(r, 8), val: { result: r } };
  };
  R.bmi = function (v) {
    var kg = v.units === 'us' ? v.weight * 0.45359237 : v.weight, m = v.units === 'us' ? v.height * 0.0254 : v.height / 100, b = m ? kg / (m * m) : 0;
    var cat = b < 18.5 ? 'underweight' : b < 25 ? 'a healthy weight' : b < 30 ? 'overweight' : 'obese';
    var lo = 18.5 * m * m, hi = 24.9 * m * m, f = v.units === 'us' ? function (x) { return n(x / 0.45359237, 0) + ' lb'; } : function (x) { return n(x, 1) + ' kg'; };
    return { lead: 'Your BMI', big: n(b, 1), sub: 'That counts as ' + cat + ' for adults. A healthy BMI for your height is ' + f(lo) + ' to ' + f(hi) + '.',
      bars: bar('BMI on a 15 to 40 scale', n(b, 1), [[(b - 15) / 25 * 100, b < 18.5 || b >= 25 ? 'g' : 'k']]), copy: 'BMI ' + n(b, 1) + ' (' + cat + ')', val: { bmi: b } };
  };
  R.calories = function (v) {
    var kg = v.units === 'us' ? v.weight * 0.45359237 : v.weight, cm = v.units === 'us' ? v.height * 2.54 : v.height;
    var bmr = 10 * kg + 6.25 * cm - 5 * v.age + (v.sex === 'male' ? 5 : -161), tdee = bmr * Number(v.activity);
    return { lead: 'Calories a day to keep your weight', big: n(tdee, 0), sub: 'Your body uses about ' + n(bmr, 0) + ' at rest (Mifflin-St Jeor). To lose about 0.5 kg (1 lb) a week, eat around ' + n(tdee - 500, 0) + '.',
      bars: '', copy: 'About ' + n(tdee, 0) + ' calories a day to maintain.', val: { bmr: bmr, tdee: tdee } };
  };
  R.pace = function (v) {
    var s = v.h * 3600 + v.m * 60 + v.s, d = v.unit === 'mi' ? v.distance : v.distance, p = d ? s / d : 0, mm = Math.floor(p / 60), ss = Math.round(p - mm * 60);
    if (ss === 60) { mm++; ss = 0; }
    var sp = s ? d / (s / 3600) : 0;
    return { lead: 'Your pace', big: mm + ':' + String(ss).padStart(2, '0') + ' per ' + v.unit, sub: 'Speed ' + n(sp, 2) + (v.unit === 'mi' ? ' mph' : ' km/h') + '.', bars: '',
      copy: n(d, 2) + ' ' + v.unit + ' in ' + v.h + ':' + String(v.m).padStart(2, '0') + ':' + String(v.s).padStart(2, '0') + ' = ' + mm + ':' + String(ss).padStart(2, '0') + ' per ' + v.unit, val: { pace: p, speed: sp } };
  };
  R.age = function (v) {
    var b = H.date(v.birth), t = H.date(v.on) || new Date();
    if (!b || t < b) return { lead: 'Age', big: '–', sub: 'Pick a birth date before the other date.', bars: '', copy: '', val: {} };
    var y = t.getFullYear() - b.getFullYear(), m = t.getMonth() - b.getMonth(), d = t.getDate() - b.getDate();
    if (d < 0) { m--; d += new Date(t.getFullYear(), t.getMonth(), 0).getDate(); }
    if (m < 0) { y--; m += 12; }
    var tot = H.days(b, t), next = new Date(t.getFullYear(), b.getMonth(), b.getDate()); if (next <= t) next = new Date(t.getFullYear() + 1, b.getMonth(), b.getDate());
    return { lead: 'Age', big: y + (y === 1 ? ' year' : ' years'), sub: y + ' years, ' + m + ' months and ' + d + ' days. That\'s ' + tot.toLocaleString('en-US') + ' days. Next birthday in ' + H.days(t, next) + ' days.', bars: '',
      copy: 'Age: ' + y + ' years, ' + m + ' months, ' + d + ' days.', val: { years: y, months: m, days: d, total: tot } };
  };
  R['date-diff'] = function (v) {
    var a = H.date(v.start), b = H.date(v.end);
    if (!a || !b) return { lead: 'Days between', big: '–', sub: 'Pick two dates.', bars: '', copy: '', val: {} };
    var dd = H.days(a, b), lo = dd < 0 ? b : a, wk = 0, k = Math.abs(dd);
    for (var i = 0; i < k; i++) { var day = new Date(lo.getFullYear(), lo.getMonth(), lo.getDate() + i).getDay(); if (day && day < 6) wk++; }
    return { lead: 'Days between the dates', big: Math.abs(dd).toLocaleString('en-US') + ' days', sub: n(Math.abs(dd) / 7, 2) + ' weeks. ' + wk + ' weekdays (Monday to Friday), counting the start date but not the end date.', bars: '',
      copy: H.iso(a) + ' to ' + H.iso(b) + ': ' + Math.abs(dd) + ' days.', val: { days: Math.abs(dd), weekdays: wk } };
  };
  R['date-add'] = function (v) {
    var a = H.date(v.start);
    if (!a) return { lead: 'Date', big: '–', sub: 'Pick a start date.', bars: '', copy: '', val: {} };
    var sign = v.dir === 'sub' ? -1 : 1, r = new Date(a.getFullYear() + sign * v.years, a.getMonth() + sign * v.months, a.getDate() + sign * (v.days + 7 * v.weeks));
    return { lead: 'The date is', big: H.iso(r), sub: H.nice(r) + '.', bars: '', copy: H.iso(a) + (sign > 0 ? ' + ' : ' - ') + 'time = ' + H.iso(r), val: { date: H.iso(r) } };
  };
  R.hours = function (v) {
    var p = function (s) { var m = /^(\d{1,2}):(\d{2})$/.exec(s || ''); return m ? +m[1] * 60 + +m[2] : null; };
    var a = p(v.from), b = p(v.to);
    if (a == null || b == null) return { lead: 'Time between', big: '–', sub: 'Pick two times.', bars: '', copy: '', val: {} };
    var mins = b - a; if (mins < 0) mins += 1440; mins = Math.max(0, mins - v.break);
    return { lead: 'Time between', big: Math.floor(mins / 60) + 'h ' + (mins % 60) + 'm', sub: n(mins / 60, 2) + ' hours in decimal' + (b < a ? ', crossing midnight' : '') + (v.break ? ', after a ' + v.break + '-minute break' : '') + '.', bars: '',
      copy: v.from + ' to ' + v.to + ': ' + n(mins / 60, 2) + ' hours', val: { minutes: mins } };
  };
  R['fuel-cost'] = function (v) {
    var used = v.units === 'us' ? (v.economy ? v.distance / v.economy : 0) : v.distance * v.economy / 100, cost = used * v.price;
    return { lead: 'Fuel cost', big: H.cents(cost), sub: 'Uses ' + n(used, 2) + (v.units === 'us' ? ' gallons.' : ' litres.') + (v.people > 1 ? ' ' + H.cents(cost / v.people) + ' each for ' + v.people + ' people.' : ''), bars: '',
      copy: 'Trip of ' + n(v.distance, 1) + (v.units === 'us' ? ' miles' : ' km') + ': ' + H.cents(cost) + ' in fuel.', val: { fuel: used, cost: cost } };
  };
  R['unit-price'] = function (v) {
    var a = v.sizeA ? v.priceA / v.sizeA : Infinity, b = v.sizeB ? v.priceB / v.sizeB : Infinity, best = a <= b ? 'A' : 'B', pct = Math.abs(a - b) / Math.max(a, b) * 100;
    return { lead: 'Better value', big: 'Option ' + best, red: 1, sub: 'A costs ' + H.cents(a) + ' per unit, B costs ' + H.cents(b) + '. ' + (a === b ? 'Same price per unit.' : 'Option ' + best + ' is ' + n(pct, 1) + '% cheaper per unit.'),
      bars: bar('Option A per unit', H.cents(a), [[a / Math.max(a, b) * 100, best === 'A' ? 'g' : 'k']]) + bar('Option B per unit', H.cents(b), [[b / Math.max(a, b) * 100, best === 'B' ? 'g' : 'k']]),
      copy: 'Option ' + best + ' is ' + n(pct, 1) + '% cheaper per unit.', val: { a: a, b: b } };
  };
  R.grade = function (v) {
    var p = v.total ? v.score / v.total * 100 : 0, l = p >= 90 ? 'A' : p >= 80 ? 'B' : p >= 70 ? 'C' : p >= 60 ? 'D' : 'F';
    return { lead: 'Your grade', big: n(p, 2) + '%', sub: 'A letter grade of ' + l + ' on the common US scale (90 A, 80 B, 70 C, 60 D).', bars: bar('Score', n(v.score, 2) + ' of ' + n(v.total, 2), [[p, 'g']]),
      copy: n(v.score, 2) + '/' + n(v.total, 2) + ' = ' + n(p, 2) + '% (' + l + ')', val: { percent: p } };
  };
  return R;
})();
// Unit conversion: a number factor is "this many base units"; [scale, offset] is affine
// (temperature); [k] is inverse (fuel use per distance). Mirrors to_base/from_base in build.py.
var CONV = {
  toBase: function (u, x) { var f = u[1]; return Array.isArray(f) ? (f.length === 2 ? x * f[0] + f[1] : f[0] / x) : x * f; },
  fromBase: function (u, b) { var f = u[1]; return Array.isArray(f) ? (f.length === 2 ? (b - f[1]) / f[0] : f[0] / b) : b / f; }
};
if (typeof module !== 'undefined') module.exports = { H: H, CALC: CALC, RUN: RUN, CONV: CONV };
