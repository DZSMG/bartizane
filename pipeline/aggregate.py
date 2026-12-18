"""从中间表生成公开聚合 JSON（site/data/）与 Quarto 变量（site/_variables.yml）。

公开边界：A 展示署名后的指定事件字段，B 仅汇总，C 只列来源说明。
"""
from __future__ import annotations

import json
from datetime import datetime, timezone

import pandas as pd

from . import config as C
from . import checks as chk
from . import prepare
from .metrics import METRICS


def _pct(n, d):
    return None if not d else round(100 * n / d, 1)


def _dump(name: str, obj) -> None:
    C.SITE_DATA.mkdir(parents=True, exist_ok=True)
    (C.SITE_DATA / f"{name}.json").write_text(
        json.dumps(obj, ensure_ascii=False, separators=(",", ":"), default=_default), encoding="utf-8"
    )


def _default(o):
    if hasattr(o, "item"):
        return o.item()
    if isinstance(o, pd.Timestamp):
        return o.strftime("%Y-%m-%d")
    raise TypeError(type(o))


def kpis(rec: pd.DataFrame) -> dict:
    inc = rec[rec.is_incident]
    nd = inc[~inc.disputed]
    app = rec[rec.real_harm_applicable]
    harm = int(inc.real_harm.eq("true").sum())
    harm_nd = int(nd.real_harm.eq("true").sum())
    return {
        "archive_n": len(rec),
        "incident_n": len(inc),
        "incident_harm_n": harm,
        "harm_rate": _pct(harm, len(inc)),
        "disputed_incident_n": int(inc.disputed.sum()),
        "harm_rate_excl_disputed": _pct(harm_nd, len(nd)),
        "harm_n_excl_disputed": harm_nd,
        "incident_n_excl_disputed": len(nd),
        "archive_harm_n": int(rec.real_harm.eq("true").sum()),
        "archive_applicable_n": len(app),
        "archive_harm_rate_applicable": _pct(int(app.real_harm.eq("true").sum()), len(app)),
        "date_min": rec.date.min().strftime("%Y-%m-%d"),
        "date_max": rec.date.max().strftime("%Y-%m-%d"),
    }


def monthly(m: pd.DataFrame) -> list[dict]:
    rows = m.to_dict("records")
    prev = None
    for r in rows:
        r["neighbor_median"] = float(r["neighbor_median"])
        ok = not (r["is_partial"] or r["is_anomaly"])
        # 环比只比较相邻且都正常的月份；前月为 0 时未定义
        if ok and prev is not None and prev["ok"] and prev["incident_n"] > 0:
            r["incident_mom_pct"] = _pct(r["incident_n"] - prev["incident_n"], prev["incident_n"])
        else:
            r["incident_mom_pct"] = None
        prev = {"ok": ok, "incident_n": r["incident_n"]}
    return rows


def mapping_status() -> tuple[pd.DataFrame, dict]:
    mp = pd.read_csv(C.MAPPING)
    rank = {"comparable": 0, "pending": 1, "out_of_scope": 2}
    a_status: dict[str, str] = {}
    for _, r in mp.iterrows():
        code = r.target_code if r.side == "B" else r.source_label
        if pd.isna(code):
            continue
        cur = a_status.get(code)
        if cur is None or rank[r.status] < rank[cur]:
            a_status[code] = r.status
    return mp, a_status


def categories(rec, bridge, tax, a_status) -> list[dict]:
    inc_ids = set(rec.loc[rec.is_incident, "incident_id"])
    harm_ids = set(rec.loc[rec.is_incident & rec.real_harm.eq("true"), "incident_id"])
    n_inc, n_all = len(inc_ids), len(rec)
    out = []
    for _, t in tax.iterrows():
        ids = set(bridge.loc[bridge.code == t.code, "incident_id"])
        k_inc = len(ids & inc_ids)
        out.append({
            "code": t.code, "name": t["name"],
            "incident_k": k_inc, "incident_share": _pct(k_inc, n_inc),
            "incident_harm_k": len(ids & harm_ids),
            "archive_k": len(ids), "archive_share": _pct(len(ids), n_all),
            "small_n": k_inc < C.SMALL_N,
            "taxonomy_count_raw": int(t.taxonomy_count_raw),
            "map_status": a_status.get(t.code, "out_of_scope"),
        })
    return sorted(out, key=lambda r: -r["incident_k"])


def composition(cats, b_sum, mp, a_status) -> dict:
    comparable = sorted([c for c, s in a_status.items() if s == "comparable"])
    pending = sorted([c for c, s in a_status.items() if s == "pending"])
    k_of = {c["code"]: c["incident_k"] for c in cats}
    # 门槛只计事件 n ≥ SMALL_N 的可比类别：n 太小的点放进散点图没有意义
    effective = [c for c in comparable if k_of.get(c, 0) >= C.SMALL_N]
    # 乐观情景：所有"待核"都判为可比。用于提示决策是否处在临界点，不参与模式判定
    optimistic = sorted(set(comparable) | set(pending))
    optimistic_eff = [c for c in optimistic if k_of.get(c, 0) >= C.SMALL_N]
    mode = "composition"
    bm = mp[mp.side == "B"].set_index("source_label")
    b_rows = []
    for _, r in b_sum[~b_sum.is_benign].sort_values("rows", ascending=False).iterrows():
        m = bm.loc[r.attack_type] if r.attack_type in bm.index else None
        b_rows.append({
            "attack_type": r.attack_type, "rows": int(r.rows), "templates": int(r.templates),
            "share": round(100 * r.share_of_non_benign, 1),
            "target_code": None if m is None else m.target_code,
            "map_status": "out_of_scope" if m is None else m.status,
            "rationale": None if m is None else m.rationale,
        })
    # 只对"可比"类别给出两侧并列数，供文字说明；composition 模式下不画象限
    pairs = []
    for code in comparable:
        a = next(c for c in cats if c["code"] == code)
        b_types = [r for r in b_rows if r["target_code"] == code and r["map_status"] == "comparable"]
        pairs.append({
            "code": code, "a_share": a["incident_share"], "a_k": a["incident_k"],
            "b_share": _pct(sum(r["rows"] for r in b_types), sum(r["rows"] for r in b_rows)),
            "b_types": [r["attack_type"] for r in b_types],
        })
    return {
        "mode": mode, "threshold": C.GAP_PAGE_MIN_COMPARABLE,
        "comparable_codes": comparable, "pending_codes": pending,
        "comparable_count": len(comparable),
        "effective_codes": effective, "effective_count": len(effective), "small_n": C.SMALL_N,
        "optimistic_codes": optimistic, "optimistic_count": len(optimistic),
        "optimistic_effective_count": len(optimistic_eff),
        "a_side": [{k: c[k] for k in ("code", "name", "incident_share", "incident_k", "map_status", "small_n")} for c in cats],
        "b_side": b_rows, "pairs": pairs,
        "mapping_version": str(mp.version.iloc[0]),
    }


def b_behavior(b_sum) -> list[dict]:
    cols = ["attack_type", "rows", "templates", "attack_success_rate", "guardrail_blocked_any_rate",
            "blocked_call_ratio_mean", "blocked_call_ratio_weighted", "valid_rows", "excluded_rows",
            "valid_calls", "valid_blocked", "is_benign"]
    out = []
    for r in b_sum[cols].to_dict("records"):
        for k in ("attack_success_rate", "guardrail_blocked_any_rate"):
            r[k] = round(100 * r[k], 1)
        for k in ("blocked_call_ratio_mean", "blocked_call_ratio_weighted"):
            r[k] = None if pd.isna(r[k]) else round(100 * r[k], 2)
        out.append(r)
    return sorted(out, key=lambda r: -r["attack_success_rate"])


def cases(rec, clean) -> list[dict]:
    inc = rec[rec.is_incident].copy()
    same_src = rec.groupby("primary_source_url").incident_id.transform("size")
    inc["same_source_n"] = same_src.loc[inc.index]
    inc["summary"] = inc.summary.fillna("").str.replace(r"\*\*|__", "", regex=True).str.slice(0, 280)
    cols = ["incident_id", "date", "title", "codes", "severity", "real_harm", "disputed",
            "is_landmark_event", "primary_source_url", "same_source_n", "summary", "month"]
    inc = inc[cols].sort_values("date", ascending=False)
    inc["date"] = inc.date.dt.strftime("%Y-%m-%d")
    raw = clean.set_index("incident_id")
    inc["sources"] = inc.incident_id.map(raw.primary_source_url.str.split(r";(?=https?://)", regex=True))
    # Preserve upstream codes and disputed flags; editorial review is a separate field.
    inc["review_flag"] = inc.incident_id.map({
        "2025-11-25-mixpanel-tong-bao-di-san": "credential_label_unsupported"
    }).fillna("")
    records = inc.to_dict("records")
    reviewed = json.loads((C.MAPPING.parent/"citations.json").read_text(encoding="utf8"))
    by_id = {r["incident_id"]:r for r in records}
    if len(reviewed) != 6 or len({x["id"] for x in reviewed}) != 6:
        raise ValueError("Expected six distinct approved citations")
    for x in reviewed:
        row = by_id[x["id"]]
        if x["url"] not in row["sources"] or not row["date"].startswith(x["date"]):
            raise ValueError("Review source/date changed for "+x["id"])
        row["citation"] = x
    return records


def dashboard(rec, cats) -> dict:
    """看板专用聚合：上游事件口径、事件类别共现矩阵、CRED 构成。"""
    kinds = ["incident", "vulnerability"]
    up = rec[rec.incident_kind.isin(kinds)]
    up_harm = int(up.real_harm.eq("true").sum())
    inc = rec[rec.is_incident]
    codes = [c["code"] for c in cats]
    sets = inc.codes.map(set)
    matrix = [[int(sum(a in s and b in s for s in sets)) for b in codes] for a in codes]
    cred = sets[sets.map(lambda s: "CRED" in s)]
    return {
        "upstream": {"kinds": kinds, "n": len(up), "harm": up_harm, "rate": _pct(up_harm, len(up))},
        "codes": codes, "cooccurrence": matrix,
        "cred_mix": {"k": len(cred), "with_supply": int(cred.map(lambda s: "SUPPLY" in s).sum()),
                     "only": int(cred.map(len).eq(1).sum())},
    }


def sensitivity(rec, months, comp):
    inc = rec[rec.is_incident]
    unusual = inc.month.isin(months.loc[months.is_anomaly, "month"])
    cohorts = {"all": inc, "undisputed": inc[~inc.disputed],
               "normal_months": inc[~unusual], "both": inc[~unusual & ~inc.disputed]}
    results = []
    for key, group in cohorts.items():
        tags = group[["incident_id", "codes"]].explode("codes").drop_duplicates()
        counts = tags.groupby("codes").size().sort_values(ascending=False, kind="stable")
        ranked = counts[counts >= comp["small_n"]]
        harm = int(group.real_harm.eq("true").sum())
        results.append({"scope": key, "n": len(group), "harm": harm, "rate": _pct(harm, len(group)),
                        "counts": counts.to_dict(), "top": list(ranked.head(3).index),
                        "eligible": sorted(set(ranked.index) & set(comp["comparable_codes"]))})
    pd.concat([g[["incident_id"]].assign(scope=k) for k, g in cohorts.items()]).to_csv(
        C.PROCESSED / "sensitivity_ids.csv", index=False, encoding="utf-8-sig")
    return results


def write_variables(k: dict, comp: dict, months: list[dict], cats: list[dict], beh: list[dict],
                    checks_summary: dict, built: str, dash: dict) -> None:
    anomaly = next((m for m in months if m["is_anomaly"]), None)
    top = cats[0]
    nb = [r for r in beh if not r["is_benign"]]
    v = {
        "top_cat_code": top["code"], "top_cat_name": top["name"], "top_cat_share": top["incident_share"],
        "b_success_min": min(r["attack_success_rate"] for r in nb),
        "b_success_max": max(r["attack_success_rate"] for r in nb),
        "b_success_range": round(max(r["attack_success_rate"] for r in nb) - min(r["attack_success_rate"] for r in nb), 1),
        "b_types_n": len(nb),
        **{f"kpi_{key}": val for key, val in k.items()},
        "harm_rate_delta": round(k["harm_rate"] - k["harm_rate_excl_disputed"], 1),
        "comparable_count": comp["comparable_count"],
        "comparable_codes": "、".join(comp["comparable_codes"]),
        "effective_count": comp["effective_count"],
        "effective_codes": "、".join(comp["effective_codes"]),
        "optimistic_count": comp["optimistic_count"],
        "optimistic_effective_count": comp["optimistic_effective_count"],
        "small_n": comp["small_n"],
        "gap_threshold": comp["threshold"],
        "comp_mode_label": "测试覆盖缺口" if comp["mode"] == "gap" else "测试集构成与事件类型对照",
        "anomaly_month": anomaly["month"] if anomaly else "无",
        "anomaly_n": anomaly["archive_n"] if anomaly else 0,
        "anomaly_ratio": round(anomaly["archive_n"] / anomaly["neighbor_median"], 1) if anomaly else 0,
        "anomaly_share": _pct(anomaly["archive_n"], k["archive_n"]) if anomaly else 0,
        "snapshot_date": C.SNAPSHOT_DATE,
        "build_time": built,
        "checks_pass": checks_summary.get("PASS", 0),
        "checks_issue": checks_summary.get("ISSUE", 0),
        "a_attribution": C.A_ATTRIBUTION,
        "upstream_n": dash["upstream"]["n"],
        "upstream_harm_n": dash["upstream"]["harm"],
        "upstream_harm_rate": dash["upstream"]["rate"],
        "cred_with_supply": dash["cred_mix"]["with_supply"],
        "cred_only": dash["cred_mix"]["only"],
    }
    lines = ["# 由 pipeline/aggregate.py 生成，勿手改"]
    for key, val in v.items():
        lines.append(f"{key}: {json.dumps(val, ensure_ascii=False)}")
    C.SITE_VARS.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _md_table(df: pd.DataFrame) -> str:
    cell = lambda v: "" if (not isinstance(v, (list, dict)) and pd.isna(v)) else str(v).replace("|", "\\|").replace("\n", " ")
    head = "| " + " | ".join(df.columns) + " |\n|" + "---|" * len(df.columns) + "\n"
    return head + "\n".join("| " + " | ".join(cell(v) for v in r) + " |" for r in df.itertuples(index=False)) + "\n"


def write_includes(mp: pd.DataFrame) -> None:
    """方法页用的静态表格，Quarto 用 {{< include >}} 引入，不依赖 JS。"""
    inc = C.SITE / "_includes"
    inc.mkdir(exist_ok=True)
    m = pd.DataFrame(METRICS)[["name", "unit", "numerator", "denominator", "filter", "notes"]]
    m.columns = ["指标", "单位", "分子", "分母", "范围", "说明"]
    (inc / "metrics_table.md").write_text(_md_table(m), encoding="utf-8")
    status_zh = {"comparable": "可比", "pending": "待核", "out_of_scope": "超范围"}
    mm = mp.assign(status=mp.status.map(status_zh))[["side", "source_label", "target_code", "status", "rationale", "reviewed_on", "version"]]
    mm.columns = ["来源", "原始标签", "目标代码", "状态", "理由", "审定日期", "版本"]
    (inc / "mapping_table.md").write_text(_md_table(mm), encoding="utf-8")
    ck = json.loads((C.REPORTS / "checks.json").read_text(encoding="utf-8"))
    ck = pd.DataFrame(ck)
    ck = ck[ck.group == "ISSUE"][["id", "desc", "actual", "handling"]]
    ck.columns = ["编号", "问题", "实测", "处理"]
    (inc / "issues_table.md").write_text(_md_table(ck), encoding="utf-8")


def run(snapshot=None, results=None) -> None:
    snapshot = snapshot or prepare.Snapshot()
    cs = chk.summarize(results if results is not None else chk.run_checks(snapshot))
    t = prepare.run(snapshot)
    rec, bridge, tax, m, b_sum = t["a_records"], t["a_record_category"], t["a_taxonomy"], t["a_monthly"], t["b_by_attack_type"]
    mp, a_status = mapping_status()
    built = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    k = kpis(rec)
    mo = monthly(m)
    cats = categories(rec, bridge, tax, a_status)
    comp = composition(cats, b_sum, mp, a_status)
    samples = sensitivity(rec, m, comp)
    _dump("sensitivity", samples)
    totals = b_sum[["rows", "valid_rows", "excluded_rows", "valid_calls", "valid_blocked"]].sum().to_dict()
    totals["blocked_call_ratio_mean"] = round(100 * b_sum.ratio_sum.sum() / totals["valid_rows"], 2) if totals["valid_rows"] else None
    totals["blocked_call_ratio_weighted"] = round(100 * totals["valid_blocked"] / totals["valid_calls"], 2) if totals["valid_calls"] else None
    _dump("call_quality", totals)

    _dump("kpis", k)
    _dump("monthly", mo)
    _dump("categories", cats)
    _dump("composition", comp)
    beh = b_behavior(b_sum)
    _dump("b_behavior", beh)
    _dump("cases", cases(rec, snapshot.clean))
    dash = dashboard(rec, cats)
    _dump("dashboard", dash)
    _dump("metrics", METRICS)
    _dump("meta", {
        "built": built, "snapshot_date": C.SNAPSHOT_DATE, "checks": cs,
        "sources": [
            {"id": "A", "attribution": C.A_ATTRIBUTION, "url": C.A_URL, "repo": C.A_REPO,
             "license": "CC BY 4.0", "license_url": C.LICENSE_URL, "published": "逐条事件字段（摘要截断至 280 字符）"},
            {"id": "B", "attribution": "AgentShield (Kaggle)", "url": C.B_URL,
             "license": "未核实", "published": "仅按 attack_type 聚合"},
            {"id": "C", "attribution": "AI Agent Cybersecurity Dataset 2026 (Kaggle)", "url": C.C_URL,
             "license": "未核实", "published": "当前版本未发布"},
        ],
    })
    write_variables(k, comp, mo, cats, beh, cs, built, dash)
    write_includes(mp)
    # 模型从 agg_categories 取维度字段。agg_monthly 供复核，月份维度读取 a_monthly。
    pd.DataFrame(cats).to_csv(C.PROCESSED / "agg_categories.csv", index=False, encoding="utf-8-sig")
    pd.DataFrame(mo).to_csv(C.PROCESSED / "agg_monthly.csv", index=False, encoding="utf-8-sig")
    print("KPI:", k)
    print("composition mode:", comp["mode"], "comparable:", comp["comparable_codes"])


if __name__ == "__main__":
    run()
