"""Build a local analysis mart from typed inputs. Never read report answers."""

import argparse
import csv
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory

import duckdb

from . import config as C

SQL = C.ROOT / "sql"
SOURCES = {
    "dim_month": "a_monthly.csv",
    "dim_category": "agg_categories.csv",
    "fact_record": "a_records.csv",
    "bridge_record_category": "a_record_category.csv",
    "fact_b_type": "b_by_attack_type.csv",
    "map_category": "category_bridge.csv",
}
MAPPING_SHA = "85001394a0d0acba3b46313bf86a6ee732497ce45de028b04116b90728fe3b28"


def load_table(db, table, path):
    fields = db.execute(f"DESCRIBE {table}").fetchall()
    values = []
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        names = reader.fieldnames or []
        if len(set(names)) != len(names) or not {f[0] for f in fields} <= set(names):
            raise ValueError(f"Bad columns in {path.name}")
        for row in reader:
            if None in row or None in row.values():
                raise ValueError(f"Malformed row in {path.name}")
            record = []
            for key, kind, *_ in fields:
                value = row[key].strip()
                if kind == "BOOLEAN" and value.lower() not in ("true", "false"):
                    raise ValueError(f"Invalid boolean: {key}")
                if kind == "BIGINT" and not value.isdecimal():
                    raise ValueError(f"Invalid integer: {key}")
                record.append(value or None)
            values.append(record)
    if not values:
        raise ValueError(f"Empty table: {table}")
    db.executemany(
        f"INSERT INTO {table} VALUES ({','.join('?' for _ in fields)})", values
    )
    return len(values)


def build(processed, mapping, destination, *, mode):
    if mode not in ("snapshot", "synthetic") or destination.suffix != ".duckdb":
        raise ValueError("Select snapshot or synthetic and a .duckdb destination")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=destination.parent) as tmp:
        candidate = Path(tmp) / "candidate.duckdb"
        with duckdb.connect(str(candidate)) as db:
            db.execute("BEGIN")
            db.execute((SQL / "schema.sql").read_text(encoding="utf8"))
            sizes = {}
            for table, filename in SOURCES.items():
                source = mapping if table == "map_category" else processed / filename
                sizes[table] = load_table(db, table, source)
            months, span = db.execute("""
                SELECT count(*), date_diff('month', min(m), max(m))+1
                FROM (SELECT strptime(month, '%Y-%m') m FROM dim_month)
            """).fetchone()
            if months != span:
                raise ValueError("Incomplete month dimension")
            if mode == "snapshot":
                digest = hashlib.sha256(
                    mapping.read_bytes().replace(b"\r\n", b"\n")
                ).hexdigest()
                if digest != MAPPING_SHA:
                    raise ValueError("Mapping differs from reviewed version")
                if list(sizes.values()) != [23, 12, 395, 511, 9, 15]:
                    raise ValueError(f"Unexpected snapshot shape: {sizes}")
                counts = db.execute("""
                    SELECT (SELECT count(*) FROM fact_record WHERE incident_kind='incident'),
                           sum("rows"), sum("rows") FILTER (NOT is_benign) FROM fact_b_type
                """).fetchone()
                if counts != (162, 50000, 35041):
                    raise ValueError("Unexpected population")
            db.execute((SQL / "views.sql").read_text(encoding="utf8"))
            if mode == "snapshot":
                verify_keys(db)
            db.execute("COMMIT")
        candidate.replace(destination)
    return sizes


def verify_keys(db):
    counts = dict(
        db.execute("SELECT metric_id,count(*) FROM v_reconcile GROUP BY 1").fetchall()
    )
    expected = dict.fromkeys(
        [
            "archive_n",
            "incident_n",
            "harm_rate",
            "harm_rate_excl_disputed",
            "archive_harm_rate_applicable",
        ],
        1,
    )
    expected.update(
        category_share=24,
        b_share=8,
        b_attack_success_rate=9,
        monthly_n=46,
        incident_mom_pct=23,
    )
    unique = db.execute(
        'SELECT DISTINCT metric_id,scope,"key" FROM v_reconcile'
    ).fetchall()
    if counts != expected or len(unique) != 115:
        raise ValueError(f"Invalid reconciliation keys: {counts}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", required=True, action="store_true")
    args = parser.parse_args()
    print(
        build(C.PROCESSED, C.MAPPING, C.PROCESSED / "bartizane.duckdb", mode="snapshot")
    )
