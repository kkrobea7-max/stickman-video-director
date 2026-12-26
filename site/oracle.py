"""A second opinion on every calculator, written separately from src/calcs.js.

Works from the textbook definitions in 40-digit decimals: closed formulas where one exists,
a plain month-by-month ledger where it doesn't. test_site.py feeds both sides the same random
inputs, taken from the whole range each field accepts, and compares the answers. Keep this
file independent: fix a disagreement by working out who is right, not by copying the other.
"""

from __future__ import annotations

from decimal import ROUND_CEILING, Decimal as D, getcontext

getcontext().prec = 40
CENT_HALF, LIMIT = D("0.005"), 1200


def d(x) -> D:
    return D(str(x))


def months_of(years) -> int:
    return int((d(years) * 12).to_integral_value(rounding="ROUND_HALF_UP"))


def monthly(rate) -> D:
    return d(rate) / 1200


def instalment(principal: D, rate, n: int) -> D:
    """The level payment whose present value is the loan."""
    i = monthly(rate)
    return principal / sum_discount(i, n) if n else D(0)


def sum_discount(i: D, n: int) -> D:
    return D(n) if i == 0 else (1 - (1 + i) ** -n) / i


def ledger(balance: D, rate, pay: D):
    """Months and interest to clear one debt, or (None, None) if 100 years isn't enough."""
    i, interest, m = monthly(rate), D(0), 0
    while balance > CENT_HALF:
        if m == LIMIT or pay <= balance * i:
            return None, None
        charge = balance * i
        interest += charge
        balance = max(D(0), balance + charge - pay)
        m += 1
    return m, interest


def payoff(v):
    m, interest = ledger(d(v["balance"]), v["apr"], d(v["payment"]))
    out = {"months": m}
    if m is not None:
        out["interest"] = interest
    elif v["extra"] > 0:
        out["withExtra"] = ledger(d(v["balance"]), v["apr"], d(v["payment"]) + d(v["extra"]))[0]
    return out


def scheduled(principal: D, v):
    n = months_of(v["years"])
    pay = instalment(principal, v["rate"], n)
    return pay, pay * n - principal


def mortgage(v):
    loan = d(v["price"]) * (100 - d(v["down"])) / 100
    pay, interest = scheduled(loan, v)
    total = pay + d(v["price"]) * d(v["tax"]) / 1200 + d(v["insurance"]) / 12 + d(v["hoa"])
    if v["down"] < 20:
        total += loan * d(v["pmi"]) / 1200
    return {"payment": pay, "interest": interest, "total": total}


def loan(v):
    pay, interest = scheduled(d(v["amount"]), v)
    return {"payment": pay, "interest": interest}


def pile(lump, each, rate, n: int) -> D:
    i = monthly(rate)
    return d(lump) * (1 + i) ** n + d(each) * (D(n) if i == 0 else ((1 + i) ** n - 1) / i)


def grow(v):
    n = max(1, months_of(v["years"]))
    paid, value = d(v["lump"]) + d(v["monthly"]) * n, pile(v["lump"], v["monthly"], v["rate"], n)
    return {"value": value, "paid": paid, "growth": value - paid}


def goal(v):
    n = max(1, months_of(v["years"]))
    short = d(v["goal"]) - pile(v["current"], 0, v["rate"], n)
    return {"monthly": max(D(0), short / pile(0, 1, v["rate"], n))}


def retire(v):
    need = d(v["spending"]) * 100 / d(v["withdrawal"])
    up, i, have, target = (1 + d(v["inflation"]) / 100) ** (D(1) / 12), monthly(v["rate"]), d(v["saved"]), need
    for m in range(LIMIT + 1):
        if have >= target:
            return {"need": need, "months": m}
        have, target = have * (1 + i) + d(v["monthly"]), target * up
    return {"need": need, "months": None}


def double(v):
    r = d(v["rate"])
    return {"years": D(2).ln() / (1 + r / 100).ln(), "rule": 72 / r}


def inflation(v):
    return {"value": d(v["amount"]) * (1 + d(v["rate"]) / 100) ** -d(v["years"])}


def emergency(v):
    target = d(v["expenses"]) * d(v["months"])
    gap = max(D(0), target - d(v["saved"]))
    m = 0 if not gap else None if not v["per"] else int((gap / d(v["per"])).to_integral_value(rounding=ROUND_CEILING))
    return {"target": target, "months": m}


def budget(v):
    return {"needs": d(v["income"]) / 2, "wants": d(v["income"]) * 3 / 10, "savings": d(v["income"]) / 5}


def pay(v):
    hours = d(v["hours"]) * d(v["weeks"])
    return {"yearly": d(v["amount"]) * hours, "hourly": d(v["amount"])} if v["mode"] == "hourly" else {"yearly": d(v["amount"]), "hourly": d(v["amount"]) / hours}


def cagr(v):
    if not v["start"]:
        return {"total": None, "annual": None}
    ratio = d(v["end"]) / d(v["start"])
    return {"total": (ratio - 1) * 100, "annual": ((ratio ** (1 / d(v["years"])) if ratio else D(0)) - 1) * 100}


def plan(debts, extra, snowball: bool):
    """One debt list, one budget: interest, then minimums, then whatever is left on the target."""
    book = [[d(x["balance"]), monthly(x["rate"]), d(x["min"]), k] for k, x in enumerate(debts) if x["balance"] > 0]
    purse, interest, m = sum(b[2] for b in book) + d(extra), D(0), 0
    while any(b[0] > CENT_HALF for b in book):
        if m == LIMIT:
            return {"months": None, "interest": None}
        m += 1
        left = purse
        live = [b for b in book if b[0] > CENT_HALF]
        for b in live:
            interest += b[0] * b[1]
            b[0] += b[0] * b[1]
            part = min(b[2], b[0])
            b[0] -= part
            left -= part
        live = [b for b in live if b[0] > CENT_HALF]
        for b in sorted(live, key=lambda b: (b[0], -b[1], b[3]) if snowball else (-b[1], b[0], b[3])):
            part = min(left, b[0])
            b[0] -= part
            left -= part
    return {"months": m, "interest": interest}


def debts(v):
    return {"avalanche": plan(v["debts"], v["extra"], False), "snowball": plan(v["debts"], v["extra"], True)}


ANSWER = {"payoff": payoff, "mortgage": mortgage, "loan": loan, "grow": grow, "goal": goal, "retire": retire, "double": double,
          "inflation": inflation, "emergency": emergency, "budget": budget, "pay": pay, "cagr": cagr, "debts": debts}
