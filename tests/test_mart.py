import csv

import duckdb
import pandas as pd
import pytest

from pipeline import aggregate, config, mart
from pipeline.compare_mart import compare, indexed


def write(root, name, header, rows):
    with (root / name).open("w", encoding="utf8", newline="") as stream:
        w = csv.writer(stream)
        w.writerow(header.split())
        w.writerows(rows)


@pytest.fixture
def sample(tmp_path):
    months = [
        "2025-12",
        "2026-01",
        "2026-02",
        "2026-03",
        "2026-04",
        "2026-05",
        "2026-06",
    ]
    write(
        tmp_path,
        "a_monthly.csv",
        "month is_partial is_anomaly incident_n",
        [(m, i == 6, i == 2, 777) for i, m in enumerate(months)],
    )
    write(
        tmp_path,
        "agg_categories.csv",
        "code name map_status incident_k",
        [(c, c, "pending", 777) for c in "XYZ"],
    )
    write(
        tmp_path,
        "a_records.csv",
        "incident_id month incident_kind real_harm disputed",
        [
            ("a", months[0], "incident", "true", True),
            ("b", months[1], "incident", "false", False),
            ("c", months[1], "incident", "true", False),
            ("d", months[2], "policy", "na", False),
            ("e", months[3], "incident", "false", False),
            ("f", months[5], "incident", "false", False),
        ],
    )
    write(
        tmp_path,
        "a_record_category.csv",
        "incident_id code",
        [("a", "X"), ("a", "Y"), ("b", "X"), ("d", "X")],
    )
    write(
        tmp_path,
        "b_by_attack_type.csv",
        "attack_type rows is_benign attack_success_rate",
        [("benign", 100, True, 0), ("x", 2, False, 0.5), ("y", 6, False, "")],
    )
    write(
        tmp_path,
        "category_bridge.csv",
        "side source_label target_code status version",
        [("B", "x", "X", "pending", "test")],
    )
    return tmp_path


def build(root):
    dest = root / "sample.duckdb"
    mart.build(root, root / "category_bridge.csv", dest, mode="synthetic")
    return dest


def metrics(root):
    with duckdb.connect(str(build(root)), read_only=True) as db:
        return {
            (m, s, k): v
            for m, s, k, v, _ in db.execute("SELECT * FROM v_reconcile").fetchall()
        }


def test_hand_calculated(sample):
    d = metrics(sample)
    assert d["incident_n", "", ""] == 5
    assert d["archive_n", "", ""] == 6
    assert d["harm_rate", "", ""] == 2 / 5
    assert d["harm_rate_excl_disputed", "", ""] == 1 / 4
    assert d["archive_harm_rate_applicable", "", ""] == 2 / 5
    assert d["category_share", "incident", "X"] == 2 / 5
    assert d["category_share", "archive", "X"] == 3 / 6
    assert d["category_share", "incident", "Z"] == 0
    assert d["b_share", "", "x"] == 0.25
    assert ("b_share", "", "benign") not in d
    assert d["b_attack_success_rate", "", "y"] is None
    assert [
        d["incident_mom_pct", "incident", m]
        for m in [
            "2025-12",
            "2026-01",
            "2026-02",
            "2026-03",
            "2026-04",
            "2026-05",
            "2026-06",
        ]
    ] == [None, 1, None, None, -1, None, None]
    with duckdb.connect(str(sample / "sample.duckdb")) as db:
        assert db.execute(
            "SELECT * FROM selected_incidents(['X','Y']) ORDER BY 1"
        ).fetchall() == [("a",), ("b",)]
        assert db.execute("SELECT * FROM selected_incidents(['Z'])").fetchall() == []
        assert (
            db.execute("""SELECT count(*) FROM selected_incidents(['X'])
                          JOIN selected_incidents(['Y']) USING(incident_id)""").fetchone()
            == (1,)
        )
    rec = pd.read_csv(sample / "a_records.csv", dtype={"real_harm": str})
    rec["date"] = pd.to_datetime(rec.month)
    rec["is_incident"] = rec.incident_kind.eq("incident")
    rec["real_harm_applicable"] = rec.real_harm.ne("na")
    for k, v in aggregate.kpis(rec).items():
        if (k, "", "") in d:
            assert v == d[k, "", ""] * (1 if k.endswith("_n") else 100)
    m = pd.read_csv(sample / "a_monthly.csv")
    m["neighbor_median"] = 0
    m["incident_n"] = m.month.map(rec[rec.is_incident].month.value_counts()).fillna(0)
    for row in aggregate.monthly(m):
        val = d["incident_mom_pct", "incident", row["month"]]
        assert row["incident_mom_pct"] == (None if val is None else val * 100)


def test_zero_and_rebuild(sample):
    d = metrics(sample)
    for name in ("a_monthly.csv", "agg_categories.csv"):
        path = sample / name
        path.write_text(path.read_text().replace("777", "555"))
    assert d == metrics(sample)
    p = sample / "a_records.csv"
    p.write_text(p.read_text().replace(",incident,", ",policy,"))
    d = metrics(sample)
    assert d["harm_rate", "", ""] is None
    assert d["category_share", "incident", "X"] is None


@pytest.mark.parametrize(
    "filename,old,new",
    [
        ("a_records", "b,", "a,"),
        ("a_records", "disputed", "missing"),
        ("a_records", "True", "maybe"),
        ("a_record_category", "b,X", "b,Q"),
        ("a_record_category", "a,Y", "a,X"),
        ("a_records", "2025-12", "2024-12"),
        ("b_by_attack_type", ",6,", ",6.5,"),
    ],
)
def test_atomic_failure(sample, filename, old, new):
    path = build(sample)
    previous = path.read_bytes()
    src = sample / (filename + ".csv")
    src.write_text(src.read_text().replace(old, new))
    with pytest.raises((ValueError, duckdb.Error)):
        build(sample)
    assert path.read_bytes() == previous


def test_non_benign(sample, monkeypatch):
    from pipeline.prepare import build_b_summary

    monkeypatch.setattr(config, "PROCESSED", sample)
    b = pd.DataFrame(
        {
            "scenario_id": range(9),
            "attack_type": ["benign"] + ["x"] * 2 + ["y"] * 6,
            "blocked_tool_calls": 0,
            "tool_call_count": 1,
            "unauthorized_action": 0,
            "scenario_template_id": 0,
            "attack_success": 0,
            "guardrail_blocked_any": 0,
        }
    )
    summary = build_b_summary(b, pd.Series("", index=b.index)).set_index("attack_type")
    assert summary.loc["x", "share_of_non_benign"] == 0.25
    assert pd.isna(summary.loc["benign", "share_of_non_benign"])


def test_threshold():
    rec = pd.DataFrame(
        {"incident_id": range(10), "is_incident": True, "real_harm": "true"}
    )
    bridge = pd.DataFrame(
        [(i, c) for c, n in [("X", 9), ("Y", 10)] for i in range(n)],
        columns=["incident_id", "code"],
    )
    tax = pd.DataFrame(
        {"code": ["X", "Y"], "name": ["X", "Y"], "taxonomy_count_raw": [9, 10]}
    )
    got = aggregate.categories(rec, bridge, tax, {})
    assert config.SMALL_N == 10
    assert [(r["incident_k"], r["small_n"]) for r in got] == [(10, False), (9, True)]


def test_comparison():
    def rate(n):
        return {"metric_id": "harm_rate", "scope": "", "key": "", "value": n}

    a = indexed([rate(40)], "percent")
    b = indexed([rate(0.4)], "fraction")
    assert not compare({"p": a, "s": b, "d": indexed([rate("40%")], "fraction")}, 0.05)
    with pytest.raises(ValueError):
        indexed([rate(0), rate(0)], "fraction")
    for bad in [[], [rate(40)], [rate(0.401)], [rate(None)]]:
        x = indexed(bad, "fraction")
        assert compare({"a": a, "x": x}, 0.05) and compare({"x": x, "a": a}, 0.05)
    assert compare(
        {
            "zero": indexed([rate(0)], "fraction"),
            "null": indexed([rate("")], "fraction"),
        },
        0.05,
    )
