"""可重复运行的数据核查。

三类检查：
- BASE：操作手册第 1–6 步的基线断言。不符 → FAIL。
- ISSUE：《综合评估》D1–D12 已知数据缺陷。实测值与登记值一致 → ISSUE（已知、已处理）；
         不一致 → CHANGED（数据或口径变了，必须先更新文档再发布）。
- PROC：中间表修正是否生效（prepare.py 的处理结果）。不符 → FAIL。

输出 reports/checks.json 与 reports/data_issues.md。有 FAIL 或 CHANGED 时退出码为 1，CI 与 run_all 会中止。
"""
from __future__ import annotations

import json
import sys
from dataclasses import asdict, dataclass

import pandas as pd

from . import config as C
from . import prepare


@dataclass
class Check:
    id: str
    group: str
    desc: str
    expected: object
    actual: object
    status: str = ""
    handling: str = ""

    def __post_init__(self):
        if not self.status:
            ok = _eq(self.expected, self.actual)
            if self.group == "ISSUE":
                self.status = "ISSUE" if ok else "CHANGED"
            else:
                self.status = "PASS" if ok else "FAIL"


def _eq(a, b) -> bool:
    if a is None or b is None:
        return a is b
    if isinstance(a, float) or isinstance(b, float):
        return abs(float(a) - float(b)) < 1e-3
    return a == b


def _jsonable(v):
    if isinstance(v, dict):
        return {str(k): _jsonable(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_jsonable(x) for x in v]
    if hasattr(v, "item"):
        return v.item()
    return v


def run_checks(snapshot: prepare.Snapshot | None = None) -> list[Check]:
    s = snapshot or prepare.Snapshot()
    clean, full, rec, bridge = s.clean, s.full, s.records, s.bridge
    tax, months, b, mcp, issues = s.taxonomy, s.months, s.b, s.mcp, s.issues
    trends = pd.read_csv(C.A_MONTHLY)
    inc = rec[rec.is_incident]
    out: list[Check] = []
    add = out.append

    # ---------------- BASE：操作手册 1–6 ----------------
    add(Check("BASE-1a", "BASE", "A 清洗表行数 = 唯一 incident_id 数", (395, 395), (len(clean), clean.incident_id.nunique())))
    add(Check("BASE-1b", "BASE", "incident_kind 分组计数",
              {"incident": 162, "research": 91, "policy": 72, "vulnerability": 55, "report": 15},
              clean.incident_kind.value_counts().to_dict()))
    add(Check("BASE-1c", "BASE", "full 与 clean 的 ID 顺序一致", True, bool((full.id == clean.incident_id).all())))
    add(Check("BASE-2a", "BASE", "real_harm_confirmed 为真：全档案 / 事件", (141, 129),
              (int(clean.real_harm_confirmed.sum()), int(inc.real_harm.eq("true").sum()))))
    add(Check("BASE-2b", "BASE", "事件确认危害标记率 129/162", 0.7963, round(float(inc.real_harm.eq("true").mean()), 4) if len(inc) else None))
    tr = trends.set_index("month")["total_incidents"]
    mm = months.set_index("month")["archive_n"].reindex(tr.index)
    add(Check("BASE-2c", "BASE", "monthly_incident_trends.total_incidents 与明细逐月复算一致（不一致月数）", 0,
              int((tr != mm).sum())))
    add(Check("BASE-3", "BASE", "明细日期范围", ("2024-12-01", C.SNAPSHOT_DATE),
              (rec.date.min().strftime("%Y-%m-%d"), rec.date.max().strftime("%Y-%m-%d"))))
    add(Check("BASE-4a", "BASE", "多标签档案数", 113, int((rec.n_codes > 1).sum())))
    add(Check("BASE-4b", "BASE", "桥表去重后 ID 数回到 395", 395, int(bridge.incident_id.nunique())))
    add(Check("BASE-4c", "BASE", "桥表代码全部在 taxonomy 字典内", True, bool(bridge.code.isin(tax.code).all())))
    add(Check("BASE-5a", "BASE", "B 库 scenario_id 唯一数 / 模板数", (50000, 500),
              (b.scenario_id.nunique(), b.scenario_template_id.nunique())))
    add(Check("BASE-5b", "BASE", "B 库非良性行数", 35041, int((b.attack_type != "benign").sum())))
    add(Check("BASE-5c", "BASE", "B 库 record_source / label_verification_notes 唯一值", (1, 1),
              (b.record_source.nunique(), b.label_verification_notes.nunique())))
    # Publish the consistency result only. Keep the underlying C rows out of reports.
    valid_mcp = len(mcp) == mcp.incident_id.nunique() == 15 and mcp.cve_reference.isna().all()
    add(Check("BASE-6", "BASE", "C 库 MCP 表范围与字段完整性符合基线", True, bool(valid_mcp)))

    # ---------------- ISSUE：已知缺陷 D1–D12 ----------------
    add(Check("D1", "ISSUE", "taxonomy.incident_count 合计（仅单标签）", 282, int(tax.taxonomy_count_raw.sum()),
              handling="[COMPUTED] 该列逐项等于单标签记录数（113 条多标签未计入）。只作代码字典；计数一律从桥表重算。"))
    add(Check("D1b", "ISSUE", "taxonomy.incident_count 与单标签记录数逐项相等", True,
              bool((tax.taxonomy_count_raw == tax.single_label_count).all()),
              handling="解释了 282 + 113 = 395。"))
    add(Check("D2", "ISSUE", "clean.ai_involvement 取值（Kaggle 说明书称 autonomous/tool_use/...，与数据不符）",
              {"confirmed": 386, "disputed": 5, "not-applicable": 2, "unverified": 2},
              clean.ai_involvement.value_counts().to_dict(),
              handling="[KNOWN] 上游 SCHEMA.md 定义为\"主要来源是否确认 AI 参与\"，数据取值与之一致，说明书错。保留列名；不作 AI 参与度分析。"))
    add(Check("D3", "ISSUE", "confidence_level 来源质量分级", {"a": 339, "b": 51, "d": 3, "c": 2},
              clean.confidence_level.value_counts().to_dict(),
              handling="[KNOWN] 释义已核实（上游 taxonomy/confidence.md）：来源质量，A 一手 / B 研究机构或主流媒体 / C 仅二手 / D 事实或归因有争议，D 不等于假。本项目不用于过滤。"))
    add(Check("D3b", "ISSUE", "confidence_level 与 full.confidence 大小写一一对应", True,
              bool((clean.confidence_level.str.upper() == full.confidence).all())))
    disp_harm = int((inc.disputed & inc.real_harm.eq("true")).sum())
    add(Check("D4", "ISSUE", "争议且标记确认危害的事件数", 9, disp_harm,
              handling="首屏同时报告剔除争议记录后的危害率。"))
    nd = inc[~inc.disputed]
    add(Check("D4b", "ISSUE", "剔除争议后事件危害率（分子, 分母）", (120, 153),
              (int(nd.real_harm.eq("true").sum()), len(nd))))
    sub = rec.ai_involvement.eq("disputed") | rec.confidence_code.eq("D")
    add(Check("D4c", "ISSUE", "三种争议信号：full.disputed / ai_involvement=disputed / 置信 D 条数，及前者是否覆盖后两者",
              (15, 5, 3, True),
              (int(rec.disputed.sum()), int(rec.ai_involvement.eq("disputed").sum()), int(rec.confidence_code.eq("D").sum()),
               bool((~sub | rec.disputed).all())),
              handling="敏感性口径用最宽的 full.disputed（15 条，覆盖另两种信号）。"))
    add(Check("D5", "ISSUE", "clean 中 False 但 full 为空（不适用）的记录数", 87,
              int(((~clean.real_harm_confirmed) & full.real_harm.isna()).sum()),
              handling="real_harm 改为 true/false/na 三值；全档案口径分母只含适用记录。"))
    an = months[months.is_anomaly].month.tolist()
    add(Check("D6", "ISSUE", "按规则（> 邻近中位数 × %.1f）判定的异常月份" % C.ANOMALY_RATIO, ["2026-09"], an,
              handling="趋势图标注异常，环比剔除该月；正文不把该月解读为攻击激增。"))
    add(Check("D7", "ISSUE", "多网址档案 / 不同首链数（全档案、事件）", (231, 338, 139),
              (int(clean.primary_source_url.str.contains(r";https?://").sum()),
               rec.primary_source_url.nunique(), inc.primary_source_url.nunique()),
              handling="按首个网址统计同首链档案数。多个网址可能转述同一事件。"))
    add(Check("D8", "ISSUE", "date_precision 分布", {"day": 342, "month": 47, "part": 6},
              full.date_precision.value_counts().to_dict(),
              handling="月度计数按起始日期归属，方法页注明。"))
    yes = b.unauthorized_action.astype(str).str.lower().eq("yes").astype(int)
    add(Check("D10", "ISSUE", "B 库 attack_success 与 unauthorized_action 逐行相同", True, bool((yes == b.attack_success).all()),
              handling="[COMPUTED] 两字段冗余，只用 attack_success。"))
    nb = b[b.attack_type != "benign"].groupby("attack_type").attack_success.mean()
    add(Check("D11", "ISSUE", "B 库非良性各类场景成功标签率极差（百分点，1 位小数）", 1.3, round((nb.max() - nb.min()) * 100, 1),
              handling="仅描述合成标签的分布。生成机制与实际防御效果未知。"))
    add(Check("D12", "ISSUE", "调用数据异常（每行记录首个原因）",
              {"blocked_exceeds_total": 1418}, issues[issues.ne("")].value_counts().to_dict(),
              handling="拦截次数超过总调用数。仅从场景等权与调用加权拦截比中排除，保留场景构成与成功标签。"))
    add(Check("PROC-4", "PROC", "有效场景数、调用总数、拦截总数", (48582, 354168, 58799),
              (int(issues.eq("").sum()), int(pd.to_numeric(b.loc[issues.eq(""), "tool_call_count"]).sum()),
               int(pd.to_numeric(b.loc[issues.eq(""), "blocked_tool_calls"]).sum()))))

    # ---------------- PROC：处理是否生效 ----------------
    add(Check("PROC-1", "PROC", "桥表按代码重算的计数合计 = 桥表行数（多标签可超过 395）",
              int(len(bridge)), int(tax.multilabel_count.sum())))
    add(Check("PROC-2", "PROC", "处理后 real_harm 三值计数", {"false": 167, "true": 141, "na": 87},
              rec.real_harm.value_counts().to_dict()))
    add(Check("PROC-3", "PROC", "未完整月份已标记", sorted(C.PARTIAL_MONTHS),
              months[months.is_partial].month.tolist()))
    return out


def write_reports(checks: list[Check]) -> None:
    C.REPORTS.mkdir(parents=True, exist_ok=True)
    data = [{k: _jsonable(v) for k, v in asdict(c).items()} for c in checks]
    (C.REPORTS / "checks.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    lines = [
        "# 数据核查报告",
        "",
        "由 `python -m pipeline.checks` 生成，勿手改。状态：PASS 通过；FAIL 基线不符；"
        "ISSUE 已知缺陷且实测值与登记一致；CHANGED 已知缺陷的实测值变了，须先更新文档。",
        "",
        "| ID | 状态 | 检查 | 期望 | 实测 | 处理 |",
        "|---|---|---|---|---|---|",
    ]
    for c in data:
        cell = lambda v: str(v).replace("|", "\\|")
        lines.append(f"| {c['id']} | {c['status']} | {cell(c['desc'])} | {cell(c['expected'])} | {cell(c['actual'])} | {cell(c['handling'])} |")
    (C.REPORTS / "data_issues.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def summarize(checks: list[Check]) -> dict:
    s = {}
    for c in checks:
        s[c.status] = s.get(c.status, 0) + 1
    return s


def main(checks: list[Check] | None = None) -> int:
    if checks is None:
        checks = run_checks()
    write_reports(checks)
    s = summarize(checks)
    for c in checks:
        if c.status in {"FAIL", "CHANGED"}:
            print(f"[{c.status}] {c.id} {c.desc}\n  期望 {c.expected}\n  实测 {c.actual}")
    print("核查汇总:", s)
    return 1 if s.get("FAIL") or s.get("CHANGED") else 0


if __name__ == "__main__":
    sys.exit(main())
