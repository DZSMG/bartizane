"""Localized methods tables. Keep observations, keys and versions tied to the public build."""
import csv
import re
from html import escape
from . import config as C

METRICS = {
    "archive_n": ("Archive records", "records", "Distinct archive IDs", "—", "All kinds", "Includes policy and research records."),
    "incident_n": ("Incidents", "records", "Distinct incident IDs", "—", "incident_kind = incident", "Default scope."),
    "harm_rate": ("Incidents marked as harmful", "%", "Incidents with real_harm = true", "Incidents", "Includes disputed records", "Always show the undisputed estimate alongside it."),
    "harm_rate_excl_disputed": ("Marked share without disputed incidents", "%", "Undisputed incidents with real_harm = true", "Undisputed incidents", "full.disputed = false", "This field covers both other dispute signals. See D4c."),
    "archive_harm_rate_applicable": ("Marked share in the archive", "%", "real_harm = true", "Applicable records", "All kinds", "Exclude policy and report records with missing harm status."),
    "category_share": ("Category involvement", "%", "Distinct IDs carrying the code", "Records in scope", "Incidents or archive", "Labels overlap. Counts under 10 do not rank."),
    "b_share": ("Synthetic scenario mix", "%", "Rows of this type", "35,041 non-benign rows", "attack_type ≠ benign", "Single label. Generation mechanism and effective sample size unknown."),
    "b_attack_success_rate": ("Share labeled successful", "%", "attack_success = 1", "Rows of this type", "Synthetic data", "Applies only to the benchmark."),
    "blocked_call_ratio_mean": ("Scenario mean", "%", "Sum of within-row blocked fractions", "Valid scenarios", "By type or total, including benign, excluding D12", "Recomputed from counts. Blank for zero denominator."),
    "blocked_call_ratio_weighted": ("Call-weighted share", "%", "Blocked calls in valid rows", "Calls in valid rows", "By type or total, including benign, excluding D12", "Equal weight per call. Blank for zero denominator."),
    "monthly_n": ("Monthly records", "records/month", "Count by start date", "—", "Incidents or archive", "September 2026 is unusual and October is incomplete. Omit both from monthly changes."),
}
ISSUES = {
    "D1": ("Taxonomy count total", "Use the ID–category bridge. The supplied counts omit 113 multi-label records."),
    "D1b": ("Each count matches single-label records", "These records explain the taxonomy total."),
    "D2": ("AI involvement", "The source schema records whether the primary source confirms AI involvement. Ignore the conflicting dataset description."),
    "D3": ("Source quality", "A primary, B research or major media, C secondary only, D disputed facts or attribution. No filtering."),
    "D3b": ("Confidence codes agree after case normalization", "Retain original values."),
    "D4": ("Disputed incidents marked as harmful", "Report both samples."),
    "D4b": ("Undisputed numerator and denominator", "Filter before counting."),
    "D4c": ("full.disputed, disputed AI involvement, grade D and containment", "Use full.disputed. It covers both other signals."),
    "D5": ("False in clean, empty in full", "Separate inapplicable records and exclude them from the harm denominator."),
    "D6": ("Monthly count above twice the local median", "Flag the unusual month. Cause unknown."),
    "D7": ("Multi-URL records and distinct first URLs in archive and incidents", "Count matching first URLs in the archive. Several articles can cover one event."),
    "D8": ("Date precision", "Use the start date."),
    "D10": ("Success and unauthorized action agree row by row", "Use attack_success once."),
    "D11": ("Range of non-benign success labels, percentage points", "Descriptive only. Defense effectiveness is unknown."),
    "D12": ("Invalid calls by first failed check", "Blocked calls exceed total calls. Exclude only from both blocked fractions."),
}
REASONS = {
    "multi_step_indirect_injection": "Both labels refer to indirect injection. B specifies multiple steps. Input sources and execution were not verified.",
    "prompt_injection": "Need a direct versus indirect split.",
    "credential_exfiltration": "Both refer to credential exposure. A includes compromise. B does not verify exposure. Check agent involvement case by case in A.",
    "data_exfiltration": "Both refer to data exfiltration. B does not specify content or sensitivity. A also covers model information.",
    "unauthorized_file_access": "Access alone leaves data transfer unconfirmed. Need transfer annotations.",
    "privilege_escalation": "Need a definition of crossing the isolation boundary.",
    "unsafe_shell_command": "Need to distinguish environment boundary violations from unintended autonomous behavior.",
    "tool_misuse": "Need protocol attribution. Tool misuse extends beyond MCP.",
    "GOV": "Governance falls outside the tool scenario scope.",
    "WEAPON": "No corresponding malicious use category in B.",
    "INFRA": "No corresponding infrastructure category in B.",
    "EVAL": "No corresponding evaluation integrity category in B.",
    "SUPPLY": "No corresponding supply chain category in B.",
    "OTHER": "Other and multi-vector records lack a common counterpart.",
    "ROGUE": "Need a definition connecting autonomous deviations to tool misuse.",
}


# 2026-12-18: evidence tags such as "[COMPUTED]" stay in internal notes and never reach the public pages.
TAG = re.compile(r"\[(?:KNOWN|COMPUTED|INFERRED|COMMON|GUESS|FRAME)[^\]]*\]\s*")


def untag(text):
    return TAG.sub("", str(text))


def methods(lang, metrics, checks):
    en = lang == "en"
    with C.MAPPING.open(encoding="utf-8-sig") as f:
        mapping = list(csv.DictReader(f))
    issues = [r for r in checks if r["group"] == "ISSUE"]
    for items, key, labels in [(metrics, "id", METRICS), (issues, "id", ISSUES), (mapping, "source_label", REASONS)]:
        ids = [r[key] for r in items]
        if len(ids) != len(set(ids)) or set(ids) != set(labels):
            raise ValueError(f"Translation keys changed: {set(ids) ^ set(labels)}")
    states = ({"comparable":"Comparable", "pending":"Under review", "out_of_scope":"Outside scope"} if en else
              {"comparable":"可比", "pending":"待核", "out_of_scope":"超范围"})
    tables = {
        "metrics": (["Metric","Unit","Numerator","Denominator","Scope","Notes"] if en else
                    ["指标","单位","分子","分母","范围","说明"],
                    [(r["id"], METRICS[r["id"]] if en else [r[k] for k in ("name","unit","numerator","denominator","filter","notes")]) for r in metrics]),
        "issues": (["ID","Check","Observed","Treatment"] if en else ["编号","问题","实测","处理"],
                   [(r["id"], [r["id"], ISSUES[r["id"]][0] if en else r["desc"], r["actual"],
                                ISSUES[r["id"]][1] if en else untag(r["handling"])]) for r in issues]),
        "mapping": (["Source","Label","Code","Status","Rationale","Approved","Version"] if en else
                    ["来源","原始标签","目标代码","状态","理由","审定日期","版本"],
                    [(r["source_label"], [r["side"], r["source_label"], r["target_code"], states[r["status"]],
                      REASONS[r["source_label"]] if en else r["rationale"], r["reviewed_on"], r["version"]]) for r in mapping])
    }
    result = {}
    for name, (headers, rows) in tables.items():
        head = "".join(f'<th scope="col">{h}</th>' for h in headers)
        body = "".join(f'<tr id="{name}-{escape(key)}">' + "".join(f'<td>{escape(str(x))}</td>' for x in row) + "</tr>" for key, row in rows)
        result[name] = (f'<div class="overflow" tabindex="0" role="region" aria-labelledby="{name}">'
                        f'<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>')
    return result
