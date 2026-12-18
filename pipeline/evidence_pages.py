"""Build the shared Quarto templates and both interactive evidence pages."""
import json
from functools import cache
from html import escape
from pathlib import Path

from .report_tables import methods

SITE = Path(__file__).resolve().parents[1] / "site"


def table(anchor, title, note, headers, rows):
    head = "".join(f'<th scope="col">{escape(h)}</th>' for h in headers)
    body = "".join("<tr>" + "".join(f"<td>{escape(str(v))}</td>" for v in row) + "</tr>" for row in rows)
    return (f'<section id="{anchor}"><h2>{title}</h2><p>{note}</p>'
            f'<div class="overflow table-responsive" tabindex="0"><table class="table" aria-label="{title}">'
            f'<thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div></section>')


def analysis_tables(language, samples, groups, total, mapping):
    en = language == "en"
    scopes = (["All incidents", "Exclude disputed", "Exclude Sep 2026", "Exclude both"] if en else
              ["全部事件", "剔除争议", "剔除 2026-09", "同时剔除"])
    rows = [[scope, f'{r["harm"]}/{r["n"]}', "—" if r["rate"] is None else f'{r["rate"]:.1f}%',
             " · ".join(f'{c} {r["counts"][c]}' for c in r["top"]) or "—",
             r["counts"].get("IPI", 0), ", ".join(r["eligible"]) or "—"] for scope, r in zip(scopes, samples)]
    minimum = mapping["small_n"]
    sample_table = table("ev-sensitivity", "Sensitivity across four samples" if en else "四种样本下的结果",
        f"Harm labels come from the archive. Only categories with at least {minimum} incidents are ranked, and an eligible category also needs a comparable test category." if en else
        f"危害标记取自档案。至少 {minimum} 条事件的类别才参与排名；“达标”还要求有可对照的测试类别。",
        ["Sample", "Marked / incidents", "Share", "Top three by count", "IPI", "Eligible"] if en else
        ["样本", "确认标记 / 事件", "标记率", "涉及数前三", "IPI 条数", "达标可比类别"], rows)
    def pct(x):
        return "—" if x is None else f"{x:.2f}%"
    rows = [[r.get("attack_type", "Total" if en else "合计"), f'{r["rows"]:,}', f'{r["valid_rows"]:,}',
             f'{r["excluded_rows"]:,}', f'{r["valid_blocked"]:,} / {r["valid_calls"]:,}',
             pct(r["blocked_call_ratio_mean"]), pct(r["blocked_call_ratio_weighted"])] for r in groups + [total]]
    quality_table = table("ev-calls", "Blocked calls in valid scenarios" if en else "有效场景的调用拦截比",
        "Rows that report more blocked calls than calls are left out here. Scenario mean weights every scenario equally; call-weighted divides all blocked calls by all calls." if en else
        "拦截次数超过调用总数的行不计入本表。场景等权按每个场景平均；调用加权用全部拦截次数除以全部调用次数。",
        ["Scenario type", "Rows", "Valid", "Excluded", "Blocked / calls", "Scenario mean", "Call-weighted"] if en else
        ["场景代码", "总行数", "有效行", "排除行", "有效拦截 / 调用", "场景等权", "调用加权"], rows)
    return sample_table, quality_table


def build(language, kpi, mapping, samples, quality):
    en = language == "en"

    def t(english, chinese):
        return english if en else chinese

    def section(anchor, title, note, chart_ids):
        charts = "".join(f'<div class="plot-panel"><h3>{label}</h3><div class="chart" id="{key}" role="img" aria-label="{label}"></div>'
                         f'<details><summary>{t("View data", "查看数据表")} · {label}</summary>'
                         f'<div class="overflow" id="{key}-table"></div></details></div>' for key, label in chart_ids)
        return f'<section id="{anchor}"><h2>{title}</h2><p>{note}</p>{charts}</section>'

    def select(key, label):
        return f'<label>{label}<select id="{key}"><option value="">{t("All", "全部")}</option></select></label>'

    def card(title, num, den, rate):
        return f'<article><span>{title}</span><strong>{kpi[rate]}%</strong><small>{kpi[num]} / {kpi[den]}</small></article>'

    title = t("Incident evidence", "事件证据")
    harm_cards = "".join([
        card(t("Recorded incidents", "收录事件"), "incident_harm_n", "incident_n", "harm_rate"),
        card(t("Excluding disputed incidents", "剔除争议事件"), "harm_n_excl_disputed", "incident_n_excl_disputed", "harm_rate_excl_disputed"),
        card(t("Applicable archive records", "适用的全档案记录"), "archive_harm_n", "archive_applicable_n", "archive_harm_rate_applicable"),
    ])
    # 2026-12-16 U9: monthly, category and case-list exploration moved to the dashboard.
    # The old anchors stay as targets so earlier links still land here and are forwarded.
    peak = kpi["anomaly_month"]
    explore = (f'<section id="ev-explore"><span id="ev-trend"></span><span id="ev-cat"></span><span id="ev-cases"></span>'
               f'<h2>{t("Explore incidents in the dashboard", "在看板中追溯事件")}</h2>'
               f'<p>{t("Monthly counts, categories, co-occurrence and the full case list with cited sources are on the dashboard, where every chart filters the same set of incidents.", "月度收录、类别、共现和带出处的完整案例明细都在看板，所有图表筛选同一组事件。")}</p>'
               f'<a class="primary" href="dashboard.html">{t("Open the dashboard", "打开看板")} →</a> '
               f'<a href="dashboard.html?month={peak}">{t("Incidents in " + peak, peak + " 的事件")} →</a> '
               f'<a href="dashboard.html?code=CRED">{t("CRED incidents", "CRED 事件")} →</a></section>')
    comp = section("ev-comp", t("Where the two datasets overlap", "两库的可比范围"),
        t(f'Under mapping {mapping["mapping_version"]}, {mapping["comparable_count"]} categories line up between the two datasets and {mapping["effective_count"]} have enough incidents to compare. Reassess the scope only when {mapping["threshold"]} categories qualify. The two charts use different bases, so compare their shapes rather than subtracting them. Solid: comparable. Hatched: under review. Grey: not covered by the test set. Hover for counts; click a bar for details.',
          f'按映射 {mapping["mapping_version"]}，两库有 {mapping["comparable_count"]} 个类别能对上，其中 {mapping["effective_count"]} 类事件数足够比较。达到 {mapping["threshold"]} 类时再复审分析范围。两图基数不同，请比较形状，不要相减。实色为可比，斜纹为待核，灰色为测试集未覆盖。悬停查看数值，点击柱子查看详情。'),
        [("archive-mix", t("Share of incidents involving a category", "收录事件涉及率")), ("test-mix", t("Share of non-benign test scenarios", "非良性测试样本构成"))])
    benchmark = section("ev-bench", t("Outcomes in the synthetic benchmark", "合成测试集内的行为"),
        t("The test set is synthetic and its generation method is not published, so these success rates describe the test scenarios themselves.", "测试集为合成数据，生成方法未公开，以下成功率只描述测试场景本身。"),
        [("behavior", t("Share labeled successful", "合成场景成功标签率"))])
    body = f"""<p>{t('Reported harm, robustness across samples, and the limits of comparison with synthetic tests.', '危害标记、不同样本下的稳健性，以及与合成测试集的可比范围。')}</p>
<section id="ev-harm"><h2>{t('Share marked as having caused harm','确认危害标记率（档案标记）')}</h2><div class="cards">{harm_cards}</div></section>
{explore}{samples}{comp}{benchmark}{quality}
"""
    for anchor, key in {"ev-harm":"harm_rate", "ev-comp":"b_share", "ev-calls":"blocked_call_ratio_mean", "ev-bench":"b_attack_success_rate"}.items():
        start = body.index("</h2>", body.index(f'id="{anchor}"')) + 5
        link = f'<a data-preserve class="definition" href="methodology.html#metrics-{key}">{t("Definition", "指标口径")} ↗</a>'
        body = body[:start] + link + body[start:]
    return shell(language, "evidence", title, kpi, body)


def shell(language, page, title, kpi, body):
    en = language == "en"
    peer = "zh" if en else "en"
    def t(english, chinese):
        return english if en else chinese

    sections = [
        ("dashboard", t("Dashboard", "看板"), "M3 3h8v8H3z M13 3h8v5h-8z M13 10h8v11h-8z M3 13h8v8H3z"),
        ("index", t("Overview", "结论"), "M3 10l9-7 9 7v10h-7v-7h-4v7H3z"),
        ("evidence", t("Evidence", "证据"), "M3 3v17h18 M5 15l5-6 4 3 6-7"),
        ("methodology", t("Methods &amp; limitations", "方法与局限"), "M5 3h10l4 4v14H5z M8 11h8 M8 15h8"),
    ]
    rail = ""
    for key, label, path in sections:
        current = ' aria-current="page"' if key == page else ""
        rail += (f'<a href="{key}.html"{current}><svg aria-hidden="true" width="22" height="22" viewBox="0 0 24 24" '
                 f'fill="none" stroke="currentColor" stroke-width="1.5"><path d="{path}"/></svg>{label}</a>')
    scripts = ('<p id="error" role="alert"></p><script defer src="../assets/echarts.min.js"></script>'
               '<script defer src="../assets/detail.js"></script>'
               f'<script type="module" src="../assets/{page}.js"></script>') if page in ("evidence", "dashboard") else ""
    extra_css = '<link rel="stylesheet" href="../assets/dashboard.css">' if page == "dashboard" else ""
    return f"""<!DOCTYPE html>
<html lang="{t('en','zh-CN')}"><head>
<meta http-equiv="Content-Type" content="text/html; charset=UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title} · Bartizane</title><script src="../assets/theme.js"></script><script src="../assets/tone/tone-mode.js"></script><link rel="stylesheet" href="../assets/tone/tone.css"><link rel="stylesheet" href="../assets/evidence.css">{extra_css}<link rel="stylesheet" href="../assets/tone/bartizane-tone.css">
</head><body class="{page} tone-app"><a class="skip" href="#content">{t("Skip to content","跳至正文")}</a><header><div class="brand"><svg aria-hidden="true" viewBox="0 0 48 48" width="42" height="42" fill="none" stroke="currentColor" stroke-width="1.6"><path d="M24 2 43 13v23L24 46 5 36V13z M17 39l2-14h10l2 14 M15 24h18v-9H15z M17 15q1-9 7-9 6 0 7 9 M24 6v9 M14 19h20 M12 24h24 M21 39v-5h5v5"/></svg><div><b>BARTIZANE</b><small>{t('AI Agent Security Observatory','AI 智能体安全观测台')}</small></div></div>
<div class="tools"><span class="snapshot">{t('Snapshot','快照')} <time>{kpi['date_max']}</time></span><a id="peer" lang="{peer}" href="../{peer}/{page}.html">{t('简体中文','English')}</a>
<a class="pdf" href="../downloads/Bartizane-{language}.pdf" download="Bartizane-{language}.pdf" title="{t('Download the full six-page snapshot, independent of filters','下载完整六页快照，不随筛选变化')}"><svg aria-hidden="true" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3v12m-5-5 5 5 5-5M4 16v4h16v-4"/></svg>{t('Full PDF','完整 PDF')}</a>
<label>{t('Theme','主题')} <select id="theme"><option value="system">{t('System','跟随系统')}</option><option value="light">{t('Light','亮色')}</option><option value="dark">{t('Dark','暗色')}</option></select></label></div></header>
<nav aria-label="{t('Report pages','报告页面')}">{rail}</nav>
<main id="content"><h1>{title}</h1>
{body}
<footer>{t('Analysis and report','分析与报告')} · <a href="https://github.com/DZSMG">@DZSMG</a><br>Continuum AI Corp · Orca AI Incident Archive · <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a> · {t('Fields renamed and summaries shortened. Six reviewed cases have bilingual summaries; other excerpts stay in their original language.', '字段经重命名，摘要有截短。六例附中英审定摘要，其余摘录保留原文语言。')}</footer>
</main>{scripts}</body></html>"""


def overview(lang, k, comp, months, categories, dash):
    def t(en, zh):
        return en if lang == "en" else zh
    mix = dash["cred_mix"]
    peak, = [r for r in months if r["is_anomaly"]]
    month = peak["month"]
    base = peak["neighbor_median"]
    total = sum(r["rows"] for r in comp["b_side"])
    cards = [
        ("evidence.html#ev-harm", t("Marked as harmful", "事件确认危害标记率"), f'{k["harm_rate"]}%', f'{k["incident_harm_n"]} / {k["incident_n"]}'),
        ("dashboard.html?exclude=1", t("Excluding disputed", "剔除争议事件后"), f'{k["harm_rate_excl_disputed"]}%', f'{k["harm_n_excl_disputed"]} / {k["incident_n_excl_disputed"]}'),
        ("evidence.html#ev-comp", t("Qualifying categories", "达标的可比类别"), str(comp["effective_count"]),
         t(f'{comp["comparable_count"]} themes match. Reassess at {comp["threshold"]} qualifying categories.',
           f'共 {comp["comparable_count"]} 类主题可比，有 {comp["threshold"]} 类达标时复审。')),
        (f"dashboard.html?month={month}", t("Archive volume · ", "档案收录量 · ")+month, f'{peak["archive_n"]/base:.1f}×', t("Records / local median", "档案 / 邻月中位数")+f' · {peak["archive_n"]} / {base}'),
    ]
    tiles = "".join(f'<a href="{url}"><span>{label}</span><strong>{value}</strong><small>{note}</small></a>'
                    for url, label, value, note in cards)
    scale = max(m["archive_n"] for m in months)
    bars = ""
    for r in months:
        mark = "peak" if r["is_anomaly"] else "partial" if r["is_partial"] else ""
        label = f'{r["month"]} · {r["archive_n"]}'
        bars += (f'<a class="{mark}" href="dashboard.html?month={r["month"]}" title="{label}" aria-label="{label}">'
                 f'<i style="height:{100*r["archive_n"]/scale:.2f}%"></i></a>')
    names = {"CRED":t("Credential and secret theft","凭据与密钥窃取"),"WEAPON":t("Malicious use of AI","恶意利用人工智能"),
             "SUPPLY":t("Supply chain","供应链"),"ROGUE":t("Unintended agent behavior","自主越轨行为")}
    ranks = ""
    for row in categories[:4]:
        code = row["code"]
        ranks += (f'<a href="dashboard.html?code={code}"><span>{code} · {escape(names[code])}</span>'
                  f'<b>{row["incident_k"]} / {k["incident_n"]}</b><progress value="{row["incident_k"]}" max="{k["incident_n"]}" '
                  f'aria-label="{code}"></progress><span>{row["incident_share"]}%</span></a>')
    return f"""<div class="overview-cards">{tiles}</div>
<div class="analysis-grid briefing">
<section><h2>{t("Monthly archive volume","每月收录的档案数")}</h2>
<p>{t(f'{month} recorded {peak["archive_n"]} entries ({peak["incident_n"]} incidents), about {peak["archive_n"]/base:.1f}× a typical month. The archive does not say why.', f'{month} 收录 {peak["archive_n"]} 条（其中事件 {peak["incident_n"]} 条），约为平常月份的 {peak["archive_n"]/base:.1f} 倍，档案未说明原因。')} {t("Hover a bar for its count; click to open that month.","悬停查看数量，点击进入该月明细。")}</p>
<div class="month-window"><div dir="ltr" style="min-width:{len(months)*27}px"><div class="months">{bars}</div><div class="axis"><span>{months[0]["month"]}</span><span>{months[-1]["month"]} · {t("Incomplete","未完整")}</span></div></div></div>
<a href="dashboard.html#d-monthly">{t("Monthly chart and data table","查看月度图表和明细")} →</a>
<h2>{t("Most frequent categories","涉及事件最多的类别")}</h2><div class="ranks">{ranks}</div>
<a href="dashboard.html#d-categories">{t("All categories · labels overlap","全部类别 · 同一事件可有多个标签")} →</a></section>
<section><h2>{t("What the benchmark can tell us","合成测试集能说明什么")}</h2>
<p>{t("The two can be compared by theme only: an incident can carry several labels, while each test scenario has exactly one.","两者只能按主题对照：一条事件可有多个标签，每个测试场景只有一个类型。")}</p>
<table><thead><tr><th>{t("Approved mapping","审定映射") + " " + comp["mapping_version"]}</th><th>{t("Incidents","事件")} · {k["incident_n"]}</th><th>{t("Non-benign","非良性场景")} · {total:,}</th></tr></thead>
<tbody>{"".join(f'<tr><td>{r["code"]}</td><td>{r["a_k"]} · {r["a_share"]}%</td><td>{r["b_share"]}%</td></tr>' for r in comp["pairs"])}</tbody></table>
<p>{t("The two shares use different bases, so the gap between them does not measure missing defenses.","两侧比例的基数不同，差值不能当作防御缺口。")}</p>
<a href="evidence.html#ev-comp">{t("Compare distributions","查看两库构成")} →</a>
<h2>{t("Check the source before assigning work","分配复核任务前，先核实出处")}</h2>
<p>{t("The archive labels the Mixpanel incident CRED, but the official notice rules out leaked OpenAI user credentials. Without that label CRED still has 44 incidents, more than any other category.","档案把 Mixpanel 事件标为 CRED，但官方通报排除了 OpenAI 用户凭据泄露。去掉这一条，CRED 仍有 44 条，仍是最多的类别。")}</p>
<p>{t(f'Of the {mix["k"]} CRED incidents, {mix["with_supply"]} are also labeled supply chain (SUPPLY) and {mix["only"]} carry CRED alone. The synthetic benchmark has no supply-chain label, so only part of CRED has a comparable test category.',
    f'CRED 的 {mix["k"]} 条事件中，{mix["with_supply"]} 条同时标为供应链（SUPPLY），只标 CRED 的 {mix["only"]} 条。合成测试集没有供应链标签，CRED 中只有一部分能找到可对照的测试类别。')}</p>
<a class="primary" href="dashboard.html?code=CRED">{t("Review CRED incidents","复核 CRED 事件")} →</a>
<a href="methodology.html#source-review">{t("Source review","查阅引用依据")} ↗</a></section></div>"""


def main():
    @cache
    def read(name):
        return json.loads((SITE / "data" / f"{name}.json").read_bytes())

    kpi, mapping = read("kpis"), read("composition")
    peak, = [m["month"] for m in read("monthly") if m["is_anomaly"]]
    checks = json.loads((SITE.parent / "reports/checks.json").read_bytes())
    refs = [r["citation"] for r in read("cases") if r.get("citation")]
    approved = json.loads((SITE.parent / "mapping/citations.json").read_bytes())
    if sorted(refs,key=lambda x:x["id"]) != sorted(approved,key=lambda x:x["id"]):
        raise ValueError("Rebuild the case snapshot before rendering citations")
    for language in ("en", "zh"):
        tables = analysis_tables(language, read("sensitivity"), read("b_behavior"), read("call_quality"), mapping)
        chunks = methods(language, read("metrics"), checks)
        chunks["overview"] = overview(language, kpi, mapping, read("monthly"), read("categories"), read("dashboard"))
        chunks["samples"] = tables[0]
        labels = {"observed":("调查事实","Documented activity"), "demo":("研究演示","Research demonstration"),
                  "counterexample":("标签反例","Label counterexample")}
        chunks["citations"] = '<ol class="citations">' + "".join(
            f'<li data-citation="{escape(x["id"])}"><b>{escape(x["name"])}</b> · '
            f'{labels[x["kind"]][language=="en"]}<p>{escape(x[language])} '
            f'<a href="{escape(x["url"])}">{escape(x["source"])} ↗</a></p></li>'
            for x in approved) + "</ol>"
        for name, html in chunks.items():
            (SITE / "_includes" / f"{language}-{name}.md").write_text(f"```{{=html}}\n{html}\n```\n", encoding="utf8")
        titles = (["Review credential and secret theft first", "Methods &amp; limitations"] if language == "en" else
                  ["下一轮案例复核建议先看凭据与密钥窃取", "方法与局限"])
        for page, title in zip(("index", "methodology"), titles):
            template = shell(language, page, title, kpi, "$body$")
            (SITE / "_includes" / f"{language}-{page}.html").write_text(template, encoding="utf-8")
        directory = SITE / language
        directory.mkdir(exist_ok=True)
        (directory / "evidence.html").write_text(build(language, {**kpi, "anomaly_month": peak}, mapping, *tables), encoding="utf-8")


if __name__ == "__main__":
    main()

