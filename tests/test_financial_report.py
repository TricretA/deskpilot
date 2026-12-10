"""Verifies the on-screen 'Financial Report 2026' example: every formula reference must land on the
cell it actually claims to reference. Simulated with the exact same cursor rules _type_table uses
(Tab -> right, Left(n-1)+Down at the end of a row, Ctrl+Home resets to A1, press right/left/down move
the cursor) so a real mistake in the generated layout would fail here before ever reaching a screen."""
import pytest

from models.task import Task
from ui import examples


def _col_letter(n: int) -> str:
    s = ""
    while n:
        n, rem = divmod(n - 1, 26)
        s = chr(65 + rem) + s
    return s


def _letters_to_col(s: str) -> int:
    n = 0
    for ch in s:
        n = n * 26 + (ord(ch) - 64)
    return n


def simulate(steps: list[dict]) -> dict[tuple[int, int], object]:
    col, row = 1, 1
    grid: dict[tuple[int, int], object] = {}
    for s in steps:
        a = s["action"]
        if a in ("launch", "wait", "note", "screenshot"):
            continue
        if a == "hotkey":
            assert s["keys"] == "ctrl+home"
            col, row = 1, 1
        elif a == "press":
            n = s.get("times", 1)
            col += {"right": n, "left": -n}.get(s["keys"], 0)
            row += {"down": n, "up": -n}.get(s["keys"], 0)
        elif a == "type_table":
            for line in s["rows"]:
                for c, v in enumerate(line):
                    if v not in (None, ""):
                        grid[(col + c, row)] = v
                row += 1
        else:
            raise AssertionError(f"unhandled action in simulator: {a}")
    return grid


def get(grid, ref: str):
    letters = "".join(ch for ch in ref if ch.isalpha())
    number = int("".join(ch for ch in ref if ch.isdigit()))
    return grid.get((_letters_to_col(letters), number))


@pytest.fixture(scope="module")
def steps():
    e = next(x for x in examples.build_examples()["screen"] if "Financial Report" in x["title"])
    return e["config"]["steps"], e


def test_example_validates_as_a_real_task(steps):
    _, e = steps
    Task(name=e["name"], type="screen", config=e["config"])  # raises on anything invalid


def test_every_formula_reference_lands_on_the_cell_it_claims_to(steps):
    s, _ = steps
    grid = simulate(s)
    # Transactions block
    assert get(grid, "A1") == "TRANSACTION REGISTER | 2026"
    assert get(grid, "H2") == "Month"
    assert get(grid, "H50") == "December"          # last of 48 data rows (header occupies rows 1-2)
    assert get(grid, "F50") == 4800 and get(grid, "E50") == 0
    assert get(grid, "G50") == "=E50-F50"
    # Monthly Analysis block (column J), referencing the Month-name column H by text, not by date
    assert get(grid, "J1") == "MONTHLY FINANCIAL ANALYSIS | 2026"
    assert get(grid, "J3") == "January"
    assert get(grid, "K3") == "=SUMIF($H$3:$H$50,J3,$E$3:$E$50)"
    assert get(grid, "J15") == "ANNUAL TOTAL" and get(grid, "K15") == "=SUM(K3:K14)"
    # Budget vs Actual block (column T), referencing Transactions' Category (D) / Expense (F) columns
    assert get(grid, "T1") == "BUDGET VS ACTUAL | 2026"
    assert get(grid, "V3") == "=SUMIF($D$3:$D$50,T3,$F$3:$F$50)"
    assert get(grid, "T9") == "TOTAL"
    # Forecast block (column A, rows 53+), referencing the Monthly Analysis totals and its own rows
    assert get(grid, "A53") == "FINANCIAL FORECAST | 2027"
    assert get(grid, "B56") == 0.10 and get(grid, "B58") == "=K15" and get(grid, "B59") == "=L15"
    assert get(grid, "B60") == "=B58*(1+B56)" and get(grid, "B61") == "=B59*(1+B57)"
    assert get(grid, "B62") == "=B60-B61" and get(grid, "B63") == "=IFERROR(B62/B60,0)"
    # Dashboard block (column J, rows 18+), referencing the Monthly Analysis totals
    assert get(grid, "J18") == "FINANCIAL REPORT 2026"
    assert get(grid, "J21") == "Total Income" and get(grid, "K21") == "=K15"
    assert get(grid, "K23") == "=M15"   # Net Profit
    assert get(grid, "K27") == "=AVERAGE(K3:K14)"
    assert get(grid, "J31") == "DATA NOTE"


def test_no_two_written_cells_collide(steps):
    s, _ = steps
    grid = simulate(s)
    cells, seen = [], set()
    col, row = 1, 1
    for st in s:
        if st["action"] == "hotkey":
            col, row = 1, 1
        elif st["action"] == "press":
            n = st.get("times", 1)
            col += {"right": n, "left": -n}.get(st["keys"], 0)
            row += {"down": n, "up": -n}.get(st["keys"], 0)
        elif st["action"] == "type_table":
            for line in st["rows"]:
                for c in range(len(line)):
                    ref = (col + c, row)
                    assert ref not in seen, f"cell {ref} written twice"
                    seen.add(ref)
                row += 1
    assert len(seen) == len(grid)  # every logged write was a distinct cell


def test_transactions_cover_all_twelve_months_with_no_gaps(steps):
    s, _ = steps
    grid = simulate(s)
    months = {grid[(8, r)] for r in range(3, 51)}
    assert len(months) == 12  # column H holds the month name for every data row
