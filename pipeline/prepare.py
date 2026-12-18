"""读取三库原始文件，修正已知字段问题，输出分析用中间表到 data/processed/。

修正项（编号对应《综合评估》D1–D9）：
- D1 taxonomy_attack_types.incident_count 只统计单标签记录，不作计数来源；计数从桥表重算。
- D2 clean.ai_involvement 取值（confirmed/unverified/disputed/not-applicable）与上游 SCHEMA.md 一致：
  含义是"主要来源是否确认有 AI 参与"。Kaggle About.txt 的 autonomous/tool_use/... 描述是错的。保留原列名，不作"AI 参与度"使用。
- D3 confidence_level a/b/c/d = 来源质量分级（上游 taxonomy/confidence.md）：A 一手来源，B 研究机构或主流媒体，
  C 仅二手转述，D 事实或归因有争议。映射回 full 表 A/B/C/D；本项目不用于过滤。
- D5 real_harm 改为三值：true / false / na（不适用），不再把不适用压成 False。
- D6 月度异常与未完整月份打标记。
- D8 保留 date_end、date_precision。

Power BI 按 powerbi/import.md 读取指定中间表与独立映射，不直接连接原始数据。
"""
from __future__ import annotations

import pandas as pd

from . import config as C


def _split_codes(s: pd.Series) -> pd.Series:
    return s.fillna("").str.split(";").apply(lambda xs: [x.strip() for x in xs if x.strip()])


def load_a() -> tuple[pd.DataFrame, pd.DataFrame]:
    clean = pd.read_csv(C.A_CLEAN)
    full = pd.read_csv(C.A_FULL)
    return clean, full


def build_a_records(clean: pd.DataFrame, full: pd.DataFrame) -> pd.DataFrame:
    f = full[["id", "date_end", "date_precision", "real_harm", "disputed", "confidence", "type"]].rename(
        columns={"id": "incident_id", "confidence": "confidence_code", "type": "type_full"}
    )
    df = clean.merge(f, on="incident_id", how="left", validate="one_to_one")

    # D5：三值危害标记。full.real_harm 为空 = 不适用
    def tri(v):
        if pd.isna(v):
            return "na"
        return "true" if str(v).strip().lower() in {"true", "1", "yes"} else "false"

    df["real_harm"] = df["real_harm"].map(tri)
    df["real_harm_applicable"] = df["real_harm"] != "na"

    # The archive sometimes serializes multiple URLs in the primary field.
    df["primary_source_url"] = df.primary_source_url.str.split(r";(?=https?://)", regex=True).str[0]
    df = df.rename(columns={"confidence_level": "confidence_raw"})

    df["date"] = pd.to_datetime(df["date"])
    df["month"] = df["date"].dt.strftime("%Y-%m")
    df["codes"] = _split_codes(df["attack_type_code"])
    df["n_codes"] = df["codes"].str.len()
    df["primary_code"] = df["codes"].str[0]
    df["is_incident"] = df["incident_kind"].eq("incident")

    keep = [
        "incident_id", "date", "date_end", "date_precision", "year", "month", "title",
        "attack_type_code", "primary_code", "n_codes", "incident_kind", "is_incident",
        "severity", "confidence_raw", "confidence_code", "real_harm", "real_harm_applicable",
        "real_harm_confirmed", "disputed", "ai_involvement", "region", "is_landmark_event",
        "source_count", "primary_source_url", "summary", "codes",
    ]
    return df[keep]


def build_bridge(rec: pd.DataFrame) -> pd.DataFrame:
    """档案 ID × 攻击代码，唯一。"""
    br = rec[["incident_id", "codes"]].explode("codes").rename(columns={"codes": "code"})
    return br.dropna().drop_duplicates().reset_index(drop=True)


def build_taxonomy(rec: pd.DataFrame, bridge: pd.DataFrame) -> pd.DataFrame:
    tax = pd.read_csv(C.A_TAXONOMY).rename(
        columns={"type_code": "code", "type_name": "name", "incident_count": "taxonomy_count_raw"}
    )
    single = rec[rec.n_codes == 1].groupby("primary_code").size().rename("single_label_count")
    primary = rec.groupby("primary_code").size().rename("primary_count")
    multi = bridge.groupby("code")["incident_id"].nunique().rename("multilabel_count")
    inc_ids = set(rec.loc[rec.is_incident, "incident_id"])
    multi_inc = (
        bridge[bridge.incident_id.isin(inc_ids)].groupby("code")["incident_id"].nunique().rename("multilabel_incident_count")
    )
    out = tax.set_index("code").join([single, primary, multi, multi_inc]).fillna(0)
    for c in ["single_label_count", "primary_count", "multilabel_count", "multilabel_incident_count"]:
        out[c] = out[c].astype(int)
    return out.reset_index()


def flag_months(rec: pd.DataFrame) -> pd.DataFrame:
    """月度计数 + 异常/未完整标记。规则写在 config，避免手工挑月份。"""
    months = pd.period_range(rec["date"].min(), rec["date"].max(), freq="M").strftime("%Y-%m")
    g = rec.groupby("month")
    m = pd.DataFrame(index=months)
    m["archive_n"] = g.size()
    m["incident_n"] = rec[rec.is_incident].groupby("month").size()
    m["incident_harm_n"] = rec[rec.is_incident & rec.real_harm.eq("true")].groupby("month").size()
    m = m.fillna(0).astype(int)
    m["is_partial"] = m.index.isin(C.PARTIAL_MONTHS)

    w = C.ANOMALY_WINDOW
    base = []
    vals = m["archive_n"].tolist()
    for i in range(len(vals)):
        nb = vals[max(0, i - w):i] + vals[i + 1:i + 1 + w]
        base.append(float(pd.Series(nb).median()) if nb else float("nan"))
    m["neighbor_median"] = base
    m["is_anomaly"] = (m["archive_n"] > C.ANOMALY_RATIO * m["neighbor_median"]) & ~m["is_partial"]
    m.index.name = "month"
    return m.reset_index()


def call_issues(b: pd.DataFrame) -> pd.Series:
    """First failed constraint per scenario. Ratios in the input have four decimals."""
    fields = ["tool_call_count", "blocked_tool_calls", "unblocked_tool_calls", "blocked_call_ratio"]
    total, blocked, remaining, ratio = (pd.to_numeric(b[k], errors="coerce") for k in fields)
    reasons = pd.Series("", index=b.index, dtype=str)
    for reason, invalid in [
        ("invalid_total", ~(total.gt(0) & total.mod(1).eq(0))),
        ("invalid_blocked", ~(blocked.ge(0) & blocked.mod(1).eq(0))),
        ("blocked_exceeds_total", blocked > total),
        ("inconsistent_remaining", remaining.ne(total - blocked)),
        ("inconsistent_ratio", ~ratio.between(0, 1) | (ratio - blocked / total).abs().gt(0.000050001)),
    ]:
        reasons.loc[reasons.eq("") & invalid.fillna(True)] = reason
    return reasons


def build_b_summary(b: pd.DataFrame, issues: pd.Series) -> pd.DataFrame:
    valid = issues.eq("")
    excluded = b.loc[~valid, ["scenario_id", "attack_type"]].assign(reason=issues[~valid])
    excluded.to_csv(C.PROCESSED / "b_call_exclusions.csv", index=False, encoding="utf-8-sig")
    calls = b.loc[valid, ["attack_type", "blocked_tool_calls", "tool_call_count"]].copy()
    for field in ("blocked_tool_calls", "tool_call_count"):
        calls[field] = pd.to_numeric(calls[field])
    calls["ratio"] = calls.blocked_tool_calls / calls.tool_call_count
    valid_groups = calls.groupby("attack_type")
    unauth = b.unauthorized_action.astype(str).str.lower().isin({"yes", "1", "true"})
    g = b.groupby("attack_type")
    out = pd.DataFrame({
        "rows": g.size(),
        "templates": g["scenario_template_id"].nunique(),
        "attack_success_rate": g["attack_success"].mean(),
        "guardrail_blocked_any_rate": g["guardrail_blocked_any"].mean(),
        "blocked_call_ratio_mean": valid_groups["ratio"].mean(),
        "unauthorized_action_rate": unauth.groupby(b.attack_type).mean(),
    })
    out["valid_rows"] = valid_groups.size().reindex(out.index, fill_value=0)
    out["excluded_rows"] = out.rows - out.valid_rows
    for source, dest in [("tool_call_count", "valid_calls"), ("blocked_tool_calls", "valid_blocked")]:
        out[dest] = valid_groups[source].sum().reindex(out.index, fill_value=0)
    out["blocked_call_ratio_weighted"] = out.valid_blocked / out.valid_calls.where(out.valid_calls.gt(0))
    out["ratio_sum"] = valid_groups.ratio.sum().reindex(out.index, fill_value=0)
    out["is_benign"] = out.index == "benign"
    nb = out.loc[~out.is_benign, "rows"].sum()
    out["share_of_non_benign"] = out["rows"].where(~out.is_benign) / nb
    out.index.name = "attack_type"
    return out.reset_index()


class Snapshot:
    """One in-memory input set for checks and aggregation; no writes before checks pass."""
    def __init__(self):
        self.clean, self.full = load_a()
        self.records = build_a_records(self.clean, self.full)
        self.bridge = build_bridge(self.records)
        self.taxonomy = build_taxonomy(self.records, self.bridge)
        self.months = flag_months(self.records)
        self.b = pd.read_csv(C.B_FILE)
        self.issues = call_issues(self.b)
        self.mcp = pd.read_csv(C.C_MCP)


def run(snapshot: Snapshot | None = None) -> dict[str, pd.DataFrame]:
    s = snapshot or Snapshot()
    C.PROCESSED.mkdir(parents=True, exist_ok=True)
    tables = {
        "a_records": s.records,
        "a_record_category": s.bridge,
        "a_taxonomy": s.taxonomy,
        "a_monthly": s.months,
        "b_by_attack_type": build_b_summary(s.b, s.issues),
        "c_mcp_by_year_risk": s.mcp.groupby(["year", "risk_level"]).size().rename("n").reset_index(),
    }
    for name, df in tables.items():
        out = df.copy()
        if "codes" in out:
            out["codes"] = out["codes"].str.join(";")
        out.to_csv(C.PROCESSED / f"{name}.csv", index=False, encoding="utf-8-sig")
    return tables


if __name__ == "__main__":
    t = run()
    for k, v in t.items():
        print(f"{k}: {v.shape}")
