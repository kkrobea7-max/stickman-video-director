{
const P = JSON.parse(document.getElementById('page').textContent);
const $ = id => document.getElementById(id);
const usd = x => '$' + Math.round(x).toLocaleString('en-US');
const yrs = m => { const y = Math.floor(m / 12), r = m % 12;
  return [y ? y + (y > 1 ? ' years' : ' year') : '', r ? r + (r > 1 ? ' months' : ' month') : ''].filter(Boolean).join(' ') || '0 months'; };
const esc = s => String(s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
const bar = (lab, val, parts) => `<div class="row"><b><span>${esc(lab)}</span><span>${esc(val)}</span></b><div class="trk">${parts.map(([w, c]) => `<i class="${c}" style="width:${Math.max(0, Math.min(100, w))}%"></i>`).join('')}</div></div>`;

const DEFS = {
  grow: { fields: [['monthly', 'Each month ($)', 200], ['rate', 'Yearly return (%)', 7], ['years', 'Years', 30], ['lump', 'Starting amount ($)', 0], ['inflation', 'Inflation (%)', 3]],
    run(v) { const g = CALC.grow(v.monthly, v.rate, Math.max(1, v.years), v.lump), r = CALC.real(g.value, v.inflation, v.years), p = g.value ? g.paid / g.value * 100 : 0;
      return { lead: `In ${v.years} years you'd have about`, big: usd(g.value), red: 1,
        sub: `You put in ${usd(g.paid)}. In today's dollars that's about ${usd(r.value)}.`,
        bars: bar('What you put in', usd(g.paid), [[p, 'k']]) + bar('Growth on top', usd(g.growth), [[p, ''], [100 - p, 'g']]),
        copy: `${usd(v.monthly)} a month at ${v.rate}% for ${v.years} years: ${usd(g.value)} (${usd(g.paid)} put in).` }; } },
  payoff: { fields: [['amount', 'Balance ($)', 5000], ['rate', 'Interest rate (APR %)', 22], ['payment', 'You pay each month ($)', 150], ['extra', 'Extra to try ($)', 100]],
    run(v) { const a = CALC.payoff(v.amount, v.rate, v.payment), c = CALC.payoff(v.amount, v.rate, v.payment + v.extra);
      if (!isFinite(a.months)) return { lead: 'Debt-free in', big: 'Never', sub: `${usd(v.payment)} doesn't cover the ${usd(v.amount * v.rate / 1200)} of interest added each month.`, bars: '',
        copy: `${usd(v.amount)} at ${v.rate}%: paying ${usd(v.payment)} a month never pays it off.` };
      let h = bar(`Paying ${usd(v.payment)}`, `${a.months} months, ${usd(a.interest)} interest`, [[100, 'k']]);
      if (v.extra > 0 && isFinite(c.months)) h += bar(`Paying ${usd(v.payment + v.extra)}`, `${c.months} months, ${usd(c.interest)} interest`, [[c.months / a.months * 100, 'g']]) +
        `<p class="note"><b>The extra ${usd(v.extra)} a month saves ${usd(a.interest - c.interest)} and ${yrs(a.months - c.months)}.</b></p>`;
      return { lead: 'Debt-free in', big: yrs(a.months), sub: `and ${usd(a.interest)} in interest.`, bars: h,
        copy: `${usd(v.amount)} at ${v.rate}% paying ${usd(v.payment)}/mo: ${yrs(a.months)}, ${usd(a.interest)} interest.` }; } },
  loan: { fields: [['amount', 'Loan amount ($)', 30000], ['rate', 'Interest rate (APR %)', 7], ['years', 'Years', 5]],
    run(v) { const l = CALC.loan(v.amount, v.rate, Math.max(1 / 12, v.years)), t = l.payment * l.months, p = t ? v.amount / t * 100 : 0;
      return { lead: 'Your monthly payment', big: usd(l.payment), sub: `Over ${v.years} years you pay ${usd(t)}, of which ${usd(l.interest)} is interest.`,
        bars: bar('The loan', usd(v.amount), [[p, 'k']]) + bar('Interest on top', usd(l.interest), [[p, ''], [100 - p, 'g']]),
        copy: `${usd(v.amount)} at ${v.rate}% for ${v.years} years: ${usd(l.payment)} a month, ${usd(l.interest)} interest.` }; } },
  inflation: { fields: [['amount', 'Amount in the future ($)', 100000], ['rate', 'Inflation (%)', 3], ['years', 'Years from now', 30]],
    run(v) { const r = CALC.real(v.amount, v.rate, v.years), p = v.amount ? r.value / v.amount * 100 : 0;
      return { lead: "In today's money that's about", big: usd(r.value), red: 1, sub: `${usd(v.amount)} in ${v.years} years, at ${v.rate}% inflation a year.`,
        bars: bar('The number on paper', usd(v.amount), [[100, 'k']]) + bar('What it really buys', usd(r.value), [[p, 'g']]),
        copy: `${usd(v.amount)} in ${v.years} years at ${v.rate}% inflation buys what ${usd(r.value)} buys today.` }; } },
  double: { fields: [['rate', 'Yearly rate (%)', 8], ['amount', 'Starting amount ($)', 1000]],
    run(v) { const r = Math.max(0.1, v.rate), d = CALC.double(r); let h = '', n = 0, t = 0; const end = v.amount * 2 ** Math.floor(30 / d.years);
      while (t + d.years <= 30.0001 && n < 12) { n++; t += d.years; const val = v.amount * 2 ** n; h += bar(`Year ${t.toFixed(1)}`, usd(val), [[end ? val / end * 100 : 0, n % 2 ? 'g' : 'k']]); }
      return { lead: 'Money (or debt) doubles in about', big: d.years.toFixed(1) + ' years', red: 1, sub: `The Rule of 72 says ${d.rule.toFixed(1)}. Exact, with yearly compounding: ${d.years.toFixed(1)}.`,
        bars: h ? `<p class="note">${usd(v.amount)} left alone at ${r}% over 30 years:</p>` + h : '',
        copy: `At ${r}%, money (or debt) doubles in about ${d.years.toFixed(1)} years. Rule of 72 says ${d.rule.toFixed(1)}.` }; } }
};

let last = '';
const D = DEFS[P.calc];
if (D) {
  const box = $('calc'), inp = Object.assign({}, ...D.fields.map(f => ({ [f[0]]: f[2] })), P.inputs || {});
  box.innerHTML = `<div class="lead" id="lead"></div><div class="big" id="big"></div><p class="sub" id="sub"></p>
    <div class="f">${D.fields.map(([k, lab]) => `<label>${esc(lab)}<input id="i-${k}" type="number" inputmode="decimal" step="any" min="0" value="${esc(inp[k])}"></label>`).join('')}</div>
    <div id="bars"></div><div class="act"><button id="copy">Copy my result</button><button id="reset" class="ghost">Back to the video's numbers</button><span id="msg">Paste it in the comments.</span></div>`;
  const read = () => Object.assign({}, ...D.fields.map(([k]) => ({ [k]: Math.max(0, parseFloat($('i-' + k).value) || 0) })));
  const draw = () => { const o = D.run(read()); $('lead').textContent = o.lead; $('big').textContent = o.big; $('big').className = 'big' + (o.red ? ' r' : '');
    $('sub').textContent = o.sub; $('bars').innerHTML = o.bars; last = o.copy + (P.code ? ` (code ${P.code})` : ''); };
  box.addEventListener('input', draw);
  $('reset').addEventListener('click', () => { for (const [k] of D.fields) $('i-' + k).value = inp[k]; draw(); });
  $('copy').addEventListener('click', async () => { try { await navigator.clipboard.writeText(last); $('msg').textContent = 'Copied. Paste it in the comments.'; } catch (e) { $('msg').textContent = last; } });
  draw();
}
const go = $('go');
if (go) go.addEventListener('submit', e => { e.preventDefault(); const c = $('code').value.replace(/\D/g, '');
  if ((P.codes || []).includes(c)) location.href = (P.root || '/') + c + '/'; else $('code-msg').textContent = c ? `No video with code ${c} yet. Check the last frame of the video.` : 'Type the number from the end of the video.'; });
}
