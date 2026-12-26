"""Every My Money Maths calculator: its address, inputs, explainer and questions.

The maths is ``MM.RUN[run]`` in src/calcs.js. A field is a dict:
  k      input name (also the URL parameter for shareable links)
  label  what the visitor sees
  d      default value
  unit   "$", "%", "yrs", "mo" or "" (shown beside the box)
  lo/hi  slider range
  min/cap  smallest and largest value accepted at all, typed or from a link. Defaults: a
         length of time starts at the slider's low end and everything else at 0; a
         percentage stops at 100 and everything else at hi * 100
  alt    a second set of slider settings, used when a select has a given value
  step   slider step
  kind   "num" (default), "select" (with ``opts``) or "debts" (the debt list editor)
"""

GROUPS = {
    "debt": "Pay off debt",
    "save": "Save and invest",
    "home": "Home and loans",
    "income": "Income and budget",
}


def f(k, label, d, unit="", lo=0, hi=100, step=1, **kw):
    limits = {"min": lo if unit in ("yrs", "mo") else 0, "cap": 100 if unit == "%" else hi * 100}
    return {"k": k, "label": label, "d": d, "unit": unit, "lo": lo, "hi": hi, "step": step, "kind": "num", **limits, **kw}


def sel(k, label, d, opts):
    return {"k": k, "label": label, "d": d, "kind": "select", "opts": opts}


CALCS = [
    dict(slug="credit-card-payoff", group="debt", run="payoff", name="Credit card payoff",
         title="Credit card payoff calculator", short="When you'll be debt-free, and what extra payments save",
         fields=[f("balance", "Balance", 5000, "$", 0, 30000, 100), f("apr", "Interest rate (APR)", 22, "%", 0, 36, 0.1, cap=500),
                 f("payment", "Monthly payment", 150, "$", 0, 2000, 5), f("extra", "Extra each month", 100, "$", 0, 1000, 5)],
         about=["Enter what you owe, the card's APR and what you pay each month. You'll see the month you're debt-free, the interest you pay on the way, "
                "and how much an extra amount each month saves. The chart shows your balance falling both ways."],
         formula="Each month: interest = balance × APR ÷ 12; new balance = balance + interest − payment, until it reaches zero.",
         faq=[["Why does it say never?", "If your payment is smaller than the interest added each month, the balance never goes down."],
              ["Is this my real payoff date?", "It assumes no new purchases and a fixed rate. In the US, your statement's Minimum Payment Warning box shows your card's own numbers."],
              ["What's the fastest way to pay it off?", "Pay more than the minimum and stop adding new charges. If you have several debts, the debt payoff planner shows which to target first."]]),
    dict(slug="debt-payoff-planner", group="debt", run="debts", name="Debt payoff planner",
         title="Debt payoff planner: snowball vs avalanche", short="Your plan for several debts, and which method saves most",
         fields=[{"k": "debts", "label": "Your debts", "kind": "debts",
                  "d": [["Credit card", 4000, 24, 120], ["Store card", 900, 29, 35], ["Car loan", 9000, 7, 260]]},
                 f("extra", "Extra each month, on top of the minimums", 200, "$", 0, 2000, 10)],
         about=["List every debt with its balance, rate and minimum payment, then add what extra you can pay each month. "
                "The planner pays every minimum, puts the extra on one debt at a time, and rolls each paid-off debt's payment into the next.",
                "Avalanche targets the highest rate first and costs the least interest. Snowball targets the smallest balance first, so you clear a debt sooner, "
                "which keeps many people motivated. You see both."],
         formula="Each month: add interest to every debt, pay every minimum, then put the rest of the budget on the target debt.",
         faq=[["Which is better, snowball or avalanche?", "Avalanche always costs the same or less interest. Snowball can be easier to stick with. The best one is the one you'll keep doing."],
              ["What counts as a minimum payment?", "The minimum due on each statement. For loans, use the fixed monthly payment."]]),
    dict(slug="compound-interest", group="save", run="grow", name="Compound interest",
         title="Compound interest calculator", short="What saving every month grows to",
         fields=[f("monthly", "Each month", 200, "$", 0, 3000, 10), f("rate", "Yearly return", 7, "%", 0, 15, 0.1),
                 f("years", "Years", 30, "yrs", 1, 50, 1, cap=80), f("lump", "Starting amount", 0, "$", 0, 100000, 500),
                 f("inflation", "Inflation", 3, "%", 0, 10, 0.1)],
         about=["Put in an amount every month, add a starting amount if you have one, and pick a yearly return. "
                "It compounds monthly and shows how much is your money and how much is growth on top, plus the answer in today's dollars."],
         formula="Future value = start × (1 + r)ⁿ + monthly × ((1 + r)ⁿ − 1) ÷ r, with r the monthly rate and n the months.",
         faq=[["What return should I use?", "Nobody knows future returns. Since 1928 the S&P 500 has returned about 10% a year, or about 7% after inflation, with dividends reinvested. If you enter a return that already takes inflation out, set inflation to 0 so it isn't counted twice. Returns vary a lot and are never promised, so try a lower number too."],
              ["Are fees and taxes included?", "No. Fees and taxes lower the result, sometimes by a lot over decades."]]),
    dict(slug="savings-goal", group="save", run="goal", name="Savings goal",
         title="Savings goal calculator", short="How much to save each month to hit a goal",
         fields=[f("goal", "Goal", 10000, "$", 0, 100000, 500), f("years", "Years to get there", 3, "yrs", 0.5, 20, 0.5, cap=80),
                 f("rate", "Interest on savings", 4, "%", 0, 10, 0.1), f("current", "Saved already", 0, "$", 0, 50000, 100)],
         about=["Enter a goal, a deadline and what your savings earn. You get the amount to set aside each month."],
         formula="Monthly = (goal − saved × (1 + r)ⁿ) × r ÷ ((1 + r)ⁿ − 1).",
         faq=[["What interest rate should I enter?", "The yearly rate your savings account pays now, shown as APY. Savings rates change, so check again if yours does."],
              ["What if I can't save that much?", "Give yourself more time or lower the goal, and watch the monthly amount fall. Starting with money already saved helps most, because it earns interest the whole way."]]),
    dict(slug="retirement", group="save", run="retire", name="Retirement number",
         title="Retirement calculator: how much do you need?", short="How much you need, and how long it takes",
         fields=[f("spending", "Yearly spending in retirement", 40000, "$", 0, 200000, 1000), f("withdrawal", "Withdrawal rate", 4, "%", 2, 6, 0.1, min=0.5),
                 f("saved", "Saved so far", 50000, "$", 0, 1000000, 1000), f("monthly", "You save each month", 1000, "$", 0, 10000, 50),
                 f("rate", "Yearly return", 7, "%", 0, 12, 0.1), f("inflation", "Inflation", 3, "%", 0, 10, 0.1)],
         about=["A common rule of thumb: withdraw about 4% of your savings in the first year of retirement and the money has historically lasted around 30 years. "
                "That means saving about 25 times your yearly spending. The chart shows when your savings reach it.",
                "Your spending is in today's money, and prices will be higher by the time you stop work. So the number you need rises with inflation while you save. "
                "The monthly amount you save stays the same; raising it each year gets you there sooner."],
         formula="Number = yearly spending ÷ withdrawal rate. Savings grow monthly until they reach that number, which rises with inflation.",
         faq=[["Is 4% safe?", "It comes from past US market data, not a guarantee. Many people plan with 3% to 3.5% to be careful."],
              ["Is this in today's dollars?", "Yes. You enter today's spending, and the number you need rises with the inflation rate you set. Set inflation to 0 to leave rising prices out."]]),
    dict(slug="rule-of-72", group="save", run="double", name="Rule of 72",
         title="Rule of 72 calculator", short="When money (or debt) doubles",
         fields=[f("rate", "Yearly rate", 8, "%", 0.5, 30, 0.5, min=0.1), f("amount", "Starting amount", 1000, "$", 0, 100000, 100)],
         about=["Divide 72 by the yearly rate to get roughly the years it takes to double. It works on debt as well as savings. The exact figure is shown too."],
         formula="Exact years = ln 2 ÷ ln(1 + rate). Rule of 72: years ≈ 72 ÷ rate.",
         faq=[["How accurate is the Rule of 72?", "Close for rates between about 4% and 15%. Above that it drifts, which is why the exact number is shown."]]),
    dict(slug="inflation", group="save", run="inflation", name="Inflation",
         title="Inflation calculator: what money will be worth", short="What a future amount buys in today's money",
         fields=[f("amount", "Amount in the future", 100000, "$", 0, 2000000, 1000), f("rate", "Inflation", 3, "%", 0, 15, 0.1),
                 f("years", "Years from now", 30, "yrs", 1, 60, 1)],
         about=["Money in the future buys less than the same number today. See what it's really worth."],
         formula="Today's value = amount ÷ (1 + inflation)^years.",
         faq=[["What inflation rate should I use?", "Long-run US inflation has averaged roughly 3% a year, but it changes. Try a few rates."]]),
    dict(slug="investment-return", group="save", run="cagr", name="Investment return",
         title="Investment return calculator (CAGR)", short="Your yearly return from start and end values",
         fields=[f("start", "Started with", 10000, "$", 0, 1000000, 500), f("end", "Worth now", 15000, "$", 0, 1000000, 500),
                 f("years", "Years", 3, "yrs", 0.5, 40, 0.5, cap=100)],
         about=["Turns a start value and an end value into a yearly growth rate, so investments held for different lengths of time can be compared."],
         formula="Yearly return = (end ÷ start)^(1 ÷ years) − 1.",
         faq=[["Why isn't it the total return divided by the years?", "Growth builds on itself. 50% over 3 years is 14.47% a year, not 16.67%, because each year's gain also earns in the years after."],
              ["What if I added money along the way?", "Then this overstates your return, because it treats the added money as growth. It fits one amount left alone."]]),
    dict(slug="mortgage", group="home", run="mortgage", name="Mortgage",
         title="Mortgage calculator", short="Monthly payment with tax, insurance and extra payments",
         fields=[f("price", "Home price", 400000, "$", 50000, 2000000, 5000), f("down", "Down payment", 20, "%", 0, 50, 1),
                 f("rate", "Interest rate", 6.5, "%", 0, 12, 0.05), sel("years", "Loan term", "30", [["30", "30 years"], ["20", "20 years"], ["15", "15 years"], ["10", "10 years"]]),
                 f("tax", "Property tax (yearly)", 1.1, "%", 0, 4, 0.05), f("insurance", "Home insurance (yearly)", 1800, "$", 0, 10000, 50),
                 f("pmi", "PMI if under 20% down (yearly)", 0.5, "%", 0, 2, 0.05), f("hoa", "HOA fees (monthly)", 0, "$", 0, 1000, 10),
                 f("extra", "Extra toward principal (monthly)", 0, "$", 0, 3000, 25)],
         about=["The full monthly cost of a fixed-rate mortgage: principal and interest, property tax, insurance, PMI and HOA fees. "
                "Add an extra monthly payment to see how much sooner you'd own the home and how much interest you'd save."],
         formula="Principal and interest = P × r ÷ (1 − (1 + r)^−n), with P the loan, r the monthly rate and n the months.",
         faq=[["When does PMI stop?", "Usually once you own 20% of the home's original value; it must end at 22% on most conventional US loans."],
              ["Does an extra payment always help?", "On a fixed-rate loan, extra principal always cuts total interest. Check your loan has no prepayment penalty."]]),
    dict(slug="loan", group="home", run="loan", name="Loan payment",
         title="Loan calculator (car, personal, student)", short="Monthly payment and total interest",
         fields=[f("amount", "Loan amount", 25000, "$", 0, 150000, 500), f("rate", "Interest rate (APR)", 7.5, "%", 0, 30, 0.1),
                 f("years", "Years", 5, "yrs", 1, 10, 1, cap=40), f("extra", "Extra each month", 0, "$", 0, 1000, 10)],
         about=["For any fixed-rate loan paid monthly: the payment, the total paid back, how much is interest, and what paying extra saves."],
         formula="Payment = P × r ÷ (1 − (1 + r)^−n).", faq=[["Are fees included?", "No. Origination fees and add-ons are extra."]]),
    dict(slug="emergency-fund", group="income", run="emergency", name="Emergency fund",
         title="Emergency fund calculator", short="Your target and how long to get there",
         fields=[f("expenses", "Essential costs each month", 2500, "$", 0, 10000, 50), f("months", "Months to cover", 6, "mo", 1, 12, 1, cap=60),
                 f("saved", "Saved so far", 1000, "$", 0, 50000, 100), f("per", "You can save each month", 300, "$", 0, 3000, 25)],
         about=["Many guides suggest three to six months of essential costs. Enter yours for a target and a timeline."],
         formula="Target = monthly essential costs × months.",
         faq=[["What counts as an essential cost?", "What you'd still have to pay without a job: housing, food, utilities, insurance, transport and minimum debt payments."],
              ["Should I save this or pay off debt first?", "Many people build a small cushion first, so a surprise doesn't go on a card, then pay off high-rate debt, then finish the fund."]]),
    dict(slug="budget-50-30-20", group="income", run="budget", name="50/30/20 budget",
         title="50/30/20 budget calculator", short="Split take-home pay into needs, wants and savings",
         fields=[f("income", "Monthly take-home pay", 4000, "$", 0, 20000, 50)],
         about=["The 50/30/20 rule puts half of take-home pay on needs, 30% on wants and 20% on savings and extra debt payments."],
         formula="Needs = 50%, wants = 30%, savings = 20% of take-home pay.",
         faq=[["Is it based on pay before or after tax?", "After tax: the amount that lands in your account each month."],
              ["What if my needs cost more than half?", "That's common where rent is high. Take the difference from wants first, and keep some savings going even if it's under 20%."]]),
    dict(slug="salary-hourly", group="income", run="pay", name="Salary and hourly pay",
         title="Salary to hourly calculator (and back)", short="Hourly to yearly pay, or yearly to hourly",
         fields=[sel("mode", "I know my", "yearly", [["yearly", "Yearly salary"], ["hourly", "Hourly rate"]]),
                 f("amount", "Amount", 60000, "$", 0, 300000, 500, alt={"field": "mode", "value": "hourly", "hi": 150, "step": 0.25, "d": 30}),
                 f("hours", "Hours a week", 40, "", 1, 80, 1, min=1, cap=168), f("weeks", "Weeks a year", 52, "", 1, 52, 1, min=1, cap=52)],
         about=["Turns a yearly salary into an hourly rate, or an hourly rate into yearly, monthly, biweekly and weekly pay. Before tax."],
         formula="Hourly = salary ÷ (hours a week × weeks a year).",
         faq=[["How many working hours are in a year?", "40 hours a week for 52 weeks is 2,080 hours. So $30 an hour is $62,400 a year."],
              ["Should I count paid time off?", "If your holidays are paid, leave weeks at 52. If you aren't paid for time off, enter only the weeks you work."]]),
]
