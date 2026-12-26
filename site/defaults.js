// Writes defaults.json: each calculator's answer to the numbers it opens with, so the page
// already holds an answer before (or without) JavaScript. Run it after changing the maths
// or a default; test_site.py fails when the file is out of date.
//   python3 -c "import sys, json; sys.path.insert(0, 'site'); import catalog; print(json.dumps(catalog.CALCS))" | node site/defaults.js > site/defaults.json
var MM = require('./src/calcs.js');
var calcs = JSON.parse(require('fs').readFileSync(0, 'utf8')), out = {};
calcs.forEach(function (c) {
  var v = {};
  c.fields.forEach(function (f) {
    if (f.kind === 'debts') v.debts = f.d.map(function (d) { return { name: d[0], balance: d[1], rate: d[2], min: d[3] }; });
    else v[f.k] = f.kind === 'select' && /^\d+$/.test(f.d) ? Number(f.d) : f.d;
  });
  var o = MM.RUN[c.run](v);
  out[c.slug] = { lead: o.lead, big: o.big, tone: o.tone || '', sub: o.sub, note: o.note || '' };
});
process.stdout.write(JSON.stringify(out, null, 1) + '\n');
