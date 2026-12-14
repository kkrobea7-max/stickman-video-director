"""Money math for worked numbers: the outside check on every figure a script says out loud.

A wrong number is the fastest way for a finance channel to lose trust, and the
writer should never grade their own arithmetic (the be-ambitious "outside
judge" rule). ``vidpipe calc`` recomputes the usual Shorts examples and, with
``--job``, appends the result to the job's ``math.md`` so the review digest
shows the owner which numbers were checked.

All rates are yearly percentages (7 means 7%). Contributions are made at the
end of each period.
"""

from __future__ import annotations

import math
from pathlib import Path


def _money(x: float) -> str:
    return f"${x:,.0f}" if abs(x) >= 100 else f"${x:,.2f}"


def future_value(monthly: float = 0.0, rate: float = 0.0, years: float = 0.0, lump: float = 0.0,
                 periods_per_year: int = 12) -> dict:
    n = round(years * periods_per_year)
    i = rate / 100 / periods_per_year
    contrib = monthly * 12 / periods_per_year
    growth = (1 + i) ** n
    fv_lump = lump * growth
    fv_contrib = contrib * ((growth - 1) / i if i else n)
    total = fv_lump + fv_contrib
    paid = lump + contrib * n
    parts = []
    if lump:
        parts.append(f"{_money(lump)} up front")
    if monthly:
        parts.append(f"{_money(monthly)} a month")
    line = (f"{' plus '.join(parts) or 'nothing'} at {rate:g}% a year for {years:g} years "
            f"({ {12: 'monthly', 1: 'yearly', 4: 'quarterly', 365: 'daily'}.get(periods_per_year, f'{periods_per_year}x a year')} compounding) "
            f"grows to {_money(total)}; you put in {_money(paid)}, growth is {_money(total - paid)}")
    return {"value": total, "paid": paid, "growth": total - paid, "line": line}


def loan_payment(principal: float, rate: float, years: float) -> dict:
    n = round(years * 12)
    i = rate / 100 / 12
    pay = principal / n if not i else principal * i / (1 - (1 + i) ** -n)
    interest = pay * n - principal
    line = (f"{_money(principal)} at {rate:g}% for {years:g} years costs {_money(pay)} a month; "
            f"total interest {_money(interest)}")
    return {"payment": pay, "interest": interest, "line": line}


def payoff(balance: float, rate: float, payment: float) -> dict:
    i = rate / 100 / 12
    if payment <= balance * i:
        return {"months": math.inf, "interest": math.inf,
                "line": f"{_money(payment)} a month never pays off {_money(balance)} at {rate:g}%: "
                        f"interest alone is {_money(balance * i)} a month"}
    months = math.ceil(-math.log(1 - balance * i / payment) / math.log(1 + i)) if i else math.ceil(balance / payment)
    # walk the schedule for exact total interest (last payment is smaller)
    bal, interest = balance, 0.0
    for _ in range(months):
        charge = bal * i
        interest += charge
        bal = bal + charge - min(payment, bal + charge)
    line = (f"{_money(balance)} at {rate:g}% paying {_money(payment)} a month takes {months} months "
            f"({months / 12:.1f} years) and {_money(interest)} in interest")
    return {"months": months, "interest": interest, "line": line}


def real_value(amount: float, inflation: float, years: float) -> dict:
    value = amount / (1 + inflation / 100) ** years
    line = f"{_money(amount)} in {years:g} years at {inflation:g}% inflation buys what {_money(value)} buys today"
    return {"value": value, "line": line}


def rule_of_72(rate: float) -> dict:
    exact = math.log(2) / math.log(1 + rate / 100)
    line = f"at {rate:g}% money doubles in {exact:.1f} years (rule of 72 says {72 / rate:.1f})"
    return {"years": exact, "line": line}


def record(job, line: str) -> Path:
    path = job.path("math.md")
    existing = path.read_text(encoding="utf-8") if path.exists() else "# Numbers checked with vidpipe calc\n\n"
    path.write_text(existing + f"- {line}\n", encoding="utf-8")
    return path
