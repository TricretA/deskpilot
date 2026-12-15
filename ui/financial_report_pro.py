"""'Financial Report 2026 PRO': a 1,200-row transaction register plus a large block of advanced spreadsheet
formulas, typed ON SCREEN into whatever app owns .xlsx (GridCraft, LibreOffice, Excel...).

Pure Python, no Qt: it only builds data (a CSV for the register, rows of cells for the analysis blocks) and a
list of DeskPilot screen steps. Everything lives on ONE sheet in separate blocks, so every reference is a
same-sheet reference and the only navigation used is Ctrl+Home plus arrow presses (ordinary cell navigation,
not an app-specific shortcut). Cell addresses are computed from the layout, never typed by hand, so a block
that moves can't leave a stale reference behind.

Deliberate limits (see README): only things a keyboard can type into a cell are used. Power Query, VBA and
macro solvers can't be typed as formulas, so they are not here. The last block uses Microsoft 365-only
functions (LET, LAMBDA, XLOOKUP, FILTER ...); it sits on its own, to the right, and simply shows #NAME? in an
app that lacks them, without touching anything else. All text is plain ASCII (the typing backend is ASCII-only).
"""
from __future__ import annotations

import csv
import random
from pathlib import Path

MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
          "November", "December"]
REGIONS = ["Nairobi", "Mombasa", "Kisumu", "Nakuru", "Eldoret"]
REGION_WEIGHTS = [35, 20, 15, 15, 15]

INCOME_ITEMS = [("Client Project Alpha", "Services", 185000), ("Website Maintenance", "Services", 45000),
                ("Automation Setup", "Services", 92000), ("Mobile App Milestone", "Services", 135000),
                ("Consulting", "Services", 78000), ("Retainer - Fintech Client", "Services", 210000),
                ("Data Migration Project", "Services", 160000), ("Support Contract Renewal", "Services", 64000),
                ("Training Workshop", "Services", 52000), ("White Label Licence", "Software", 110000),
                ("API Integration Fee", "Software", 48000), ("Analytics Dashboard Build", "Services", 125000)]
EXPENSE_ITEMS = [("Software Subscription", "Software", 8500), ("Internet", "Utilities", 5000),
                 ("Office Supplies", "Operations", 6200), ("Transport", "Travel", 4800),
                 ("Cloud Hosting", "Software", 7200), ("Marketing Spend", "Marketing", 12500),
                 ("Equipment Purchase", "Equipment", 28000), ("Team Salaries", "Salaries", 240000),
                 ("Office Rent", "Office", 60000), ("Business Insurance", "Insurance", 15000),
                 ("Client Lunch", "Travel", 3500), ("Design Tools", "Software", 4200),
                 ("Freelance Design", "Operations", 18000), ("Server Upgrade", "Equipment", 22000),
                 ("Ad Campaign", "Marketing", 30000), ("Power Backup", "Utilities", 9000),
                 ("Courier", "Operations", 2600), ("Legal Retainer", "Operations", 24000)]
EXPENSE_CATEGORIES = ["Software", "Utilities", "Operations", "Travel", "Marketing", "Equipment", "Salaries",
                      "Office", "Insurance"]
BUDGET_FACTORS = [1.06, 0.96, 1.10, 0.93, 1.04, 0.90, 1.02, 1.08, 0.98]   # some over, some under budget
MASTER = [("Services", "KC-100", "Amina", 16), ("Software", "KC-110", "Brian", 16), ("Utilities", "KC-200", "Chloe", 8),
          ("Operations", "KC-210", "Daniel", 16), ("Travel", "KC-220", "Esther", 16), ("Marketing", "KC-300", "Farid", 16),
          ("Equipment", "KC-310", "Grace", 16), ("Salaries", "KC-400", "Hassan", 0), ("Office", "KC-410", "Irene", 16),
          ("Insurance", "KC-420", "Joel", 0)]
MASTER_LIMITS = [500000, 9000, 7000, 20000, 4500, 30000, 28000, 250000, 60000, 15000]
OFFICES = ["Head Office", "Coast Hub", "Lakeside Office", "Rift Office", "North Rift Office"]

REGISTER_HEADER = ["Date", "TxnID", "Description", "Type", "Category", "Region", "Income (KES)", "Expense (KES)",
                   "Net (KES)", "Month", "Quarter", "Status"]
REG_COLS = len(REGISTER_HEADER)          # A..L
FIRST = 3                                 # first data row of the register
BLOCK_COL = 14                            # analysis blocks start in column N (col 13 / M is a gap)
DASH_COL = 31                             # dashboard: column AE
EXTRA_COL = 36                            # Microsoft 365 block: column AJ
DASH_HEIGHT = 25                          # rows in the dashboard block
FINDER_ROW = 1 + DASH_HEIGHT + 2          # the finder and criteria blocks sit under the dashboard


def col(n: int) -> str:
    s = ""
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


def make_transactions(rows: int = 1200, seed: int = 2026) -> list[list]:
    """Deterministic register rows (without title/header): 12 equal months, ~40% income. Every amount is unique
    so top-N lookups (LARGE + INDEX/MATCH) can never land on a tie."""
    if rows < 12 or rows % 12:
        raise ValueError("rows must be a positive multiple of 12")
    rnd = random.Random(seed)
    per_month = rows // 12
    n_income = round(per_month * 0.4)
    used: set[int] = set()
    out: list[list] = []
    tx = 0
    for m in range(1, 13):
        season = 0.85 + 0.05 * m
        inc_mult, exp_mult = rnd.uniform(0.9, 1.1), rnd.uniform(1.45, 1.85)
        picks = []
        for i in range(n_income):
            d, cat, base = INCOME_ITEMS[(i * 7 + m) % len(INCOME_ITEMS)]
            picks.append(("Income", d, cat, base * inc_mult))
        for i in range(per_month - n_income):
            d, cat, base = EXPENSE_ITEMS[(i * 5 + m * 2) % len(EXPENSE_ITEMS)]
            picks.append(("Expense", d, cat, base * exp_mult))
        rnd.shuffle(picks)
        for j, (typ, desc, cat, base) in enumerate(picks):
            amt = int(round(base * season * (0.82 + 0.36 * rnd.random()) / 10.0) * 10)
            while amt in used:
                amt += 10
            used.add(amt)
            tx += 1
            day = 1 + (j * 28) // per_month
            region = rnd.choices(REGIONS, REGION_WEIGHTS)[0]
            if typ == "Income":
                status = rnd.choices(["Paid", "Pending", "Overdue"], [80, 13, 7])[0]
            else:
                status = rnd.choices(["Paid", "Pending"], [95, 5])[0]
            r = FIRST + tx - 1
            out.append([f"2026-{m:02d}-{day:02d}", f"TX-{tx:04d}", desc, typ, cat, region,
                        amt if typ == "Income" else 0, amt if typ == "Expense" else 0, f"=G{r}-H{r}",
                        MONTHS[m - 1], f"Q{(m - 1) // 3 + 1}", status])
    return out


def write_register_csv(path: Path, rows: int = 1200) -> Path:
    tx = make_transactions(rows)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["TRANSACTION REGISTER | 2026"])
        w.writerow(REGISTER_HEADER)
        w.writerows(tx)
    return path


class Layout:
    """Where every block sits plus the exact addresses other blocks need. Filled by build_blocks()."""

    def __init__(self, rows: int):
        self.rows = rows
        self.last = FIRST + rows - 1            # last register data row
        self.blocks: list[dict] = []            # {name, col, row, rows, bold_rows}
        self.k: dict[str, str] = {}             # named addresses, e.g. k['month'] == '$O$3'
        self._row = {BLOCK_COL: 1}

    def rng(self, c: str) -> str:
        return f"${c}${FIRST}:${c}${self.last}"

    def add(self, name: str, rows: list[list], c: int = BLOCK_COL, r: int | None = None, gap: int = 2,
            header_rows: tuple[int, ...] = (0, 1), stack: bool = True) -> int:
        """Place `rows` at column c; returns the anchor row. Blocks in one column stack downward."""
        row = r if r is not None else self._row.get(c, 1)
        width = max(len(x) for x in rows)
        self.blocks.append(dict(name=name, col=c, row=row, rows=rows, width=width, header_rows=header_rows))
        if stack:
            self._row[c] = row + len(rows) + gap
        return row

    def next_row(self, c: int = BLOCK_COL) -> int:
        return self._row.get(c, 1)


def _band_thresholds(tx: list[list]) -> tuple[int, int, int]:
    """Grade thresholds (margin %) cut at the 25/50/75th percentile of the monthly margins, so that all four
    grades really occur among the twelve months."""
    inc = [0.0] * 12
    exp = [0.0] * 12
    for r in tx:
        m = MONTHS.index(r[9])
        inc[m] += r[6]
        exp[m] += r[7]
    margins = sorted(round((i - e) / i * 100, 2) for i, e in zip(inc, exp))
    q = lambda p: margins[min(11, int(p * 12))]
    return int(q(0.25)), int(q(0.5)), int(q(0.75))


def build_blocks(rows: int = 1200) -> Layout:
    tx = make_transactions(rows)
    L = Layout(rows)
    K = L.k
    last = L.last
    G, H, I, D, E, F, J, Kq, Ls, A, B, C = (L.rng(x) for x in "GHIDEFJKLABC")
    c0 = BLOCK_COL
    cc = lambda i: col(c0 + i)                  # i-th column of a block that starts in the band column (0 = N)

    # ---------------------------------------------------------------- parameters + grade bands (N1)
    t1, t2, t3 = _band_thresholds(tx)
    r0 = L.next_row()
    P = lambda off: f"$O${r0 + off}"
    K.update(month=P(2), region=P(3), cat=P(4), alpha=P(5), disc=P(6), g_rev=P(7), g_exp=P(8), big=P(9),
             scen=P(10), txid=P(11))
    band_first, band_last = r0 + 15, r0 + 18
    K.update(band_min=f"$N${band_first}:$N${band_last}", band_grade=f"$O${band_first}:$O${band_last}",
             t1=f"$N${r0 + 16}", t2=f"$N${r0 + 17}", t3=f"$N${r0 + 18}")
    L.add("parameters", [
        ["ASSUMPTIONS AND GRADE BANDS | change an input and everything recalculates"],
        ["Parameter", "Value", "Note"],
        ["Selected month number", 6, "1-12: drives the OFFSET and INDIRECT blocks"],
        ["Selected region", "Nairobi", "Nairobi, Mombasa, Kisumu, Nakuru or Eldoret"],
        ["Selected category", "Software", "Any category used in the register"],
        ["Significance level", 0.05, "Alpha for the confidence intervals"],
        ["Discount rate", 0.12, "Used by the NPV in the investment case"],
        ["Revenue growth 2027", 0.10, "Assumption: 10% growth"],
        ["Expense growth 2027", 0.06, "Assumption: 6% growth"],
        ["Large expense threshold", 10000, "What counts as a large expense, in KES"],
        ["Scenario selector", 1, "1 Base, 2 Best case, 3 Worst case"],
        ["Selected transaction ID", f"TX-{rows // 2:04d}", "Used by the transaction finder"],
        [""],
        ["GRADE BANDS | by profit margin %"],
        ["Margin at least (%)", "Grade", "Meaning"],
        [-1000, "D", "Weak"], [t1, "C", "Fair"], [t2, "B", "Good"], [t3, "A", "Excellent"],
    ], header_rows=(0, 1, 13, 14))

    # ---------------------------------------------------------------- monthly analysis
    r0 = L.next_row()
    m1, m12, mt = r0 + 2, r0 + 13, r0 + 14
    K.update(m_first=m1, m_last=m12, m_tot=mt)
    mon = lambda c: f"${c}${m1}:${c}${m12}"                      # a full monthly column, e.g. mon('P')
    K.update(mon_names=mon("N"), mon_no=mon("O"), mon_inc=mon("P"), mon_exp=mon("Q"), mon_net=mon("R"),
             mon_mar=mon("S"))
    rows_ = [["FINANCIAL ANALYSIS BY MONTH | 2026"],
             ["Month", "Month #", "Income (KES)", "Expenses (KES)", "Net Profit (KES)", "Margin (%)", "Transactions",
              "Expense Ratio (%)", "Income Growth (%)", "Cumulative Net (KES)", "Net Rank", "Grade"]]
    for m in range(12):
        r = m1 + m
        rows_.append([MONTHS[m], m + 1,
                      f"=SUMIFS({G},{J},N{r})", f"=SUMIFS({H},{J},N{r})", f"=P{r}-Q{r}",
                      f"=IFERROR(ROUND(R{r}/P{r}*100,2),0)", f"=COUNTIFS({J},N{r})",
                      f"=IFERROR(ROUND(Q{r}/P{r}*100,2),0)",
                      0 if m == 0 else f"=IFERROR(ROUND((P{r}/P{r - 1}-1)*100,2),0)",
                      f"=SUM($R${m1}:R{r})", f"=RANK.EQ(R{r},$R${m1}:$R${m12},0)",
                      f"=LOOKUP(S{r},{K['band_min']},{K['band_grade']})"])
    rows_.append(["ANNUAL TOTAL", "", f"=SUM(P{m1}:P{m12})", f"=SUM(Q{m1}:Q{m12})", f"=SUM(R{m1}:R{m12})",
                  f"=IFERROR(ROUND(R{mt}/P{mt}*100,2),0)", f"=SUM(T{m1}:T{m12})",
                  f"=IFERROR(ROUND(Q{mt}/P{mt}*100,2),0)", "", f"=W{m12}", "",
                  f"=LOOKUP(S{mt},{K['band_min']},{K['band_grade']})"])
    L.add("monthly", rows_)
    K.update(inc_tot=f"$P${mt}", exp_tot=f"$Q${mt}", net_tot=f"$R${mt}", mar_tot=f"$S${mt}", txn_tot=f"$T${mt}",
             ratio_tot=f"$U${mt}", grade_tot=f"$Y${mt}")

    # ---------------------------------------------------------------- integrity checks
    r0 = L.next_row()
    c1 = r0 + 2
    checks = [
        ("Income: register vs monthly", f"=SUM({G})", f"={K['inc_tot']}"),
        ("Expenses: register vs monthly", f"=SUM({H})", f"={K['exp_tot']}"),
        ("Net: register vs monthly", f"=SUM({I})", f"={K['net_tot']}"),
        ("Rows: COUNTA vs monthly count", f"=COUNTA({B})", f"={K['txn_tot']}"),
        ("Duplicate transaction IDs", f"=SUMPRODUCT((COUNTIF({B},{B})>1)*1)", 0),
        ("Blank cells in the register", f"=COUNTBLANK($A${FIRST}:$L${last})", 0),
        ("Error cells in the Net column", f"=SUMPRODUCT(--ISERROR({I}))", 0),
        ("Date vs Month name mismatches", f"=SUMPRODUCT(--(MONTH({A})<>MATCH({J},{K['mon_names']},0)))", 0),
        ("Date vs Quarter mismatches", f'=SUMPRODUCT(--("Q"&ROUNDUP(MONTH({A})/3,0)<>{Kq}))', 0),
        ("Income/expense type contradictions",
         f'=SUMPRODUCT(({D}="Income")*({H}>0))+SUMPRODUCT(({D}="Expense")*({G}>0))', 0),
    ]
    rows_ = [["INTEGRITY CHECKS | the workbook testing itself"], ["Check", "Value", "Expected", "Result"]]
    for i, (name, f, exp) in enumerate(checks):
        r = c1 + i
        rows_.append([name, f, exp, f'=IF(ROUND(O{r}-P{r},2)=0,"OK","CHECK")'])
    rows_.append(["ALL CHECKS", "", "", f'=IF(COUNTIF(Q{c1}:Q{c1 + len(checks) - 1},"OK")={len(checks)},"ALL OK","REVIEW")'])
    L.add("checks", rows_)
    K.update(checks_all=f"$Q${c1 + len(checks)}")

    # ---------------------------------------------------------------- category x month matrix
    r0 = L.next_row()
    hdr, f1, fl = r0 + 1, r0 + 2, r0 + 2 + len(EXPENSE_CATEGORIES) - 1
    tot = fl + 1
    K.update(mx_hdr=hdr, mx_first=f1, mx_last=fl)
    K.update(mx_cats=f"$N${f1}:$N${fl}", mx_body=f"$O${f1}:$Z${fl}", mx_head=f"$O${hdr}:$Z${tot}",
             mx_months=f"$O${hdr}:$Z${hdr}")
    rows_ = [["EXPENSES BY CATEGORY AND MONTH | SUMIFS with two conditions"],
             ["Category"] + MONTHS + ["Total (KES)", "Share (%)"]]
    for i, cat in enumerate(EXPENSE_CATEGORIES):
        r = f1 + i
        row = [cat]
        for m in range(12):
            row.append(f"=SUMIFS({H},{E},$N{r},{J},{col(15 + m)}${hdr})")
        row += [f"=SUM(O{r}:Z{r})", f"=IFERROR(ROUND(AA{r}/AA${tot}*100,2),0)"]
        rows_.append(row)
    rows_.append(["TOTAL"] + [f"=SUM({col(15 + m)}{f1}:{col(15 + m)}{fl})" for m in range(12)]
                 + [f"=SUM(AA{f1}:AA{fl})", f"=SUM(AB{f1}:AB{fl})"])
    rows_.append(["Peak category"] + [f"=INDEX($N${f1}:$N${fl},MATCH(MAX({col(15 + m)}{f1}:{col(15 + m)}{fl}),"
                                      f"{col(15 + m)}{f1}:{col(15 + m)}{fl},0))" for m in range(12)])
    L.add("category_matrix", rows_)

    # ---------------------------------------------------------------- region analysis
    r0 = L.next_row()
    g1, g5 = r0 + 2, r0 + 2 + len(REGIONS) - 1
    gt = g5 + 1
    K.update(reg_names=f"$N${g1}:$N${g5}", reg_net=f"$Q${g1}:$Q${g5}", reg_first=g1, reg_last=g5)
    rows_ = [["ANALYSIS BY REGION | AVERAGEIFS, MAXIFS, RANK and IFS grading"],
             ["Region", "Income (KES)", "Expenses (KES)", "Net (KES)", "Share of Income (%)", "Transactions",
              "Average Income Txn", "Largest Income Txn", "Margin (%)", "Net Rank", "Grade"]]
    for i, reg in enumerate(REGIONS):
        r = g1 + i
        rows_.append([reg, f"=SUMIFS({G},{F},N{r})", f"=SUMIFS({H},{F},N{r})", f"=O{r}-P{r}",
                      f"=IFERROR(ROUND(O{r}/O${gt}*100,2),0)", f"=COUNTIFS({F},N{r})",
                      f'=IFERROR(ROUND(AVERAGEIFS({G},{F},N{r},{D},"Income"),0),0)', f"=MAXIFS({G},{F},N{r})",
                      f"=IFERROR(ROUND(Q{r}/O{r}*100,2),0)", f"=RANK.EQ(Q{r},$Q${g1}:$Q${g5},0)",
                      f'=IFS(V{r}>={K["t3"]},"A",V{r}>={K["t2"]},"B",V{r}>={K["t1"]},"C",TRUE,"D")'])
    rows_.append(["ALL REGIONS", f"=SUM(O{g1}:O{g5})", f"=SUM(P{g1}:P{g5})", f"=SUM(Q{g1}:Q{g5})",
                  f"=SUM(R{g1}:R{g5})", f"=SUM(S{g1}:S{g5})", f'=IFERROR(ROUND(AVERAGEIFS({G},{D},"Income"),0),0)',
                  f"=MAX(U{g1}:U{g5})", f"=IFERROR(ROUND(Q{gt}/O{gt}*100,2),0)", "", ""])
    L.add("regions", rows_)

    # ---------------------------------------------------------------- payment status
    r0 = L.next_row()
    s1 = r0 + 2
    stat = ["Paid", "Pending", "Overdue"]
    rows_ = [["PAYMENT STATUS | collections and exposure"],
             ["Status", "Income (KES)", "Expenses (KES)", "Transactions", "Share of Count (%)"]]
    for i, s in enumerate(stat):
        r = s1 + i
        rows_.append([s, f"=SUMIFS({G},{Ls},N{r})", f"=SUMIFS({H},{Ls},N{r})", f"=COUNTIFS({Ls},N{r})",
                      f"=IFERROR(ROUND(Q{r}/Q${s1 + 3}*100,2),0)"])
    rows_.append(["ALL STATUSES", f"=SUM(O{s1}:O{s1 + 2})", f"=SUM(P{s1}:P{s1 + 2})", f"=SUM(Q{s1}:Q{s1 + 2})",
                  f"=SUM(R{s1}:R{s1 + 2})"])
    rows_.append(["Collection rate (%)", f"=IFERROR(ROUND(O{s1}/O{s1 + 3}*100,2),0)"])
    rows_.append(["Exposure (pending and overdue)", f"=O{s1 + 2}+O{s1 + 1}"])
    rows_.append(["Late share of income (%)", f"=IFERROR(ROUND(O{s1 + 2}/O{s1 + 3}*100,2),0)"])
    L.add("status", rows_)
    K.update(collect=f"$O${s1 + 4}", exposure=f"$O${s1 + 5}", overdue_share=f"$O${s1 + 6}")

    # ---------------------------------------------------------------- quarterly summary
    r0 = L.next_row()
    q1 = r0 + 2
    rows_ = [["SUMMARY BY QUARTER | 2026"],
             ["Quarter", "Income (KES)", "Expenses (KES)", "Net Profit (KES)", "Margin (%)", "Transactions",
              "Net Growth (%)", "Best Month", "Weakest Month"]]
    for q in range(4):
        r = q1 + q
        rows_.append([f"Q{q + 1}", f"=SUMIFS({G},{Kq},N{r})", f"=SUMIFS({H},{Kq},N{r})", f"=O{r}-P{r}",
                      f"=IFERROR(ROUND(Q{r}/O{r}*100,2),0)", f"=COUNTIFS({Kq},N{r})",
                      0 if q == 0 else f"=IFERROR(ROUND((Q{r}/Q{r - 1}-1)*100,2),0)",
                      f"=INDEX({K['mon_names']},MATCH(MAX(OFFSET($R${m1},{q * 3},0,3,1)),{K['mon_net']},0))",
                      f"=INDEX({K['mon_names']},MATCH(MIN(OFFSET($R${m1},{q * 3},0,3,1)),{K['mon_net']},0))"])
    rows_.append(["YEAR TOTAL", f"=SUM(O{q1}:O{q1 + 3})", f"=SUM(P{q1}:P{q1 + 3})", f"=SUM(Q{q1}:Q{q1 + 3})",
                  f"=IFERROR(ROUND(Q{q1 + 4}/O{q1 + 4}*100,2),0)", f"=SUM(S{q1}:S{q1 + 3})", "", "", ""])
    L.add("quarterly", rows_)

    # ---------------------------------------------------------------- budget vs actual
    actual: dict[str, int] = {}
    for r in tx:
        if r[3] == "Expense":
            actual[r[4]] = actual.get(r[4], 0) + r[7]
    r0 = L.next_row()
    b1 = r0 + 2
    bl = b1 + len(EXPENSE_CATEGORIES) - 1
    rows_ = [["BUDGET VS ACTUAL | 2026"],
             ["Category", "Plan for the Year (KES)", "Actual Expense (KES)", "Variance (KES)", "Variance (%)",
              "Utilisation (%)", "Status", "Alert", "Monthly Run-rate (KES)"]]
    for i, cat in enumerate(EXPENSE_CATEGORIES):
        r = b1 + i
        planned = int(round(actual.get(cat, 0) * BUDGET_FACTORS[i] / 1000.0) * 1000)
        rows_.append([cat, planned, f"=SUMIFS({H},{E},N{r})", f"=O{r}-P{r}", f"=IFERROR(ROUND(Q{r}/O{r}*100,2),0)",
                      f"=IFERROR(ROUND(P{r}/O{r}*100,2),0)", f'=IF(Q{r}>=0,"Within Budget","Over Budget")',
                      f'=IF(S{r}>100,"RED",IF(S{r}>=95,"AMBER","GREEN"))', f"=ROUND(P{r}/12,0)"])
    bt = bl + 1
    rows_.append(["TOTAL", f"=SUM(O{b1}:O{bl})", f"=SUM(P{b1}:P{bl})", f"=SUM(Q{b1}:Q{bl})",
                  f"=IFERROR(ROUND(Q{bt}/O{bt}*100,2),0)", f"=IFERROR(ROUND(P{bt}/O{bt}*100,2),0)",
                  f'=IF(Q{bt}>=0,"Within Budget","Over Budget")', f'=IF(S{bt}>100,"RED",IF(S{bt}>=95,"AMBER","GREEN"))',
                  f"=SUM(V{b1}:V{bl})"])
    L.add("budget", rows_)
    K.update(bud_names=f"$N${b1}:$N${bl}", bud_util=f"$S${b1}:$S${bl}", bud_status=f"$T${b1}:$T${bl}")

    # ---------------------------------------------------------------- descriptive statistics
    r0 = L.next_row()
    st1 = r0 + 2
    src = {"O": K["mon_inc"], "P": K["mon_exp"], "Q": K["mon_net"], "R": K["mon_mar"]}
    sel = K["month"]
    alpha = K["alpha"]
    stats = [
        ("Count", "=COUNT({x})"), ("Total", "=SUM({x})"), ("Mean", "=AVERAGE({x})"), ("Median", "=MEDIAN({x})"),
        ("Min", "=MIN({x})"), ("Max", "=MAX({x})"), ("Range", "=MAX({x})-MIN({x})"),
        ("Variance (sample)", "=VAR.S({x})"), ("Variance (population)", "=VAR.P({x})"),
        ("Std dev (sample)", "=STDEV.S({x})"), ("Std dev (population)", "=STDEV.P({x})"),
        ("Coefficient of variation (%)", "=IFERROR(ROUND(STDEV.S({x})/AVERAGE({x})*100,2),0)"),
        ("Standard error", "=STDEV.S({x})/SQRT(COUNT({x}))"), ("Skewness", "=SKEW({x})"), ("Kurtosis", "=KURT({x})"),
        ("10th percentile", "=PERCENTILE.INC({x},0.1)"), ("Quartile 1", "=QUARTILE.INC({x},1)"),
        ("Quartile 3", "=QUARTILE.INC({x},3)"), ("90th percentile", "=PERCENTILE.INC({x},0.9)"),
        ("Interquartile range", "=QUARTILE.INC({x},3)-QUARTILE.INC({x},1)"),
        ("Geometric mean", '=IFERROR(GEOMEAN({x}),"n/a")'), ("Trimmed mean (20%)", "=TRIMMEAN({x},0.2)"),
        ("Second largest", "=LARGE({x},2)"), ("Second smallest", "=SMALL({x},2)"),
        ("Average absolute deviation", "=AVEDEV({x})"), ("Sum of squared deviations", "=DEVSQ({x})"),
        ("Confidence half-width (normal)", f"=CONFIDENCE.NORM({alpha},STDEV.S({{x}}),COUNT({{x}}))"),
        ("Confidence interval lower", f"=AVERAGE({{x}})-CONFIDENCE.NORM({alpha},STDEV.S({{x}}),COUNT({{x}}))"),
        ("Confidence interval upper", f"=AVERAGE({{x}})+CONFIDENCE.NORM({alpha},STDEV.S({{x}}),COUNT({{x}}))"),
        ("Confidence half-width (t)", f"=CONFIDENCE.T({alpha},STDEV.S({{x}}),COUNT({{x}}))"),
        ("Selected month: z-score", f"=STANDARDIZE(INDEX({{x}},{sel}),AVERAGE({{x}}),STDEV.S({{x}}))"),
        ("Selected month: rank", f"=RANK.EQ(INDEX({{x}},{sel}),{{x}},0)"),
        ("Selected month: percent rank", f"=ROUND(PERCENTRANK.INC({{x}},INDEX({{x}},{sel}))*100,1)"),
    ]
    rows_ = [["DESCRIPTIVE STATISTICS | on the 12 monthly figures"],
             ["Statistic", "Income (KES)", "Expenses (KES)", "Net Profit (KES)", "Margin (%)"]]
    for label, tpl in stats:
        rows_.append([label] + [tpl.replace("{x}", src[c]) for c in "OPQR"])
    L.add("statistics", rows_)

    # ---------------------------------------------------------------- correlation and regression
    r0 = L.next_row()
    no, inc_, exp_, net_, mar_ = K["mon_no"], K["mon_inc"], K["mon_exp"], K["mon_net"], K["mon_mar"]
    pairs = [("Income vs Expenses", inc_, exp_), ("Time vs Income", no, inc_), ("Time vs Net Profit", no, net_),
             ("Income vs Net Profit", inc_, net_), ("Time vs Margin", no, mar_)]
    rows_ = [["CORRELATION AND REGRESSION | x explains y"],
             ["Pair (x vs y)", "Pearson r", "R squared", "Slope", "Intercept", "Std error of estimate",
              "Covariance (sample)", "Predicted y at 1.1 x max"]]
    for name, x, y in pairs:
        rows_.append([name, f"=CORREL({x},{y})", f"=RSQ({y},{x})", f"=SLOPE({y},{x})", f"=INTERCEPT({y},{x})",
                      f"=STEYX({y},{x})", f"=COVARIANCE.S({x},{y})", f"=FORECAST(MAX({x})*1.1,{y},{x})"])
    rows_.append([""])
    rows_.append(["Hypothesis tests and probabilities", "Result"])
    rows_.append(["T-test p-value: income vs expenses", f"=T.TEST({inc_},{exp_},2,3)"])
    rows_.append(["F-test p-value: income vs expenses", f"=F.TEST({inc_},{exp_})"])
    rows_.append(["Chance a month loses money (normal model)", f"=NORM.DIST(0,AVERAGE({net_}),STDEV.S({net_}),TRUE)"])
    rows_.append(["Net profit at the 95th percentile", f"=NORM.INV(0.95,AVERAGE({net_}),STDEV.S({net_}))"])
    L.add("regression", rows_, header_rows=(0, 1, 8))

    # ---------------------------------------------------------------- lookups
    r0 = L.next_row()
    t1r = r0 + 2
    tl = t1r + len(MASTER) - 1
    K.update(mst_all=f"$N${t1r}:$R${tl}", mst_cat=f"$N${t1r}:$N${tl}", mst_owner=f"$P${t1r}:$P${tl}")
    rows_ = [["MASTER DATA | category lookup table"], ["Category", "Ledger Code", "Owner", "Tax Rate (%)", "Approval Limit (KES)"]]
    for (cat, cost, owner, tax), lim in zip(MASTER, MASTER_LIMITS):
        rows_.append([cat, cost, owner, tax, lim])
    L.add("master", rows_)

    r0 = L.next_row()
    cat, reg, mnth, txid = K["cat"], K["region"], K["month"], K["txid"]
    rows_ = [["ADVANCED LOOKUPS | VLOOKUP, HLOOKUP, INDEX/MATCH, LOOKUP, CHOOSE"], ["Question", "Result"],
             ["Owner of the selected category (VLOOKUP)", f"=VLOOKUP({cat},{K['mst_all']},3,FALSE)"],
             ["Cost centre (INDEX/MATCH)", f"=INDEX($O${t1r}:$O${tl},MATCH({cat},{K['mst_cat']},0))"],
             ["Spend, selected category and month (INDEX two-way)",
              f"=INDEX({K['mx_body']},MATCH({cat},{K['mx_cats']},0),{mnth})"],
             ["Same figure found with HLOOKUP",
              f"=HLOOKUP(INDEX({K['mon_names']},{mnth}),{K['mx_head']},MATCH({cat},{K['mx_cats']},0)+1,FALSE)"],
             ["Approval limit exceeded how many times (COUNTIFS)",
              f'=COUNTIFS({E},{cat},{H},">"&VLOOKUP({cat},{K["mst_all"]},5,FALSE))'],
             ["Tax on the selected category's spend", f"=ROUND(SUMIFS({H},{E},{cat})*VLOOKUP({cat},{K['mst_all']},4,FALSE)/100,0)"],
             ["Annual grade by LOOKUP", f"=LOOKUP({K['mar_tot']},{K['band_min']},{K['band_grade']})"],
             ["Grade band position (MATCH type 1)", f"=MATCH({K['mar_tot']},{K['band_min']},1)"],
             ["Which quarter is the selected month (CHOOSE)", f'=CHOOSE(ROUNDUP({mnth}/3,0),"Q1","Q2","Q3","Q4")'],
             ["Branch for the selected region (CHOOSE + MATCH)",
              "=CHOOSE(MATCH(" + reg + "," + K["reg_names"] + ",0)," + ",".join(f'"{o}"' for o in OFFICES) + ")"],
             ]
    L.add("lookups", rows_)
    # transaction finder: its own block under the dashboard (column AE), so its field names never share a column
    # with other labels (see the autocomplete note in the tests)
    r0 = FINDER_ROW
    fc = col(DASH_COL)
    frows = [["TRANSACTION FINDER | the ID typed in the parameters block, the whole row"], ["Field", "Value"]]
    for h in REGISTER_HEADER:
        if h != "TxnID":
            frows.append([h, f"=INDEX($A${FIRST}:$L${last},MATCH({txid},{B},0),MATCH({fc}{r0 + len(frows)},$A$2:$L$2,0))"])
    L.add("finder", frows, c=DASH_COL, r=FINDER_ROW, header_rows=(0, 1))

    # ---------------------------------------------------------------- dynamic references (OFFSET / INDIRECT)
    r0 = L.next_row()
    inc_first = f"$P${m1}"
    rows_ = [["DYNAMIC REFERENCES | OFFSET, INDIRECT, ADDRESS follow the selected month"], ["Question", "Result"],
             ["Selected month name (INDIRECT)", f'=INDIRECT("N"&({m1 - 1}+{mnth}))'],
             ["Income of that month (INDIRECT)", f'=INDIRECT("P"&({m1 - 1}+{mnth}))'],
             ["Cell it came from (ADDRESS)", f"=ADDRESS({m1 - 1}+{mnth},16)"],
             ["Year to date income (OFFSET)", f"=SUM(OFFSET({inc_first},0,0,{mnth},1))"],
             ["Year to date expenses (OFFSET)", f"=SUM(OFFSET($Q${m1},0,0,{mnth},1))"],
             ["Year to date net profit", f"=SUM(OFFSET($R${m1},0,0,{mnth},1))"],
             ["Year to date, non-volatile (INDEX range)", f"=SUM($R${m1}:INDEX({K['mon_net']},{mnth}))"],
             ["Year to date (INDIRECT range)", f'=SUM(INDIRECT("R{m1}:R"&({m1 - 1}+{mnth})))'],
             ["Rolling 3 month net (OFFSET)", f"=SUM(OFFSET($R${m1},MAX({mnth}-3,0),0,MIN(3,{mnth}),1))"],
             ["Rolling 3 month average income", f"=AVERAGE(OFFSET({inc_first},MAX({mnth}-3,0),0,MIN(3,{mnth}),1))"],
             ["Projected full year from YTD", f"=ROUND(SUM(OFFSET({inc_first},0,0,{mnth},1))/{mnth}*12,0)"],
             ["Last used register row", f"=COUNTA({B})+{FIRST - 1}"],
             ["Row and column of this cell", f'=ROW()&" / "&COLUMN()']]
    L.add("dynamic", rows_)

    # ---------------------------------------------------------------- multi-condition and dynamic filtering
    r0 = L.next_row()
    big = K["big"]
    crit_hdr = L.next_row(DASH_COL) + 1                      # header row of the criteria block (below the finder)
    cr, cr2 = col(DASH_COL), col(DASH_COL + 2)
    rows_ = [["MULTI-CONDITION CALCULATIONS | the selected region and category filter everything"], ["Question", "Result"],
             ["Expenses: selected category and region", f"=SUMIFS({H},{E},{cat},{F},{reg})"],
             ["Large expenses in that category (count)", f'=COUNTIFS({E},{cat},{H},">"&{big})'],
             ["Average expense in that category", f'=IFERROR(ROUND(AVERAGEIFS({H},{E},{cat},{H},">0"),0),0)'],
             ["Largest expense in that category", f"=MAXIFS({H},{E},{cat})"],
             ["Smallest expense in that category", f'=MINIFS({H},{E},{cat},{H},">0")'],
             ["Unpaid late income in the selected region (SUMPRODUCT)",
              f'=SUMPRODUCT(({F}={reg})*({D}="Income")*({Ls}="Overdue")*{G})'],
             ["Income already collected in the region, selected month",
              f'=SUMPRODUCT(({F}={reg})*({Ls}="Paid")*({J}=INDEX({K["mon_names"]},{mnth}))*{G})'],
             ["Descriptions containing Retainer (wildcard)", f'=COUNTIFS({C},"*Retainer*")'],
             ["Transactions between two dates (March)", f'=COUNTIFS({A},">="&DATE(2026,3,1),{A},"<="&DATE(2026,3,31))'],
             ["Distinct regions in the register", f"=SUMPRODUCT(1/COUNTIF({F},{F}))"],
             ["Subtotal of income (ignores hidden rows)", f"=SUBTOTAL(109,{G})"],
             ["DSUM: expenses matching the criteria below", f'=DSUM($A$2:$L${last},"Expense (KES)",{cr}{crit_hdr}:{cr2}{crit_hdr + 1})'],
             ["DCOUNT: matching expense rows", f'=DCOUNT($A$2:$L${last},"Expense (KES)",{cr}{crit_hdr}:{cr2}{crit_hdr + 1})']]
    L.add("filters", rows_)
    L.add("criteria", [["CRITERIA FOR DSUM AND DCOUNT | linked to the selected values"], ["Category", "Region", "Type"],
                       [f"={cat}", f"={reg}", "Expense"]], c=DASH_COL, header_rows=(0, 1))

    # ---------------------------------------------------------------- top / bottom lists
    r0 = L.next_row()
    top1 = r0 + 2
    rows_ = [["TOP 10 INCOME TRANSACTIONS | LARGE + INDEX/MATCH (every amount is unique)"],
             ["Rank", "Size (KES)", "Transaction ID", "Description", "Region", "Status"]]
    for k in range(1, 11):
        r = top1 + k - 1
        rows_.append([k, f"=LARGE({G},N{r})", f"=INDEX({B},MATCH(O{r},{G},0))", f"=INDEX({C},MATCH(O{r},{G},0))",
                      f"=INDEX({F},MATCH(O{r},{G},0))", f"=INDEX({Ls},MATCH(O{r},{G},0))"])
    rows_.append([""])
    rows_.append(["5 SMALLEST EXPENSES | SMALL skipping the zero rows"])
    rows_.append(["Rank", "Size (KES)", "Transaction ID", "Description", "Category", "Status"])
    low1 = top1 + 10 + 3
    for k in range(1, 6):
        r = low1 + k - 1
        rows_.append([k, f"=SMALL({H},COUNTIF({H},0)+N{r})", f"=INDEX({B},MATCH(O{r},{H},0))",
                      f"=INDEX({C},MATCH(O{r},{H},0))", f"=INDEX({E},MATCH(O{r},{H},0))", f"=INDEX({Ls},MATCH(O{r},{H},0))"])
    L.add("toplists", rows_, header_rows=(0, 1, 13, 14))

    # ---------------------------------------------------------------- 2027 forecast
    r0 = L.next_row()
    g_r, g_e, sc = K["g_rev"], K["g_exp"], K["scen"]
    rows_: list[list] = []

    def put(*cells) -> int:
        """Append a row; returns its absolute sheet row so later rows can point at it."""
        rows_.append(list(cells))
        return r0 + len(rows_) - 1

    put("FINANCIAL FORECAST | 2027")
    put("Based on 2026 totals; every assumption lives in the parameters block")
    put("Metric", "Value", "Note")
    r_inc = put("2026 annual income", f"={K['inc_tot']}", "Linked to the monthly analysis")
    r_exp = put("2026 annual expenses", f"={K['exp_tot']}", "Linked to the monthly analysis")
    r_si = put("Scenario income adjustment", f"=CHOOSE({sc},0,0.05,-0.07)", "Base 0, Best +5%, Worst -7%")
    r_se = put("Scenario expense adjustment", f"=CHOOSE({sc},0,-0.02,0.04)", "Base 0, Best -2%, Worst +4%")
    r_pi = put("2027 projected income", f"=O{r_inc}*(1+{g_r})*(1+O{r_si})", "Growth and scenario applied")
    r_pe = put("2027 projected expenses", f"=O{r_exp}*(1+{g_e})*(1+O{r_se})", "Growth and scenario applied")
    r_pn = put("2027 projected net profit", f"=O{r_pi}-O{r_pe}", "Income less expenses")
    r_pm = put("2027 projected margin (%)", f"=IFERROR(ROUND(O{r_pn}/O{r_pi}*100,2),0)", "Net profit over income")
    put("Income needed for a 40% margin", f"=ROUND(O{r_pe}/(1-0.4),0)", "At the projected expenses")
    put("First profitable month of 2026",
        f'=IFERROR(INDEX({K["mon_names"]},MATCH(1,INDEX(--({K["mon_net"]}>0),0),0)),"none")', "INDEX/MATCH array trick")
    put("")
    put("TREND FORECAST BY MONTH | linear trend vs growth method")
    h_fc = put("Month", "Month #", "Trend Income", "Trend Expenses", "Growth Income", "Growth Expenses",
               "Trend Net", "Growth Net", "Blended Net")
    base = h_fc + 1
    for m in range(12):
        r = base + m
        put(MONTHS[m], 13 + m,
            f"=ROUND(FORECAST(O{r},{K['mon_inc']},{K['mon_no']}),0)",
            f"=ROUND(FORECAST(O{r},{K['mon_exp']},{K['mon_no']}),0)",
            f"=ROUND(INDEX({K['mon_inc']},{m + 1})*(1+{g_r}),0)", f"=ROUND(INDEX({K['mon_exp']},{m + 1})*(1+{g_e}),0)",
            f"=P{r}-Q{r}", f"=R{r}-S{r}", f"=ROUND(AVERAGE(T{r}:U{r}),0)")
    ft = put("YEAR 2027", "", *[f"=SUM({c}{base}:{c}{base + 11})" for c in "PQRSTUV"])
    L.add("forecast", rows_, header_rows=(0, 2, 13, h_fc - r0))
    K.update(fc_net=f"$O${r_pn}", fc_margin=f"$O${r_pm}", fc_blend=f"$V${ft}")

    # ---------------------------------------------------------------- investment, loan, depreciation
    r0 = L.next_row()
    rows_ = []
    disc = K["disc"]
    invest = int(round(sum(r[6] - r[7] for r in tx) * 2.5 / 1e6) * 1e6) or 1_000_000   # about 2.5 years of net profit
    put("INVESTMENT CASE | NPV, IRR, payback, loan and depreciation")
    put("Item", "Value", "Note")
    r_i0 = put("Initial investment (KES)", invest, "Editable")
    r_y1 = put("Year 1 cash flow", f"={K['fc_blend']}", "Blended 2027 net profit")
    r_y2 = put("Year 2 cash flow", f"=ROUND(O{r_y1}*(1+{g_r}),0)", "Grows with revenue")
    r_y3 = put("Year 3 cash flow", f"=ROUND(O{r_y2}*(1+{g_r}),0)", "Grows with revenue")
    r_y4 = put("Year 4 cash flow", f"=ROUND(O{r_y3}*(1+{g_r}),0)", "Grows with revenue")
    r_y5 = put("Year 5 cash flow", f"=ROUND(O{r_y4}*(1+{g_r}),0)", "Grows with revenue")
    r_npv = put("Net present value", f"=ROUND(NPV({disc},O{r_y1}:O{r_y5})-O{r_i0},0)", "At the discount rate")
    r_irr_row = put("Internal rate of return (%)", "", "From the cash flow series below")
    put("Payback (years)", f"=IFERROR(ROUND(O{r_i0}/AVERAGE(O{r_y1}:O{r_y5}),2),0)", "Simple, on the average flow")
    put("")
    put("Cash flow series for IRR", "Period")
    s0 = put(f"=-O{r_i0}", "Year 0")
    for k, ry in enumerate((r_y1, r_y2, r_y3, r_y4, r_y5), 1):
        put(f"=O{ry}", f"Year {k}")
    rows_[r_irr_row - r0][1] = f'=IFERROR(ROUND(IRR(N{s0}:N{s0 + 5})*100,2),"no solution")'
    put("")
    r_la = put("Loan amount (equipment)", 6000000, "Amount in KES")
    r_lr = put("Annual interest rate", 0.14, "Editable")
    r_lt = put("Term (months)", 36, "Editable")
    r_pm_ = put("Instalment per period (PMT)", f"=ROUND(-PMT(O{r_lr}/12,O{r_lt},O{r_la}),0)", "Level instalment")
    put("Interest in month 1 (IPMT)", f"=ROUND(-IPMT(O{r_lr}/12,1,O{r_lt},O{r_la}),0)", "First instalment")
    put("Principal in month 1 (PPMT)", f"=ROUND(-PPMT(O{r_lr}/12,1,O{r_lt},O{r_la}),0)", "First instalment")
    put("Interest paid over the term", f"=O{r_pm_}*O{r_lt}-O{r_la}", "Payments less amount borrowed")
    put("")
    r_c = put("Server cost", 12000000, "Amount in KES")
    r_s = put("Salvage value", 1200000, "Amount in KES")
    r_l = put("Useful life (years)", 5, "Years")
    put("Straight-line depreciation (SLN)", f"=ROUND(SLN(O{r_c},O{r_s},O{r_l}),0)", "Per year")
    put("Double-declining, year 1 (DDB)", f"=ROUND(DDB(O{r_c},O{r_s},O{r_l},1),0)", "First year")
    put("Sum-of-years, year 1 (SYD)", f"=ROUND(SYD(O{r_c},O{r_s},O{r_l},1),0)", "First year")
    put("Future value of saving 1,000,000 a month for 3 years at 8%", "=ROUND(-FV(0.08/12,36,1000000),0)", "FV")
    L.add("investment", rows_, header_rows=(0, 1, 12))
    K.update(npv=f"$O${r_npv}", irr=f"$O${r_irr_row}", pmt=f"$O${r_pm_}")

    # ---------------------------------------------------------------- dashboard (its own band, column AE)
    rows_ = [["FINANCIAL REPORT 2026 | PRO"],
             ["Annual performance overview | Illustrative sample figures | Replace with actual data"],
             ["Metric", "Value", "Interpretation"]]
    best_reg = f"=INDEX({K['reg_names']},MATCH(MAX({K['reg_net']}),{K['reg_net']},0))"
    rows_ += [
        ["Total Income", f"={K['inc_tot']}", "Total recorded income for the year"],
        ["Total Expenses", f"={K['exp_tot']}", "Total recorded expenses for the year"],
        ["Net Profit", f"={K['net_tot']}", "Income less expenses"],
        ["Profit Margin (%)", f"={K['mar_tot']}", "Net profit as a share of income"],
        ["Overall Grade", f"={K['grade_tot']}", "Margin graded against the bands"],
        ["Transaction Count", f"={K['txn_tot']}", "Number of registered transactions"],
        ["Average Monthly Income", f"=ROUND(AVERAGE({K['mon_inc']}),0)", "Average income per month"],
        ["Average Monthly Expenses", f"=ROUND(AVERAGE({K['mon_exp']}),0)", "Average expenses per month"],
        ["Best Revenue Month", f"=INDEX({K['mon_names']},MATCH(MAX({K['mon_inc']}),{K['mon_inc']},0))", "Month with highest income"],
        ["Best Profit Month", f"=INDEX({K['mon_names']},MATCH(MAX({K['mon_net']}),{K['mon_net']},0))", "Month with highest net profit"],
        ["Weakest Profit Month", f"=INDEX({K['mon_names']},MATCH(MIN({K['mon_net']}),{K['mon_net']},0))", "Month with lowest net profit"],
        ["Strongest Region", best_reg, "Region with the highest net profit"],
        ["Categories Over Budget", f'=COUNTIF({K["bud_status"]},"Over Budget")', "Out of the nine budgeted categories"],
        ["Highest Budget Utilisation (%)", f"=MAX({K['bud_util']})", "The category closest to or past its limit"],
        ["Collection Rate (%)", f"={K['collect']}", "Paid income as a share of all income"],
        ["Overdue and Pending Income", f"={K['exposure']}", "Money still to be collected"],
        ["Income and Expense Correlation", f"=ROUND(CORREL({K['mon_inc']},{K['mon_exp']}),3)", "Close to 1 means they rise together"],
        ["2027 Projected Net Profit", f"={K['fc_net']}", "From the forecast block"],
        ["Investment NPV", f"={K['npv']}", "Positive means the case beats the discount rate"],
        ["Investment IRR (%)", f"={K['irr']}", "Return of the investment case"],
        ["Self-Check", f"={K['checks_all']}", "ALL OK means the integrity checks passed"],
        ["DATA NOTE", "All figures are illustrative sample data, not actual accounts."],
    ]
    assert len(rows_) == DASH_HEIGHT, len(rows_)
    L.add("dashboard", rows_, c=DASH_COL, r=1, header_rows=(0, 2))

    # ---------------------------------------------------------------- Microsoft 365 extras (own band, far right)
    x = EXTRA_COL
    inc_t, exp_t = K["inc_tot"], K["exp_tot"]
    rows_ = [["MICROSOFT 365 FUNCTIONS | LET, LAMBDA, XLOOKUP and friends (shows #NAME? in apps without them)"],
             ["Function", "Result"],
             ["LET margin (%)", f"=LET(i,{inc_t},e,{exp_t},ROUND((i-e)/i*100,2))"],
             ["LAMBDA margin (%)", f"=LAMBDA(i,e,ROUND((i-e)/i*100,2))({inc_t},{exp_t})"],
             ["REDUCE with LAMBDA: total income", f"=REDUCE(0,{K['mon_inc']},LAMBDA(a,v,a+v))"],
             ["XLOOKUP owner of the category", f'=XLOOKUP({cat},{K["mst_cat"]},{K["mst_owner"]},"not found")'],
             ["XLOOKUP approximate grade", f'=XLOOKUP({K["mar_tot"]},{K["band_min"]},{K["band_grade"]},"D",-1)'],
             ["Best region by XMATCH", f"=INDEX({K['reg_names']},XMATCH(MAX({K['reg_net']}),{K['reg_net']}))"],
             ["TEXTJOIN of the regions", f'=TEXTJOIN(", ",TRUE,{K["reg_names"]})'],
             ["Months above average income", f'=COUNT(FILTER({K["mon_inc"]},{K["mon_inc"]}>AVERAGE({K["mon_inc"]})))']]
    L.add("extras", rows_, c=x, r=1)
    spill_col = x + 3
    L.add("spill_regions", [["UNIQUE regions"], [f"=UNIQUE({F})"]], c=spill_col, r=1, header_rows=(0,), stack=False)
    L.add("spill_categories", [["SORT(UNIQUE) categories"], [f"=SORT(UNIQUE({E}))"]], c=spill_col + 2, r=1, header_rows=(0,), stack=False)
    L.add("spill_running", [["SCAN running net"], [f"=SCAN(0,{K['mon_net']},LAMBDA(a,v,a+v))"]], c=spill_col + 4, r=1, header_rows=(0,), stack=False)
    L.add("spill_margin", [["MAP margin by month (%)"], [f"=MAP({K['mon_inc']},{K['mon_exp']},LAMBDA(i,e,ROUND((i-e)/i*100,1)))"]],
          c=spill_col + 6, r=1, header_rows=(0,), stack=False)
    L.add("spill_big", [["FILTER large income IDs"], [f"=FILTER({B},{G}>=200000,\"none\")"]], c=spill_col + 8, r=1, header_rows=(0,), stack=False)
    L.spill_cols = [spill_col + 2 * i for i in range(5)]
    return L


# ------------------------------------------------------------------------------------------ steps

def _goto(c: int, r: int) -> list[dict]:
    """Ctrl+Home, then arrow presses (a step repeats a key at most 500 times)."""
    s = [{"action": "hotkey", "keys": "ctrl+home"}]
    for key, n in (("right", c - 1), ("down", r - 1)):
        while n > 0:
            s.append({"action": "press", "keys": key, "times": min(n, 500)})
            n -= 500
    return s


def _bold(c: int, r: int, width: int) -> list[dict]:
    s = _goto(c, r)
    if width > 1:
        s.append({"action": "hotkey", "keys": "shift+right", "times": min(width - 1, 500)})
    s.append({"action": "hotkey", "keys": "ctrl+b"})
    return s


def build_steps(open_path: str, register_csv: str, rows: int = 1200, shot_path: str = "", save_every: int = 100) -> list[dict]:
    """The full list of DeskPilot screen steps. `save_every` presses Ctrl+S every that many register rows
    (0 = never); a Ctrl+S also follows each analysis block."""
    L = build_blocks(rows)
    steps: list[dict] = [{"action": "launch", "path": open_path}, {"action": "wait", "seconds": 10},
                         {"action": "note", "text": "Spreadsheet should be open with cell A1 selected"}]
    # register first (cursor starts at A1)
    steps.append({"action": "type_table", "path": register_csv, "save_every": save_every})
    steps += [{"action": "hotkey", "keys": "ctrl+s"}, {"action": "wait", "seconds": 3}]
    for b in L.blocks:
        steps.append({"action": "note", "text": f"Block: {b['name']}"})
        steps += _goto(b["col"], b["row"])
        steps.append({"action": "type_table", "rows": b["rows"]})
        if b["name"].startswith("spill_"):
            continue
        steps += [{"action": "hotkey", "keys": "ctrl+s"}, {"action": "wait", "seconds": 3}]
    # bold: register title + header, then every block's title / header rows
    steps += _bold(1, 1, 1) + _bold(1, 2, REG_COLS)
    for b in L.blocks:
        for hr in b["header_rows"]:
            w = len(b["rows"][hr]) if len(b["rows"][hr]) > 1 else 1
            steps += _bold(b["col"], b["row"] + hr, w)
    steps += [{"action": "hotkey", "keys": "ctrl+s"}, {"action": "wait", "seconds": 3}]
    steps += _goto(DASH_COL, 1) + [{"action": "wait", "seconds": 3}]
    if shot_path:
        steps.append({"action": "screenshot", "path": shot_path})
    return steps


def _table_rows(step: dict, rows: int) -> list[list]:
    """The rows a type_table step will type. When its CSV has not been written yet (the example list is built
    before the files are), the register is generated in memory instead: identical content."""
    if step.get("rows"):
        return step["rows"]
    from automation.excel_automation import read_csv
    if Path(step["path"]).is_file():
        return read_csv(step["path"])
    return [["TRANSACTION REGISTER | 2026"], REGISTER_HEADER] + make_transactions(rows)


def estimate_seconds(steps: list[dict], cfg: dict, rows: int = 1200) -> float:
    """Rough run time for the given pacing (cell/char/row pauses, key presses at 0.1 s, step pauses, waits)."""
    t = float(cfg.get("countdown_seconds", 5))
    ti, cd, rd, sd = (float(cfg.get(k, d)) for k, d in (("type_interval", 0.08), ("cell_delay", 0.35),
                                                         ("row_delay", 0.0), ("step_delay", 0.8)))
    for s in steps:
        a = s["action"]
        if a == "wait":
            t += s["seconds"]
        else:
            t += sd
        if a == "type":
            t += len(s["text"]) * ti
        elif a == "press":
            t += 0.1 * s.get("times", 1)
        elif a == "hotkey":
            t += 0.15 * s.get("times", 1)
        elif a == "type_table":
            table = _table_rows(s, rows)
            for row in table:
                for v in row:
                    t += cd + (len(str(v)) * ti if v not in (None, "") else 0)
                    t += 0.1                       # the Tab press
                t += rd + 0.1 * len(row) + 0.1     # Left(n-1) and Down
            if s.get("save_every"):
                t += 3 * (len(table) // s["save_every"])
    return t


def format_duration(seconds: float) -> str:
    h = seconds / 3600
    return f"about {h:.0f} hours" if h >= 3 else f"about {seconds / 60:.0f} minutes"
