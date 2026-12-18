"""CI 用：只检查 site/data/ 的公开 JSON，不需要原始数据。

- 文件齐全、可解析
- 总体积不超过上限
- 不含 B、C 库逐行字段（许可未核实）
- KPI 内部一致：分子 ≤ 分母，比率可由分子分母复算
- 固定构成对照模式，复核门槛参数与类别数
"""
from __future__ import annotations

import json
import sys
from collections import Counter

from . import config as C

REQUIRED = ["kpis", "monthly", "categories", "composition", "b_behavior", "cases", "metrics", "meta", "sensitivity", "call_quality", "dashboard"]
FORBIDDEN_KEYS = {"scenario_id", "scenario_template_id", "execution_trace_path", "mcp_server", "technique", "real_world_ref"}


def _walk_keys(o):
    if isinstance(o, dict):
        for k, v in o.items():
            yield k
            yield from _walk_keys(v)
    elif isinstance(o, list):
        for v in o:
            yield from _walk_keys(v)


def main() -> int:
    errs = []
    data = {}
    total = 0
    # The public build must reject unreviewed files, including hidden data.
    for p in C.SITE_DATA.glob("*.json"):
        try:
            raw = p.read_bytes()
            total += len(raw)
            data[p.stem] = json.loads(raw)
        except (ValueError, OSError) as exc:
            errs.append(f"无法读取 {p.name}: {exc}")
    errs.extend(f"缺少 {name}.json" for name in REQUIRED if name not in data)
    unexpected = {p.name for p in C.SITE_DATA.iterdir()} - {f"{key}.json" for key in REQUIRED}
    if unexpected:
        errs.append(f"公开数据目录含未审文件 {sorted(unexpected)}")
    checks = json.loads((C.REPORTS / "checks.json").read_bytes())
    scope = [r for r in checks if r["id"] == "BASE-6"]
    if (len(scope) != 1 or scope[0].get("expected") is not True or scope[0].get("actual") is not True
            or scope[0].get("status") != "PASS" or scope[0].get("handling") != ""
            or set(scope[0]) != {"id", "group", "desc", "actual", "expected", "status", "handling"}):
        errs.append("C 库只允许通过状态，不发布核查数值")
    ids = [r["id"] for r in checks]
    if not ids or not all(ids) or len(ids) != len(set(ids)):
        errs.append("核查记录为空、缺少编号或编号重复")
    counts = Counter(r["status"] for r in checks)
    bad = [r["id"] for r in checks if r["status"] not in {"PASS", "ISSUE"}]
    if bad or dict(counts) != data.get("meta", {}).get("checks"):
        errs.append(f"状态异常或核查汇总不匹配 {bad} {dict(counts)}")
    if total > C.SITE_DATA_MAX_BYTES:
        errs.append(f"site/data 总量 {total} 字节超过 {C.SITE_DATA_MAX_BYTES}")
    if not C.SITE_VARS.exists():
        errs.append("缺少 site/_variables.yml，先运行 pipeline.run_all")

    for name, obj in data.items():
        bad = FORBIDDEN_KEYS & set(_walk_keys(obj))
        if bad:
            errs.append(f"{name}.json 含禁止公开的逐行字段 {sorted(bad)}")

    sources = data.get("meta", {}).get("sources", [])
    if ([r.get("id") for r in sources] != ["A", "B", "C"]
            or any(set(r) != {"id", "attribution", "url", "license", "published"} for r in sources[1:])):
        errs.append("B、C 来源仅允许核准的元数据")
    totals = {"rows", "valid_rows", "excluded_rows", "valid_calls", "valid_blocked",
              "blocked_call_ratio_mean", "blocked_call_ratio_weighted"}
    grouped = totals | {"attack_type", "templates", "attack_success_rate", "guardrail_blocked_any_rate", "is_benign"}
    fields = {"attack_type", "rows", "templates", "share", "target_code", "map_status", "rationale"}
    if (set(data.get("call_quality", {})) != totals
            or any(set(r) != grouped for r in data.get("b_behavior", []))
            or any(set(r) != fields for r in data.get("composition", {}).get("b_side", []))):
        errs.append("B 库仅允许核准的汇总字段")
    k = data.get("kpis")
    if k:
        if not k["incident_harm_n"] <= k["incident_n"] <= k["archive_n"]:
            errs.append("KPI 分子分母顺序不成立")
        if abs(k["harm_rate"] - round(100 * k["incident_harm_n"] / k["incident_n"], 1)) > 0.05:
            errs.append("harm_rate 无法由分子分母复算")
        if abs(k["harm_rate_excl_disputed"] - round(100 * k["harm_n_excl_disputed"] / k["incident_n_excl_disputed"], 1)) > 0.05:
            errs.append("harm_rate_excl_disputed 无法由分子分母复算")
    comp = data.get("composition")
    if comp:
        if comp.get("mapping_version") != "v1":
            errs.append("公开映射版本与审定版 v1 不符")
        if comp["mode"] != "composition":
            errs.append("当前版本只允许构成对照。达到门槛只触发复审")
        if comp["threshold"] != C.GAP_PAGE_MIN_COMPARABLE or comp["small_n"] != C.SMALL_N:
            errs.append("构成对照门槛与配置不一致")
        for field in ("comparable", "effective", "optimistic"):
            codes = comp[f"{field}_codes"]
            if len(codes) != len(set(codes)) or comp[f"{field}_count"] != len(codes):
                errs.append(f"构成对照类别数或唯一性错误 {field}")
    cases = data.get("cases")
    if cases is not None:
        refs = json.loads((C.MAPPING.parent/"citations.json").read_text(encoding="utf8"))
        actual = {r["incident_id"]:r.get("citation") for r in cases if r.get("citation")}
        if len(actual) != 6 or actual != {r["id"]:r for r in refs}:
            errs.append("六例中英文审定引用不一致")
        if any(r["citation"]["url"] not in r["sources"] for r in cases if r.get("citation")):
            errs.append("主引不在原始出处列表内")
    if k and cases is not None and len(cases) != k["incident_n"]:
        errs.append(f"cases 条数 {len(cases)} ≠ incident_n {k['incident_n']}")

    if not errs:
        abnormal = {r["month"] for r in data["monthly"] if r["is_anomaly"]}
        if len({r["incident_id"] for r in cases}) != len(cases):
            errs.append("重复事件 ID")
        expected = []
        for key in ("all", "undisputed", "normal_months", "both"):
            rows = [r for r in cases if not (key in ("undisputed", "both") and r["disputed"])
                    and not (key in ("normal_months", "both") and r["month"] in abnormal)]
            counts = Counter(c for r in rows for c in set(r["codes"]))
            ranked = sorted((c for c in counts if counts[c] >= comp["small_n"]), key=lambda c: (-counts[c], c))
            harm = sum(r["real_harm"] == "true" for r in rows)
            expected.append(dict(scope=key, n=len(rows), harm=harm, counts=dict(counts),
                                 rate=round(100 * harm / len(rows), 1) if rows else None,
                                 top=ranked[:3], eligible=sorted(set(ranked) & set(comp["comparable_codes"]))))
        if expected != data["sensitivity"] or expected[0]["eligible"] != sorted(comp["effective_codes"]):
            errs.append("四组样本与案例或映射不一致")
        dash = data["dashboard"]
        up = dash["upstream"]
        if not (k["incident_n"] <= up["n"] <= k["archive_n"] and up["harm"] <= up["n"]
                and up["rate"] == round(100 * up["harm"] / up["n"], 1)):
            errs.append("上游口径分子分母或比率错误")
        codes = dash["codes"]
        sets = [set(r["codes"]) for r in cases]
        want = [[sum(a in s and b in s for s in sets) for b in codes] for a in codes]
        if dash["cooccurrence"] != want or sorted(codes) != sorted(c["code"] for c in data["categories"]):
            errs.append("共现矩阵与案例不一致")
        cred = [s for s in sets if "CRED" in s]
        if dash["cred_mix"] != {"k": len(cred), "with_supply": sum("SUPPLY" in s for s in cred),
                                "only": sum(len(s) == 1 for s in cred)}:
            errs.append("CRED 构成与案例不一致")
        total_row = data["call_quality"]
        groups = data["b_behavior"]
        for field in ("rows", "valid_rows", "excluded_rows", "valid_calls", "valid_blocked"):
            if sum(r[field] for r in groups) != total_row[field]:
                errs.append(f"B 库总计不符 {field}")
        for r in groups + [total_row]:
            calls, blocked = r["valid_calls"], r["valid_blocked"]
            avg = r["blocked_call_ratio_mean"]
            if (r["valid_rows"] + r["excluded_rows"] != r["rows"] or r["excluded_rows"] < 0
                    or not 0 <= blocked <= calls or not 0 <= r["valid_rows"] <= calls
                    or (avg is None) != (r["valid_rows"] == 0) or (avg is not None and not 0 <= avg <= 100)
                    or r["blocked_call_ratio_weighted"] != (round(100 * blocked / calls, 2) if calls else None)):
                errs.append(f"调用分母或比例错误 {r.get('attack_type', 'total')}")

    for e in errs:
        print("[FAIL]", e)
    print(f"site/data 校验：{'通过' if not errs else f'{len(errs)} 项失败'}，总量 {total:,} 字节")
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
