"""Build the bilingual dashboard pages (site/{zh,en}/dashboard.html) from public JSON.

Interactive values are computed in site/assets/dashboard.js from the same files.
The static text here only carries fixed-snapshot facts that do not follow filters.
"""
import json

from .evidence_pages import SITE, shell


def read(name):
    return json.loads((SITE / "data" / f"{name}.json").read_text(encoding="utf-8"))


def panel(key, title, note, t):
    return (f'<section class="panel" id="{key}-panel" aria-labelledby="{key}-title"><h2 id="{key}-title">{title}</h2>'
            f'<p class="note" id="{key}-note">{note}</p>'
            f'<div class="chart" id="{key}" role="img" aria-label="{title}"></div>'
            f'<details><summary>{t("View data", "查看数据表")} · {title}</summary>'
            f'<div class="overflow" id="{key}-table" tabindex="0"></div></details></section>')


def build(language, kpi, comp, dash):
    en = language == "en"

    def t(english, chinese):
        return english if en else chinese

    up = dash["upstream"]
    sel = lambda key, label: (f'<label>{label}<select id="{key}"><option value="">{t("All", "全部")}</option></select></label>')
    cards = "".join(
        f'<article class="kpi" id="kpi-{key}"><span>{label}</span><strong>—</strong><small></small>{extra}</article>'
        for key, label, extra in [
            ("n", t("Incidents in view", "当前范围事件数"), ""),
            ("harm", t("Marked as having caused harm", "确认危害标记率"),
             f'<small class="upstream">{t("Source definition incl. vulnerabilities", "上游口径（含漏洞）")} · '
             f'{up["rate"]}% · {up["harm"]} / {up["n"]}</small>'),
            ("top", t("Most frequent category", "涉及最多的类别"), ""),
            ("flags", t("Records needing care", "需谨慎解读的记录"), ""),
        ])
    body = f"""<p class="lede">{t(
        f'{kpi["incident_n"]} archived incidents. Click to filter. Counts do not measure attack frequency.',
        f'共收录 {kpi["incident_n"]} 条事件。点击图表可筛选，收录数不代表攻击发生频率。')}</p>
<div class="dash-filters" role="group" aria-label="{t('Filters', '筛选条件')}">
{sel("severity", t("Severity", "严重度"))}{sel("harm", t("Harm label", "危害标记"))}
<label class="check"><input type="checkbox" id="exclude"> {t("Exclude disputed", "剔除争议")}</label>
<label class="check"><input type="checkbox" id="nosep"> {t("Exclude Sep 2026", "剔除 2026-09")}</label>
<label>{t("Search titles", "搜索标题")}<input type="search" id="q"></label>
<button id="clear" type="button">{t("Clear all", "全部清除")}</button>
<div id="chips" role="group" aria-label="{t('Active selections', '已选条件')}"></div>
<p id="count" role="status" aria-live="polite"></p></div>
<div class="kpis">{cards}</div>
<div class="dash-grid">
{panel("d-monthly", t("Incidents by month", "月度事件数"), t("September 2026 is an unusually large archive month (shown in red); October is still incomplete (hatched).", "2026 年 9 月收录量异常偏高（红色）；10 月数据尚未完整（斜纹）。"), t)}
{panel("d-categories", t("Incidents by category", "各类别涉及的事件"), t("Dark: labeled with this category only. Light: also labeled with another category. Labels overlap, so bars sum to more than the total.", "深色：只标此类；浅色：同时标有其他类别。一条事件可有多个标签，合计会超过总数。"), t)}
{panel("d-matrix", t("Which categories appear together", "类别共现"), t("Each cell counts incidents carrying both labels. The diagonal is the category total. Click a cell to select both.", "每格为同时带两个标签的事件数，对角线为该类合计。点击格子可同时选中两类。"), t)}
{panel("d-comp", t("Comparable categories in the synthetic benchmark", "可与合成测试集对照的类别"), t(
        f'Mapping {comp["mapping_version"]}: {comp["comparable_count"]} categories line up. Left: share of all {kpi["incident_n"]} incidents. Right: share of non-benign test scenarios. This chart ignores filters, and the two sides use different bases, so compare shapes rather than differences.',
        f'映射 {comp["mapping_version"]}：{comp["comparable_count"]} 个类别能对上。左为占全部 {kpi["incident_n"]} 条事件的比例，右为占非良性测试场景的比例。此图不随筛选变化；两侧基数不同，请比较形状，不要相减。'), t)}
</div>
<section class="panel" id="d-cases" aria-labelledby="d-cases-title"><h2 id="d-cases-title">{t("Incident records", "事件明细")}</h2>
<p class="note">{t("Newest first. Six reviewed cases show the approved summary and cited source.", "按日期倒序。六例已审定案例显示审定摘要与主引。")}</p>
<div class="overflow" tabindex="0"><table id="case-table" aria-labelledby="d-cases-title"><thead><tr>
<th scope="col">{t("Date", "日期")}</th><th scope="col">{t("Title", "标题")}</th><th scope="col">{t("Categories", "类别")}</th>
<th scope="col">{t("Severity", "严重度")}</th><th scope="col">{t("Harm label", "危害标记")}</th><th scope="col">{t("Disputed", "争议")}</th>
</tr></thead><tbody></tbody></table></div>
<div class="pager"><button id="more" type="button">{t("Show more", "显示更多")}</button></div></section>
"""
    return shell(language, "dashboard", t("Incident dashboard", "事件看板"), kpi, body)


def main():
    kpi, comp, dash = read("kpis"), read("composition"), read("dashboard")
    for language in ("en", "zh"):
        directory = SITE / language
        directory.mkdir(exist_ok=True)
        (directory / "dashboard.html").write_text(build(language, kpi, comp, dash), encoding="utf-8")


if __name__ == "__main__":
    main()
