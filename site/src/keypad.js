// A safe expression evaluator for the keypad calculator (no eval).
// Supports + − × ÷ ^ %, brackets, unary minus, π, e, and sqrt sin cos tan asin acos atan ln log abs.
var EXPR = (function () {
  var FN = { sqrt: Math.sqrt, ln: Math.log, log: Math.log10, abs: Math.abs, exp: Math.exp };
  var TRIG = { sin: Math.sin, cos: Math.cos, tan: Math.tan, asin: Math.asin, acos: Math.acos, atan: Math.atan };
  function evaluate(src, deg) {
    var s = String(src).replace(/×/g, '*').replace(/÷/g, '/').replace(/−/g, '-').replace(/π/g, 'pi').replace(/\s+/g, ''), i = 0;
    var D = deg ? Math.PI / 180 : 1;
    function peek() { return s[i]; }
    function eat(c) { if (s[i] === c) { i++; return true; } return false; }
    function expr() { var v = term(); for (;;) { if (eat('+')) v += term(); else if (eat('-')) v -= term(); else return v; } }
    function term() { var v = unary(); for (;;) { if (eat('*')) v *= unary(); else if (eat('/')) v /= unary(); else if (i < s.length && /[\d(.a-z]/i.test(peek())) v *= power(); else return v; } }
    function unary() { if (eat('-')) return -unary(); if (eat('+')) return unary(); return power(); }
    function power() { var b = postfix(); if (eat('^')) return Math.pow(b, unary()); return b; }
    function postfix() { var v = atom(); while (eat('%')) v /= 100; if (eat('!')) v = fact(v); return v; }
    function fact(n) { if (n < 0 || n !== Math.floor(n) || n > 170) return NaN; var r = 1; for (var k = 2; k <= n; k++) r *= k; return r; }
    function atom() {
      if (eat('(')) { var v = expr(); if (!eat(')')) throw Error('missing )'); return v; }
      var m = /^(\d+\.?\d*(?:e[+-]?\d+)?|\.\d+)/i.exec(s.slice(i));
      if (m) { i += m[0].length; return parseFloat(m[0]); }
      m = /^[a-z]+/i.exec(s.slice(i));
      if (m) {
        var w = m[0].toLowerCase(); i += m[0].length;
        if (w === 'pi') return Math.PI;
        if (w === 'e') return Math.E;
        var f = FN[w], t = TRIG[w];
        if (!f && !t) throw Error('unknown ' + w);
        var a = atom();
        if (t) return w[0] === 'a' ? t(a) / D : t(a * D);
        return f(a);
      }
      throw Error('unexpected ' + (peek() || 'end'));
    }
    var v = expr();
    if (i < s.length) throw Error('unexpected ' + s[i]);
    return v;
  }
  function show(x) {
    if (!isFinite(x)) return 'Error';
    if (Math.abs(x) >= 1e15 || (x !== 0 && Math.abs(x) < 1e-9)) return x.toExponential(9).replace(/\.?0+e/, 'e');
    return String(Number(x.toPrecision(12)));
  }
  return { evaluate: evaluate, show: show };
})();
if (typeof module !== 'undefined') module.exports = EXPR;
