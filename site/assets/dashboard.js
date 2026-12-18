import {en, t, byId, charts, labels, attack, categoryNames, element, load} from "./charts.js";
const fields = ["severity", "harm", "exclude", "nosep", "q"];
const picks = ["month", "code", "code2"];
const state = {month: "", code: "", code2: "", page: 1};
const PAGE = 20;
function wilson(k, n) {
  if (!n) return null;
  const z = 1.959964, p = k / n, d = 1 + z * z / n;
  const c = (p + z * z / (2 * n)) / d, h = z * Math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d;
  return [100 * (c - h), 100 * (c + h)];
}
const pct = (k, n) => n ? (100 * k / n).toFixed(1) : null;

async function start() {
  byId("count").textContent = t("Loading records…", "正在加载记录…");
  const [cases, monthly, comp, dash, categories] = await Promise.all(
    ["cases", "monthly", "composition", "dashboard", "categories"].map(load));
  const total = cases.length;
  const anomaly = new Set(monthly.filter(m => m.is_anomaly).map(m => m.month));
  const partial = new Set(monthly.filter(m => m.is_partial).map(m => m.month));
  const codes = dash.codes;
  const names = Object.fromEntries(categories.map(r => [r.code, en ? r.name : categoryNames[r.code] || r.name]));
  const minimum = comp.small_n;
  for (const [key, options] of Object.entries({
    severity: ["critical", "high", "medium", "low"].filter(s => cases.some(r => r.severity === s)), harm: ["true", "false"]
  })) options.forEach(v => byId(key).add(new Option(labels[v] || v, v)));

  // ---- state <-> URL ----
  function save() {
    const url = new URL(location.href);
    for (const key of fields) {
      const f = byId(key);
      const v = f.type === "checkbox" ? (f.checked ? "1" : "") : f.value.trim();
      v ? url.searchParams.set(key, v) : url.searchParams.delete(key);
    }
    for (const key of picks) state[key] ? url.searchParams.set(key, state[key]) : url.searchParams.delete(key);
    history.replaceState(null, "", url);
    window.syncReportLinks();
  }
  function restore() {
    const params = new URLSearchParams(location.search);
    for (const key of fields) {
      const f = byId(key), v = params.get(key) || "";
      if (f.type === "checkbox") f.checked = v === "1";
      else if (f.tagName === "SELECT") f.value = [...f.options].some(o => o.value === v) ? v : "";
      else f.value = v;
    }
    state.month = monthly.some(m => m.month === params.get("month")) ? params.get("month") : "";
    state.code = codes.includes(params.get("code")) ? params.get("code") : "";
    state.code2 = state.code && codes.includes(params.get("code2")) && params.get("code2") !== state.code ? params.get("code2") : "";
    state.page = 1;
    window.syncReportLinks();
  }

  // ---- filtering: each chart ignores its own dimension ----
  let visibleRows;
  function updateCharts() {
    const sev = byId("severity").value, harm = byId("harm").value, q = byId("q").value.trim().toLowerCase();
    const exclude = byId("exclude").checked, noSep = byId("nosep").checked;
    const base = cases.filter(r => (!sev || r.severity === sev) && (!harm || r.real_harm === harm)
      && (!exclude || !r.disputed) && (!noSep || !anomaly.has(r.month))
      && (!q || [r.title, r.citation?.name].join(" ").toLowerCase().includes(q)));
    const matchCode = r => r.codes.includes(state.code) && (!state.code2 || r.codes.includes(state.code2));
    const byMonth = state.month ? base.filter(r => r.month === state.month) : base;
    const byCode = state.code ? base.filter(matchCode) : base;
    visibleRows = state.month && state.code ? byMonth.filter(matchCode) : state.month ? byMonth : byCode;
    drawMonthly(byCode);
    drawCategories(byMonth);
    drawMatrix(byMonth);
  }
  function counts(rows) {
    const c = Object.fromEntries(codes.map(code => [code, 0]));
    rows.forEach(r => new Set(r.codes).forEach(code => { if (code in c) c[code]++; }));
    return c;
  }

  // ---- KPI cards ----
  function setCard(key, value, note) {
    const card = byId("kpi-" + key);
    card.querySelector("strong").textContent = value;
    card.querySelector("small").textContent = note;
  }
  function kpis(rows) {
    const n = rows.length;
    setCard("n", String(n), t(`of ${total} recorded incidents`, `共 ${total} 条收录事件`) +
      (n < total ? t(` · ${pct(n, total)}% in view`, ` · 占 ${pct(n, total)}%`) : ""));
    const k = rows.filter(r => r.real_harm === "true").length, ci = wilson(k, n);
    setCard("harm", n ? pct(k, n) + "%" : "—", n ? `${k} / ${n} · ` + t("95% interval ", "95% 区间 ") +
      `${ci[0].toFixed(1)}–${ci[1].toFixed(1)}%` : t("No incidents in view", "当前范围没有事件"));
    const c = counts(rows);
    const ranked = codes.filter(code => c[code] >= minimum).sort((a, b) => c[b] - c[a] || a.localeCompare(b));
    if (ranked.length) {
      const [first, second] = ranked;
      setCard("top", first, `${names[first]} · ${c[first]} / ${n}` + (second
        ? t(` · leads ${second} by ${c[first] - c[second]}`, ` · 领先 ${second} ${c[first] - c[second]} 条`)
        : t(" · only category with ≥" + minimum, ` · 唯一达到 ${minimum} 条的类别`)));
    } else setCard("top", "—", t(`No category reaches ${minimum} incidents`, `没有类别达到 ${minimum} 条`));
    const disputed = rows.filter(r => r.disputed).length;
    const odd = rows.filter(r => anomaly.has(r.month)).length, open = rows.filter(r => partial.has(r.month)).length;
    const any = rows.filter(r => r.disputed || anomaly.has(r.month) || partial.has(r.month)).length;
    setCard("flags", String(any), t(`Counted once each · disputed ${disputed} · Sep 2026 ${odd} · incomplete month ${open} (groups overlap)`,
      `每条只计一次 · 争议 ${disputed} · 2026-09 ${odd} · 未完整月 ${open}（三项有重叠）`));
  }

  // ---- charts ----
  function colors(host) {
    const styles = getComputedStyle(host);
    const color = name => styles.getPropertyValue("--bz-" + name).trim();
    const axis = {axisLine:{lineStyle:{color:color("muted")}},axisTick:{show:false},
      axisLabel:{color:color("text-secondary")},splitLine:{lineStyle:{color:color("grid")}}};
    return {color, axis, font: styles.fontFamily};
  }
  function chartFor(id) {
    const host = byId(id);
    const chart = charts.get(id) || echarts.init(host, null, {renderer: "svg"});
    charts.set(id, chart);
    return [host, chart];
  }
  function dataTable(id, headers, rows, pick) {
    const table = element("table");
    const head = table.createTHead().insertRow();
    headers.forEach(h => { const th = element("th", h); th.scope = "col"; head.append(th); });
    const body = table.createTBody();
    for (const r of rows) {
      const tr = body.insertRow();
      r.cells.forEach((v, i) => {
        const cell = tr.insertCell();
        if (i === 0 && pick) {
          const btn = element("button", v);
          btn.type = "button";
          if (id === "d-comp") btn.setAttribute("aria-haspopup", "dialog");
          else btn.setAttribute("aria-pressed", String(!!r.selected));
          btn.onclick = () => {
            pick(r);
            if (id === "d-comp") return;
            const target = [...byId(id + "-table").querySelectorAll("button")].find(b => b.textContent === v);
            (target || byId("clear")).focus({preventScroll:true});
          };
          cell.append(btn);
        } else cell.textContent = v;
      });
    }
    byId(id + "-table").replaceChildren(table);
  }
  function tooltip(c) {
    return {trigger:"item",renderMode:"richText",backgroundColor:c.color("surface-sub"),borderColor:c.color("muted"),textStyle:{color:c.color("text")}};
  }

  function drawMonthly(rows) {
    const [host, chart] = chartFor("d-monthly");
    const by = Object.fromEntries(monthly.map(m => [m.month, 0]));
    rows.forEach(r => by[r.month]++);
    const data = monthly.map(m => ({key: m.month, value: by[m.month], archive: m.archive_n, anomaly: m.is_anomaly, partial: m.is_partial}));
    const c = colors(host);
    const xAxis = {...c.axis,type:"category",data:data.map(d => d.key),axisLabel:{...c.axis.axisLabel,rotate:45,hideOverlap:true}};
    chart.setOption({textStyle:{color:c.color("text"),fontFamily:c.font},animation:false,
      grid:{containLabel:true,left:18,right:12,top:14,bottom:6},
      tooltip:{...tooltip(c),formatter:p => {
        const d = data[p.dataIndex];
        const harm = rows.filter(r => r.month === d.key && r.real_harm === "true").length;
        return d.key + ": " + d.value + t(" incidents", " 条事件") + t(" · marked harmful ", " · 确认危害 ") + harm + t(" · archive ", " · 全档案 ") + d.archive + (d.anomaly ? t("\nUnusually large archive month", "\n收录量异常偏高的月份") : d.partial ? t("\nMonth not yet complete", "\n本月数据尚未完整") : "") + t("\nClick to filter and see details", "\n点击筛选并查看详情");
      }},
      xAxis, yAxis:{...c.axis,type:"value",minInterval:1},
      series:[{type:"bar",barMaxWidth:18,data:data.map(d => ({value:d.value,itemStyle:{
        color:c.color(d.anomaly ? "alert" : d.partial ? "muted" : "series-a"),
        opacity: state.month && state.month !== d.key ? .45 : 1,
        borderColor:c.color("text"),borderWidth: state.month === d.key ? 2 : 0,
        decal:d.partial ? {symbol:"rect",dashArrayY:[2,4],color:c.color("surface"),rotation:-Math.PI/4} : undefined}}))}]}, true);
    chart.off("click");
    chart.on("click", p => { select({month: data[p.dataIndex].key === state.month ? "" : data[p.dataIndex].key}); detail(host); });
    dataTable("d-monthly", [t("Month", "月份"), t("Incidents", "事件"), t("All archive records", "全档案"), t("Notes", "说明")],
      data.map(d => ({key: d.key, selected: state.month === d.key,
        cells: [d.key, String(d.value), String(d.archive), d.anomaly ? t("Unusual archive month", "收录异常月") : d.partial ? t("Incomplete", "未完整") : ""]})),
      r => select({month: state.month === r.key ? "" : r.key}));
  }

  function drawCategories(rows) {
    const [host, chart] = chartFor("d-categories");
    const only = Object.fromEntries(codes.map(c => [c, 0])), shared = {...only};
    rows.forEach(r => {
      const s = new Set(r.codes);
      s.forEach(code => { if (code in only) (s.size === 1 ? only : shared)[code]++; });
    });
    const order = [...codes].reverse();
    const c = colors(host);
    const picked = code => code === state.code || code === state.code2;
    const style = (code, tone) => ({color:c.color(tone),opacity: state.code && !picked(code) ? .45 : 1,
      borderColor:c.color("text"),borderWidth: picked(code) ? 1.5 : 0});
    chart.setOption({textStyle:{color:c.color("text"),fontFamily:c.font},animation:false,
      grid:{containLabel:true,left:6,right:16,top:28,bottom:6},
      legend:{top:0,left:0,textStyle:{color:c.color("text-secondary")},itemWidth:12,itemHeight:10},
      tooltip:{...tooltip(c),formatter:p => {
        const code = order[p.dataIndex];
        const all = only[code] + shared[code];
        return code + " · " + names[code] + "\n" + t("Incidents ", "事件 ") + all + (rows.length ? " (" + pct(all, rows.length) + "%)" : "") + "\n" + t("Only this label ", "只标此类 ") + only[code] + " · " + t("With another label ", "同标其他类 ") + shared[code] + t("\nClick to filter and see details", "\n点击筛选并查看详情");
      }},
      xAxis:{...c.axis,type:"value",minInterval:1},
      yAxis:{...c.axis,type:"category",data:order,axisLabel:{...c.axis.axisLabel,interval:0}},
      series:[
        {name:t("Only this category", "只标此类"),type:"bar",stack:"n",barMaxWidth:16,itemStyle:{color:c.color("series-deep")},data:order.map(code => ({value:only[code],itemStyle:style(code, "series-deep")}))},
        {name:t("Also another category", "同标其他类"),type:"bar",stack:"n",barMaxWidth:16,itemStyle:{color:c.color("series-shared")},data:order.map(code => ({value:shared[code],itemStyle:style(code, "series-shared")}))}
      ]}, true);
    chart.off("click");
    chart.on("click", p => {
      const code = order[p.dataIndex];
      select(state.code === code && !state.code2 ? {code: "", code2: ""} : {code, code2: ""});
      detail(host);
    });
    const n = rows.length;
    dataTable("d-categories", [t("Category", "类别"), t("Incidents", "事件"), t("Only this", "只标此类"), t("Share", "涉及率")],
      codes.map(code => ({key: code, selected: picked(code), cells: [code + " · " + names[code],
        String(only[code] + shared[code]), String(only[code]), n ? pct(only[code] + shared[code], n) + "%" : "—"]})),
      r => select(state.code === r.key && !state.code2 ? {code: "", code2: ""} : {code: r.key, code2: ""}));
  }

  function drawMatrix(rows) {
    const [host, chart] = chartFor("d-matrix");
    const matrix = Array.from(codes, () => new Uint32Array(codes.length));
    for (const row of rows) {
      const indices = [...new Set(row.codes)].map(code => codes.indexOf(code)).filter(i => i >= 0);
      for (const i of indices) for (const j of indices) matrix[i][j]++;
    }
    const data = [];
    codes.forEach((a, i) => codes.forEach((b, j) => data.push([j, i, matrix[i][j]])));
    const max = Math.max(1, ...data.filter(d => d[0] !== d[1]).map(d => d[2]));
    const c = colors(host);
    const chosen = (i, j) => state.code && ((codes[i] === state.code && codes[j] === (state.code2 || state.code)) ||
      (codes[j] === state.code && codes[i] === (state.code2 || state.code)));
    chart.setOption({textStyle:{color:c.color("text"),fontFamily:c.font},animation:false,
      grid:{containLabel:true,left:6,right:10,top:6,bottom:6},
      tooltip:{...tooltip(c),formatter:p => {
        const [j, i, v] = p.data.value || p.data;
        return codes[i] + (i === j ? "" : " × " + codes[j]) + ": " + v + t(" incidents", " 条事件") + "\n" + names[codes[i]] + (i === j ? "" : " + " + names[codes[j]]);
      }},
      xAxis:{...c.axis,type:"category",data:codes,position:"top",axisLabel:{...c.axis.axisLabel,rotate:host.clientWidth < 500 ? 90 : 45,interval:0},splitArea:{show:false}},
      yAxis:{...c.axis,type:"category",data:codes,inverse:true,axisLabel:{...c.axis.axisLabel,interval:0}},
      visualMap:{show:false,min:0,max,dimension:2,inRange:{color:[c.color("surface-sub"),c.color("series-a")]}},
      series:[{type:"heatmap",data:data.map(d => ({value:d,itemStyle: d[0] === d[1]
          ? {color:c.color("grid"),borderColor:chosen(d[1], d[0]) ? c.color("text") : c.color("surface"),borderWidth:chosen(d[1], d[0]) ? 2 : 1}
          : {borderColor:chosen(d[1], d[0]) ? c.color("text") : c.color("surface"),borderWidth:chosen(d[1], d[0]) ? 2 : 1}})),
        label:{show:host.clientWidth >= 500,color:c.color("text"),fontSize:12,textBorderColor:c.color("surface"),textBorderWidth:3,formatter:p => p.data.value[2] || ""}}]}, true);
    chart.off("click");
    chart.on("click", p => {
      const [j, i] = p.data.value;
      const a = codes[i], b = i === j ? "" : codes[j];
      select(state.code === a && state.code2 === b ? {code: "", code2: ""} : {code: a, code2: b});
      detail(host);
    });
    const pairs = [];
    codes.forEach((a, i) => codes.forEach((b, j) => { if (j > i) { const v = matrix[i][j]; if (v) pairs.push([a, b, v]); } }));
    pairs.sort((x, y) => y[2] - x[2] || (x[0] + x[1]).localeCompare(y[0] + y[1]));
    dataTable("d-matrix", [t("Pair", "类别组合"), t("Incidents with both", "同时带两标签的事件")],
      pairs.map(([a, b, v]) => ({a, b, selected: state.code === a && state.code2 === b, cells: [a + " × " + b, String(v)]})),
      r => select(state.code === r.a && state.code2 === r.b ? {code: "", code2: ""} : {code: r.a, code2: r.b}));
  }

  function drawComp() {
    const [host, chart] = chartFor("d-comp");
    const pairs = [...comp.pairs].sort((a, b) => a.a_share - b.a_share);
    const c = colors(host);
    chart.setOption({textStyle:{color:c.color("text"),fontFamily:c.font},animation:false,
      grid:{containLabel:true,left:6,right:16,top:28,bottom:6},
      legend:{top:0,left:0,textStyle:{color:c.color("text-secondary")},itemWidth:12,itemHeight:10},
      tooltip:{...tooltip(c),formatter:p => {
        const r = pairs[p.dataIndex];
        return r.code + " · " + names[r.code] + "\n" + p.seriesName + ": " + p.value + "%" + (p.seriesIndex === 0 ? " (" + r.a_k + " / " + total + ")" : "");
      }},
      xAxis:{...c.axis,type:"value",axisLabel:{...c.axis.axisLabel,formatter:"{value}%"}},
      yAxis:{...c.axis,type:"category",data:pairs.map(p => p.code)},
      series:[
        {name:t(`Incidents (n=${total})`, `收录事件（n=${total}）`),type:"bar",barMaxWidth:14,data:pairs.map(p => p.a_share),itemStyle:{color:c.color("series-a")}},
        {name:t("Non-benign test rows", "非良性测试行"),type:"bar",barMaxWidth:14,data:pairs.map(p => p.b_share),itemStyle:{color:c.color("series-b")}}
      ]}, true);
    chart.off("click");
    chart.on("click", p => compDetail(host, pairs[p.dataIndex]));
    dataTable("d-comp", [t("Category", "类别"), t("Incidents", "事件"), t("Test rows", "测试行"), t("Synthetic labels", "合成标签")],
      pairs.map(p => ({cells: [p.code + " · " + names[p.code], `${p.a_k} · ${p.a_share}%`, p.b_share + "%",
        p.b_types.map(attack).join(", ")], pair:p})), r => compDetail(host, r.pair));
  }

  // 2026-12-18: comparison chart click shows both sides of the category (the chart ignores filters).
  function compDetail(host, r) {
    window.bzDetail.open(host, r.code + " · " + names[r.code], [
      [t("Recorded incidents", "收录事件"), `${r.a_k} / ${total} · ${r.a_share}%`],
      [t("Non-benign test scenarios", "非良性测试场景"), r.b_share + "%"],
      [t("Matching synthetic labels", "对应的合成标签"), r.b_types.map(attack).join(", ")]
    ], [[t("Filter the dashboard to this category", "按此类别筛选看板"), "?code=" + encodeURIComponent(r.code)]]);
  }
  // 2026-12-18: after a chart click, summarize the current selection under that chart.
  function detail(host) {
    if (!state.month && !state.code) { window.bzDetail.close(); return; }
    const rows = visibleRows, n = rows.length;
    const title = [state.month, state.code && (state.code + (state.code2 ? " × " + state.code2 : " · " + names[state.code]))].filter(Boolean).join(" · ");
    const k = rows.filter(r => r.real_harm === "true").length;
    const c = counts(rows);
    const others = codes.filter(x => x !== state.code && x !== state.code2 && c[x]).sort((a, b) => c[b] - c[a]).slice(0, 3);
    const latest = rows[0]; // Cases are ordered newest first.
    const facts = [
      [t("Incidents", "事件"), `${n} / ${total}` + (n ? ` · ${pct(n, total)}%` : "")],
      [t("Marked harmful", "确认危害"), n ? `${k} / ${n} · ${pct(k, n)}%` : "—"],
      [t("Disputed", "有争议"), String(rows.filter(r => r.disputed).length)]];
    if (others.length) facts.push([t("Often labeled with", "常同时标为"), others.map(x => `${x} ${c[x]}`).join(" · ")]);
    if (latest) facts.push([t("Most recent", "最近一条"), (latest.date || "") + " · " + latest.title]);
    window.bzDetail.open(host, title, facts, [[t("Show these records", "查看这些记录"), "#d-cases"]]);
  }

  // ---- table ----
  function caseRow(r) {
    const ref = r.citation;
    const tr = element("tr");
    tr.dataset.caseId = r.incident_id;
    tr.insertCell().textContent = r.date;
    const title = tr.insertCell();
    const box = element("details");
    const uses = {observed:t("Documented activity","调查事实"), demo:t("Research demonstration","研究演示"),
      counterexample:t("Label counterexample","标签反例")};
    box.append(element("summary", ref ? ref.name + " · " + uses[ref.kind] : r.title));
    box.append(element("p", ref ? t(ref.en, ref.zh) : r.summary));
    const meta = element("small", "ID " + r.incident_id + (ref ? " · " + t("Archive title: ", "档案原题：") + r.title : ""));
    box.append(meta);
    const links = element("p", undefined, "links");
    const urls = ref ? [ref.url, ...r.sources.filter(u => u !== ref.url)] : r.sources;
    urls.filter(u => /^https?:\/\//i.test(u)).forEach((u, i) => {
      const a = element("a", ref && i === 0 ? t("Cited source · ", "审定主引 · ") + ref.source : t("Source ", "出处 ") + (ref ? i : i + 1));
      a.href = u.replace(/^http:\/\/www\.news\.cn\//, "https://www.news.cn/"); a.target = "_blank"; a.rel = "noopener noreferrer";
      if (ref && i === 0) a.className = "reviewed-source";
      if (links.childNodes.length) links.append(" · ");
      links.append(a);
    });
    links.append(element("small", t(" · Archive records sharing the first URL: ", " · 同首链档案数：") + r.same_source_n));
    box.append(links);
    title.append(box);
    tr.insertCell().textContent = r.codes.join(", ");
    tr.insertCell().textContent = labels[r.severity] || r.severity;
    tr.insertCell().textContent = labels[r.real_harm] || r.real_harm;
    tr.insertCell().textContent = r.disputed ? t("Yes", "是") : "";
    return tr;
  }
  function drawTable(append = false) {
    const rows = visibleRows;
    const end = Math.min(rows.length, state.page * PAGE);
    const body = document.querySelector("#case-table tbody");
    const frag = document.createDocumentFragment();
    for (let i = append ? (state.page - 1) * PAGE : 0; i < end; i++) frag.append(caseRow(rows[i]));
    if (!rows.length) {
      const tr = element("tr"), td = tr.insertCell();
      td.colSpan = 6;
      td.textContent = t("No incidents match. Clear a selection to widen the view.", "没有符合条件的事件。清除部分条件可扩大范围。");
      frag.append(tr);
    }
    if (append) body.append(frag);
    else body.replaceChildren(frag);
    byId("more").hidden = end >= rows.length;
    byId("more").textContent = t(`Show more (${end} of ${rows.length})`, `显示更多（${end} / ${rows.length}）`);
  }

  // ---- chips and orchestration ----
  function chips() {
    const box = byId("chips");
    const list = [];
    if (state.month) list.push([t("Month ", "月份 ") + state.month, {month: ""}]);
    if (state.code) list.push([t("Category ", "类别 ") + state.code + (state.code2 ? " × " + state.code2 : ""), {code: "", code2: ""}]);
    box.replaceChildren(...list.map(([text, patch]) => {
      const b = element("button", text + " ✕", "chip");
      b.type = "button";
      b.setAttribute("aria-label", t("Remove ", "移除 ") + text);
      b.onclick = () => { select(patch); byId("clear").focus(); };
      return b;
    }));
  }
  function render() {
    window.bzDetail.close();
    updateCharts();
    const rows = visibleRows;
    byId("count").textContent = rows.length + " / " + total + t(" incidents", " 条事件");
    kpis(rows);
    chips();
    drawTable();
  }
  function select(patch) {
    Object.assign(state, patch, {page: 1});
    if (!state.code) state.code2 = "";
    save();
    render();
  }
  drawComp(); // Fixed snapshot, independent of selections.
  restore();
  for (const key of fields) byId(key).addEventListener("input", () => { state.page = 1; save(); render(); });
  byId("clear").onclick = () => {
    for (const key of fields) { const f = byId(key); f.type === "checkbox" ? f.checked = false : f.value = ""; }
    select({month: "", code: "", code2: ""});
  };
  byId("more").onclick = () => {
    const next = state.page * PAGE;
    state.page++;
    drawTable(true);
    document.querySelectorAll("#case-table summary")[next]?.focus();
  };
  window.addEventListener("bartizane-theme", () => { updateCharts(); drawComp(); });
  window.addEventListener("pageshow", e => { if (e.persisted) { restore(); render(); } });
  window.addEventListener("resize", () => charts.forEach(chart => chart.resize()));
  render();
}
start().catch(err => {
  byId("count").textContent = "";
  const retry = element("button", t("Retry", "重试"));
  retry.onclick = () => location.reload();
  byId("error").replaceChildren(t("Dashboard could not load: ", "看板加载失败：") + err.message + " ", retry);
});
