import {en, t, byId, charts, labels, attack, categoryNames, element, load} from "./charts.js";
// 2026-12-16 U9: case exploration lives on the dashboard. Forward old drill-through links there.
const moved = ["month", "code", "severity", "harm", "exclude", "q"];
function forward() {
  const params = new URLSearchParams(location.search);
  const hash = location.hash.slice(1);
  const keep = new URLSearchParams();
  for (const key of moved) if (params.get(key)) keep.set(key, params.get(key));
  // Only old exploration anchors forward. Navigation links carry the dashboard selection in the
  // query string without a hash; those stay here so the reader can open the evidence page.
  if (!["ev-trend", "ev-cat", "ev-cases"].includes(hash)) return false;
  location.replace("dashboard.html" + (keep.toString() ? "?" + keep : ""));
  return true;
}
async function start() {
  if (forward()) return;
  const [comp, behavior, kpi] = await Promise.all(["composition","b_behavior","kpis"].map(load));
  const redraw = new Map();
  // Each plot and its data table share the same ordered rows. The first row is drawn at the top.
  function plot(id, rows, {percent = false} = {}) {
    const host = byId(id);
    const chart = charts.get(id) || echarts.init(host, null, {renderer:"svg"});
    charts.set(id, chart);
    const unit = percent ? "%" : "";
    const categoryAxis = {type:"category",inverse:true,data:rows.map(row => row.label),
      axisLabel:{width:host.clientWidth < 500 ? 108 : 180,overflow:"truncate",interval:0}};
    const draw = () => {
      const styles = getComputedStyle(host);
      const color = name => styles.getPropertyValue("--bz-" + name).trim();
      const base = ["test-mix","behavior"].includes(id) ? "series-b" : "series-a";
      const axis = {axisLine:{lineStyle:{color:color("muted")}},axisTick:{show:false},
        axisLabel:{color:color("text-secondary"),fontSize:12},splitLine:{lineStyle:{color:color("grid")}}};
      chart.setOption({
        textStyle:{color:color("text"),fontFamily:styles.fontFamily},
        animation:false, grid:{containLabel:true,left:10,right:25,top:18,bottom:10},
        tooltip:{trigger:"item",renderMode:"richText",backgroundColor:color("surface-sub"),borderColor:color("muted"),textStyle:{color:color("text")},
          formatter:p => rows[p.dataIndex].label + ": " + p.value + unit + (rows[p.dataIndex].note ? "\n" + rows[p.dataIndex].note : "")},
        xAxis:{...axis,type:"value",axisLabel:{...axis.axisLabel,formatter:"{value}" + unit}},
        yAxis:{...axis,...categoryAxis,axisLabel:{...axis.axisLabel,...categoryAxis.axisLabel}},
        series:[{type:"bar",barMaxWidth:20,data:rows.map(r => ({value:r.value,itemStyle:{
          color:color(r.tone || base),
          decal:r.hatched ? {symbol:"rect",dashArrayY:[2,4],color:color("surface"),rotation:-Math.PI/4} : undefined
        }}))}]
      },true);
    };
    redraw.set(id,draw);
    draw();
    // 2026-12-18: click a bar for its details (detail.js).
    chart.off("click");
    chart.on("click",p => show(rows[p.dataIndex]));
    function show(r) {
      window.bzDetail.open(host,r.label,[[percent ? t("Share","占比") : t("Count","条数"),r.value + unit],...(r.facts || [])],r.links || []);
    }
    const table = element("table");
    const head = table.createTHead().insertRow();
    [host.getAttribute("aria-label"),percent ? "%" : t("Count","条数"),t("Notes","说明")].forEach(s => head.append(element("th",s)));
    const body = table.createTBody();
    for (const r of rows) {
      const tr = body.insertRow();
      const trigger = element("button",r.label);
      trigger.type = "button";
      trigger.setAttribute("aria-haspopup","dialog");
      trigger.onclick = () => show(r);
      tr.insertCell().append(trigger);
      tr.insertCell().textContent = r.value + unit;
      tr.insertCell().textContent = r.note || "";
    }
    byId(id + "-table").replaceChildren(table);
  }
  // U6: hatching marks only "under review"; categories outside the test scope are grey.
  const mark = status => ({hatched:status === "pending", tone:status === "out_of_scope" ? "muted" : undefined});
  const total = comp.b_side.reduce((s,b) => s + b.rows, 0);
  const desc = (a, b) => b.value - a.value || a.label.localeCompare(b.label);
  const statusNote = {comparable:t("A matching test category exists.","测试集里有对应类别。"),
    pending:t("A possible match is still under review.","可能的对应仍在核实中。"),
    out_of_scope:t("The test set has no matching category.","测试集没有对应类别。")};
  plot("archive-mix",comp.a_side.map(r => ({label:r.code,value:r.incident_share,
    note:(categoryNames[r.code] && !en ? categoryNames[r.code] + " · " : "") + labels[r.map_status] + " · " + r.incident_k + "/" + kpi.incident_n,...mark(r.map_status),
    facts:[[t("Incidents","事件"),r.incident_k + " / " + kpi.incident_n],[t("Test coverage","测试覆盖"),labels[r.map_status] + " · " + statusNote[r.map_status]]],
    links:[[t("See these incidents on the dashboard","在看板中查看这些事件"),"dashboard.html?code=" + encodeURIComponent(r.code)]]})).sort(desc),{percent:true});
  plot("test-mix",comp.b_side.map(r => ({label:attack(r.attack_type),value:r.share,
    note:labels[r.map_status] + " · " + r.rows + "/" + total,...mark(r.map_status),
    facts:[[t("Test scenarios","测试场景"),r.rows.toLocaleString() + " / " + total.toLocaleString()],[t("Archive match","档案对应"),labels[r.map_status] + " · " + statusNote[r.map_status]]],
    links:[[t("How categories were matched","类别如何对应"),"methodology.html#mapping"]]})).sort(desc),{percent:true});
  plot("behavior",behavior.map(r => ({label:attack(r.attack_type),value:r.attack_success_rate,
    note:"n=" + r.rows + " · " + r.templates + t(" templates"," 个模板"),tone:r.is_benign ? "muted" : "series-b",
    facts:[[t("Scenarios","场景数"),r.rows.toLocaleString()],[t("Templates","模板数"),String(r.templates)],
      [t("Reading","解读"),r.is_benign ? t("Benign scenarios: a success label here is not an attack.","良性场景：这里的成功不代表攻击。") : t("Share of synthetic attacks labeled successful.","被标为成功的合成攻击占比。")]]})).sort(desc),{percent:true});
  window.syncReportLinks();
  window.addEventListener("bartizane-theme",() => redraw.forEach(render => render()));
  window.addEventListener("resize",() => charts.forEach(chart => chart.resize()));
}
start().catch(err => {
  const retry = element("button",t("Retry","重试"));
  retry.onclick = () => location.reload();
  byId("error").replaceChildren(t("Evidence could not load: ","证据加载失败：") + err.message + " ",retry);
});
