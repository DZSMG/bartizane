"""Check a SQL candidate against explicitly supplied Python and DAX rows."""

import argparse
import csv
import json
import math
from itertools import combinations
from pathlib import Path

import duckdb

from . import config as C

COUNTS = {"archive_n", "incident_n", "monthly_n"}


def indexed(rows, unit):
    result = {}
    for row in rows:
        key = tuple((row[k] or "").strip() for k in ("metric_id", "scope", "key"))
        if key in result:
            raise ValueError(f"Duplicate key {key}")
        raw = row["value"]
        text = "" if raw is None else str(raw).strip().replace(",", "")
        count = key[0] in COUNTS
        pct = text.endswith("%")
        if pct and count:
            raise ValueError("Percentage supplied for count")
        number = float(text.removesuffix("%")) if text else None
        if number is not None:
            if not math.isfinite(number) or (count and not number.is_integer()):
                raise ValueError("Invalid numeric value")
            if not count:
                number = round(number if pct or unit == "percent" else number * 100, 1)
        result[key] = {
            "raw": raw,
            "unit": "count" if count else "percent" if pct else unit,
            "normalized": number,
        }
    return result


def compare(sources, tolerance):
    differences = []
    for (left, a), (right, b) in combinations(sources.items(), 2):
        for key in sorted(a.keys() | b.keys()):
            delta = None
            if key in a and key in b:
                x, y = a[key]["normalized"], b[key]["normalized"]
                if x == y:
                    continue
                if None not in (x, y):
                    delta = x - y
                    if key[0] not in COUNTS and abs(delta) <= tolerance + 1e-9:
                        continue
            differences.append(
                {"key": key, left: a.get(key), right: b.get(key), "delta": delta}
            )
    return differences


def audit(database, export, report, expected):
    with duckdb.connect(str(database), read_only=True) as db:
        query = db.execute("SELECT * FROM v_reconcile ORDER BY 1,2,3")
        names = [field[0] for field in query.description]
        rows = [dict(zip(names, r)) for r in query.fetchall()]
    with (
        expected.open(encoding="utf-8-sig", newline="") as python_rows,
        export.open(encoding="utf-8-sig", newline="") as stream,
    ):
        sources = {
            "python": indexed(csv.DictReader(python_rows), "percent"),
            "sql": indexed(rows, "fraction"),
            "dax": indexed(csv.DictReader(stream), "fraction"),
        }
    diffs = compare(sources, 0.05)
    counts = {name: len(data) for name, data in sources.items()}
    report.write_text(
        json.dumps(
            {"counts": counts, "sql": rows, "differences": diffs},
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf8",
    )
    print(counts, "differences", len(diffs))
    if diffs or any(n != 115 for n in counts.values()):
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--export", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--expected", type=Path, required=True)
    args = parser.parse_args()
    audit(C.PROCESSED / "bartizane.duckdb", args.export, args.report, args.expected)
