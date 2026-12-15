"""'Financial Report 2026 PRO': the 1,200-row on-screen example.

Three layers of proof, none of which needs a real spreadsheet app on screen:
  1. the data and layout (counts, uniqueness, ASCII only, no overlapping cells, cursor moves that land where
     they claim), simulated with the exact cursor rules _type_table uses;
  2. the autocomplete hazard (Excel-family apps finish a typed word from the same column; a value that is a
     strict prefix of another would be silently 'completed' by the Tab that follows it);
  3. the formulas themselves: the finished sheet is recalculated by a real LibreOffice, and every formula
     must evaluate (except the Microsoft 365-only band) and agree with independently computed totals."""
import datetime
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from automation.excel_automation import read_csv
from models.task import Task
from ui import examples
from ui import financial_report_pro as pro


def simulate(steps, csv_dir=None):
    """Replays the cursor rules: Ctrl+Home -> A1, arrows move, type_table writes rows going Tab-right then
    Left(n-1)+Down. Returns {(col,row): value}; asserts no cell is written twice."""
    col, row, grid = 1, 1, {}
    for s in steps:
        a = s["action"]
        if a in ("launch", "wait", "note", "screenshot"):
            continue
        if a == "hotkey":
            if s["keys"] == "ctrl+home":
                col, row = 1, 1
            else:
                assert s["keys"] in ("ctrl+s", "ctrl+b", "shift+right"), s
        elif a == "press":
            n = s.get("times", 1)
            col += {"right": n, "left": -n}.get(s["keys"], 0)
            row += {"down": n, "up": -n}.get(s["keys"], 0)
            assert col >= 1 and row >= 1
        elif a == "type_table":
            for line in (s.get("rows") or read_csv(s["path"])):
                for c, v in enumerate(line):
                    if v not in (None, ""):
                        assert (col + c, row) not in grid, f"cell {pro.col(col + c)}{row} written twice"
                        grid[(col + c, row)] = v
                row += 1
        else:
            raise AssertionError(f"unhandled action in simulator: {a}")
    return grid


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    d = tmp_path_factory.mktemp("pro")
    csvp = pro.write_register_csv(d / "reg.csv", 1200)
    steps = pro.build_steps(str(d / "x.xlsx"), str(csvp), 1200, save_every=100)
    return steps, simulate(steps), pro.build_layout if False else pro.build_blocks(1200), csvp


def test_register_data_shape_and_uniqueness():
    tx = pro.make_transactions(1200)
    assert len(tx) == 1200
    assert all(sum(1 for r in tx if r[9] == m) == 100 for m in pro.MONTHS)       # 100 rows every month
    assert len({r[1] for r in tx}) == 1200                                        # unique IDs
    amounts = [r[6] or r[7] for r in tx]
    assert len(set(amounts)) == 1200                                              # unique amounts: no ties in top-N
    assert all((r[3] == "Income") == (r[6] > 0 and r[7] == 0) for r in tx)
    assert all((r[3] == "Expense") == (r[7] > 0 and r[6] == 0) for r in tx)
    assert [r[0] for r in tx] == sorted(r[0] for r in tx)                         # chronological
    assert tx[0][8] == "=G3-H3" and tx[-1][8] == "=G1202-H1202"
    assert make_twice_equal()


def make_twice_equal():
    return pro.make_transactions(1200) == pro.make_transactions(1200)             # deterministic


def test_rows_must_be_a_multiple_of_twelve():
    with pytest.raises(ValueError):
        pro.make_transactions(1000)


def test_everything_typed_is_plain_ascii(built):
    steps, grid, _, csvp = built
    for v in grid.values():
        assert str(v).isascii(), v          # the typing backend only supports ASCII
    for s in steps:
        assert (s.get("text", "") + s.get("path", "")).isascii()


def test_register_lands_at_a1_and_blocks_where_the_layout_says(built):
    _, grid, L, _ = built
    assert grid[(1, 1)] == "TRANSACTION REGISTER | 2026" and grid[(1, 2)] == "Date"
    assert grid[(12, 2)] == "Status" and grid[(9, 1202)] == "=G1202-H1202" and (1, 1203) not in grid
    for b in L.blocks:
        for i, row in enumerate(b["rows"]):
            for j, v in enumerate(row):
                if v not in (None, ""):
                    assert grid[(b["col"] + j, b["row"] + i)] == v
    names = [b["name"] for b in L.blocks]
    assert names[:3] == ["parameters", "monthly", "checks"] and "dashboard" in names


def test_analysis_blocks_never_touch_the_register_or_each_other(built):
    _, grid, L, _ = built
    assert all(c >= pro.BLOCK_COL for (c, r) in grid if r > 1202 or c > pro.REG_COLS)
    assert not [k for k in grid if k[0] == pro.BLOCK_COL - 1]                       # column M stays a clean gap


def test_spill_formulas_have_free_space_below_them(built):
    _, grid, L, _ = built
    for c in L.spill_cols:
        col_cells = sorted(r for (cc, r) in grid if cc == c)
        assert col_cells == [1, 2], (pro.col(c), col_cells)       # title + the one spilling formula, nothing under


def test_no_value_is_a_strict_prefix_of_another_in_the_same_column(built):
    """Excel-family autocomplete: typing 'Sum' above a cell that already holds 'Sum of squares' would be
    completed by the Tab that follows. Every typed constant text in a column must be prefix-free."""
    _, grid, _, _ = built
    by_col: dict[int, set[str]] = {}
    for (c, r), v in grid.items():
        if isinstance(v, str) and not v.startswith("="):
            try:
                float(v)
                continue
            except ValueError:
                by_col.setdefault(c, set()).add(v.lower())
    for c, vals in by_col.items():
        ordered = sorted(vals)
        for a, b in zip(ordered, ordered[1:]):
            assert not (b.startswith(a) and a != b), f"column {pro.col(c)}: '{a}' is a prefix of '{b}'"


def test_every_formula_reference_is_inside_the_sheet_layout(built):
    _, grid, _, _ = built
    for (c, r), v in grid.items():
        if isinstance(v, str) and v.startswith("="):
            assert v.count("(") == v.count(")"), v
            assert v.count('"') % 2 == 0, v
            for m in re.finditer(r"\$?([A-Z]{1,2})\$?(\d+)", re.sub(r'"[^"]*"', "", v)):
                assert int(m.group(2)) <= 1202 + 1, f"{pro.col(c)}{r}: {v}"


def test_all_navigation_restarts_from_ctrl_home_and_stays_in_step_limits(built):
    steps, _, _, _ = built
    assert len(steps) < 2000
    assert all(s.get("times", 1) <= 500 for s in steps)
    # nothing moves the cursor between a block's table and the next goto except ctrl+home first
    prev_table = False
    for s in steps:
        if prev_table and s["action"] == "press":
            pytest.fail("a cursor move right after a table without Ctrl+Home first")
        prev_table = s["action"] == "type_table"


def test_example_validates_and_is_honest_about_its_length():
    for rows in (60, 1200):
        e = examples.financial_report_pro_example(rows)
        t = Task(name=e["name"], type="screen", config=e["config"], timeout_seconds=e["timeout"])
        cfg = t.typed_config()
        assert cfg.type_variation > 0 and cfg.row_delay > 0
        assert e["title"].startswith("[On screen]") and "Financial Report 2026" in e["title"]
    full = examples.financial_report_pro_example(1200)
    assert full["timeout"] > 6 * 3600                  # a many-hours task must not be killed after 24 h or 1 h
    steps = full["config"]["steps"]
    est = pro.estimate_seconds(steps, full["config"])
    assert est > 6 * 3600 and full["timeout"] >= est


def test_example_files_are_created_fresh(tmp_path, monkeypatch):
    monkeypatch.setenv("DESKPILOT_HOME", str(tmp_path))
    xlsx, csvp = examples.financial_report_pro_files(1200)
    assert xlsx.exists() and len(csvp.read_text().splitlines()) == 1202
    xlsx.write_bytes(b"old result")
    xlsx2, _ = examples.financial_report_pro_files(1200)
    assert xlsx2 == xlsx and xlsx.read_bytes() != b"old result"       # a re-run never starts on the old result


# --------------------------------------------------------------------- real formulas, real recalculation
XL_PREFIX = ["RANK.EQ", "VAR.S", "VAR.P", "STDEV.S", "STDEV.P", "PERCENTILE.INC", "QUARTILE.INC", "PERCENTRANK.INC",
             "CONFIDENCE.NORM", "CONFIDENCE.T", "COVARIANCE.S", "T.TEST", "F.TEST", "NORM.DIST", "NORM.INV", "MAXIFS",
             "MINIFS", "IFS", "XMATCH", "XLOOKUP", "TEXTJOIN", "FILTER", "LET", "LAMBDA", "UNIQUE", "SORT", "SCAN",
             "MAP", "REDUCE"]
_XL = re.compile(r"(?<![A-Za-z_.])(" + "|".join(re.escape(x) for x in XL_PREFIX) + r")\(")


def recalc_with_libreoffice(rows: int, tmp: Path) -> tuple[dict, dict]:
    """Writes the simulated sheet as a real .xlsx (typed values like an app would store them), has LibreOffice
    recalculate it, and returns (typed grid, recalculated values)."""
    import openpyxl
    csvp = pro.write_register_csv(tmp / "reg.csv", rows)
    grid = simulate(pro.build_steps("x.xlsx", str(csvp), rows, save_every=0))
    wb = openpyxl.Workbook()
    ws = wb.active
    for (c, r), v in grid.items():
        if c == 1 and r >= 3 and isinstance(v, str) and re.fullmatch(r"\d{4}-\d\d-\d\d", v):
            v = datetime.datetime.strptime(v, "%Y-%m-%d")           # an app turns typed ISO dates into dates
        elif isinstance(v, str) and v.startswith("="):
            v = _XL.sub(lambda m: "_xlfn." + m.group(1) + "(", v)    # how xlsx stores post-2007 functions
        ws.cell(row=r, column=c, value=v)
    src = tmp / "in.xlsx"
    wb.save(src)
    out = tmp / "out"
    out.mkdir()
    subprocess.run(["soffice", "--headless", "--convert-to", "xlsx", "--outdir", str(out), str(src)],
                   check=True, capture_output=True, timeout=600)
    w2 = openpyxl.load_workbook(out / "in.xlsx", data_only=True).active
    return grid, {k: w2.cell(row=k[1], column=k[0]).value for k in grid}


needs_lo = pytest.mark.skipif(shutil.which("soffice") is None, reason="LibreOffice not installed")


@needs_lo
@pytest.mark.parametrize("rows", [1200, 60])
def test_every_formula_evaluates_in_a_real_spreadsheet_and_matches_python(tmp_path, rows):
    grid, vals = recalc_with_libreoffice(rows, tmp_path)
    bad = []
    for k, v in grid.items():
        if isinstance(v, str) and v.startswith("=") and k[0] < pro.EXTRA_COL:          # 365-only band is exempt
            got = vals[k]
            if got is None or (isinstance(got, str) and (got.startswith("#") or got.startswith("Err:"))):
                bad.append((pro.col(k[0]) + str(k[1]), got, v[:80]))
    assert not bad, bad[:10]

    tx = pro.make_transactions(rows)
    inc, exp = sum(r[6] for r in tx), sum(r[7] for r in tx)
    L = pro.build_blocks(rows)
    dash = next(b for b in L.blocks if b["name"] == "dashboard")
    d = {row[0]: vals.get((dash["col"] + 1, dash["row"] + i)) for i, row in enumerate(dash["rows"]) if len(row) > 1}
    assert d["Total Income"] == inc and d["Total Expenses"] == exp and d["Net Profit"] == inc - exp
    assert d["Transaction Count"] == rows
    assert d["Self-Check"] == "ALL OK"                      # the workbook's own 10 integrity checks
    assert d["Profit Margin (%)"] == round((inc - exp) / inc * 100, 2)
    assert d["Investment NPV"] is not None and d["Overall Grade"] in "ABCD"
    by_region = {}
    for r in tx:
        by_region[r[5]] = by_region.get(r[5], 0) + r[6] - r[7]
    assert d["Strongest Region"] == max(by_region, key=by_region.get)
    # the lookups answer what an independent calculation says
    look = next(b for b in L.blocks if b["name"] == "lookups")
    owner = vals[(look["col"] + 1, look["row"] + 2)]
    assert owner == "Brian"                                  # Software's owner in the category master
    mid = tx[rows // 2 - 1]                                  # the finder defaults to the middle transaction
    fin = next(b for b in L.blocks if b["name"] == "finder")
    assert vals[(fin["col"] + 1, fin["row"] + 3)] == mid[2]                  # Description via two-way INDEX/MATCH
    assert vals[(fin["col"] + 1, fin["row"] + 6)] == mid[5]                  # Region
    crit = next(b for b in L.blocks if b["name"] == "criteria")
    assert [vals[(crit["col"] + j, crit["row"] + 2)] for j in range(3)] == ["Software", "Nairobi", "Expense"]
