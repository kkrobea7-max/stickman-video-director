// Money maths for the calculator site. Mirrors pipeline/vidpipe/calc.py exactly;
// site/vectors.json holds the shared answers both sides are tested against.
var CALC = (function () {
  function grow(monthly, rate, years, lump) {
    lump = lump || 0;
    var n = Math.round(years * 12), i = rate / 100 / 12, g = Math.pow(1 + i, n);
    var value = lump * g + monthly * (i ? (g - 1) / i : n), paid = lump + monthly * n;
    return { value: value, paid: paid, growth: value - paid };
  }
  function real(amount, inflation, years) {
    return { value: amount / Math.pow(1 + inflation / 100, years) };
  }
  function loan(principal, rate, years) {
    var n = Math.round(years * 12), i = rate / 100 / 12;
    var pay = i ? principal * i / (1 - Math.pow(1 + i, -n)) : principal / n;
    return { payment: pay, interest: pay * n - principal, months: n };
  }
  function payoff(balance, rate, payment) {
    var i = rate / 100 / 12;
    if (payment <= balance * i) return { months: Infinity, interest: Infinity };
    var months = i ? Math.ceil(-Math.log(1 - balance * i / payment) / Math.log(1 + i)) : Math.ceil(balance / payment);
    var bal = balance, interest = 0;
    for (var k = 0; k < months; k++) {
      var c = bal * i; interest += c; bal = bal + c - Math.min(payment, bal + c);
    }
    return { months: months, interest: interest };
  }
  function double(rate) {
    return { years: Math.log(2) / Math.log(1 + rate / 100), rule: 72 / rate };
  }
  return { grow: grow, real: real, loan: loan, payoff: payoff, double: double };
})();
if (typeof module !== "undefined") module.exports = CALC;
