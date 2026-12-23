// Run against the Pages subpath. External case links are intercepted, never fetched.
const assert = require("node:assert/strict");
const fs = require("node:fs/promises");
const http = require("node:http");
const path = require("node:path");
const { chromium } = require("playwright");

const root = path.resolve(__dirname, "../site/_site");
const prefix = "/bartizane/";
const mime = {".js":"text/javascript", ".css":"text/css", ".html":"text/html",
  ".woff2":"font/woff2", ".json":"application/json", ".pdf":"application/pdf"};
const server = http.createServer(async (req,res) => {
  try {
    const url = new URL(req.url, "http://localhost");
    const name = url.pathname.slice(prefix.length);
    if (!url.pathname.startsWith(prefix) || !/^[\w./-]+$/.test(name) || name.includes(".."))
      throw Error("Invalid path");
    const data = await fs.readFile(path.join(root, name));
    res.writeHead(200, {"Content-Type":mime[path.extname(name)]});
    res.end(data);
  } catch { res.writeHead(404).end(); }
});

async function filter(page, lang) {
  const shown = n => page.locator("#kpi-n strong").filter({hasText:new RegExp("^"+n+"$")})
    .waitFor({state:"visible"});
  await shown(162);
  await page.locator("#d-monthly-panel summary").click();
  await page.locator("#d-monthly-table").getByRole("button",{name:"2026-09",exact:true}).press("Enter");
  await shown(32);
  await page.locator("#d-categories-panel summary").click();
  await page.locator("#d-categories-table button").filter({hasText:/^CRED ·/}).click();
  await shown(9);
  const rows = page.locator("[data-case-id]");
  assert.equal(await rows.count(),9);
  await rows.first().locator("summary").click();
  const link = rows.first().locator(".links a").first();
  const href = await link.getAttribute("href");
  assert.match(href,/^https?:\/\//);
  await page.context().route(href, route => route.fulfill({body:"source stub",contentType:"text/html"}));
  const [opened] = await Promise.all([page.waitForEvent("popup"),link.click()]);
  await opened.waitForLoadState();
  assert.equal(opened.url(),href);
  await opened.close();
  await page.locator("#peer").click();
  await page.waitForURL(new RegExp("/"+(lang==="en"?"zh":"en")+"/dashboard.html"));
  await shown(9);
  await page.locator("#clear").click();
  await shown(162);
}

async function main() {
  let base = process.env.BARTIZANE_BASE_URL;
  if (!base) {
    await new Promise(resolve => server.listen(0,"127.0.0.1",resolve));
    base = "http://127.0.0.1:"+server.address().port+prefix;
  }
  const browser = await chromium.launch();
  const errors = [], scans = [];
  try {
    const page = await browser.newPage();
    page.setDefaultTimeout(base.startsWith("https") ? 20000 : 8000);
    page.on("pageerror", e => errors.push(e.message));
    page.on("console", msg => {if(msg.type()==="error") errors.push(msg.text());});
    page.on("response", r => {if(r.status()>=400) errors.push(r.url());});
    for (const lang of ["en","zh"]) {
      for (const width of [1440,390]) {
        await page.setViewportSize({width,height:950});
        await page.goto(base+lang+"/dashboard.html");
        await filter(page,lang);
        console.log(lang,width,"162 -> 32 -> 9 -> source -> switch -> 162");
      }
      if (process.argv.includes("--smoke")) continue;
      for (const kind of ["dashboard","index","evidence","methodology"]) {
        await page.goto(base+lang+"/"+kind+".html");
        await page.addScriptTag({path:require.resolve("axe-core/axe.min.js")});
        await page.evaluate(()=>document.querySelectorAll("details").forEach(d=>d.open=true));
        for (const width of [1440,390]) {
          await page.setViewportSize({width,height:950});
          await page.evaluate(()=>document.fonts.ready);
          const result = await page.evaluate(async () => {
            const {violations,incomplete} = await axe.run({runOnly:{type:"tag",
              values:["wcag2a","wcag2aa","wcag21a","wcag21aa","wcag22aa"]}});
            return {violations,incomplete,overflow:document.documentElement.scrollWidth-innerWidth};
          });
          scans.push({lang,kind,width,...result});
        }
      }
    }
    assert.deepEqual(errors,[]);
    for (const s of scans) {
      assert.ok(s.overflow<=1, [s.lang,s.kind,s.width,s.overflow].join(" "));
      assert.deepEqual(s.violations.filter(v=>["critical","serious"].includes(v.impact)).map(v=>v.id),[]);
    }
    console.log("PASS",scans.length,"accessibility scans");
  } finally {
    await browser.close();
    await fs.writeFile(process.env.BARTIZANE_TEST_REPORT || path.join(__dirname,"browser-results.json"),
      JSON.stringify({scans,errors},null,2));
  }
}
main().catch(e=>{console.error(e); process.exitCode=1;}).finally(()=>server.close());
