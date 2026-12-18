"use strict";
// Chart detail popover (2026-12-18). Opens below the clicked chart inside its own panel, so it never
// covers other charts. Non-modal: Esc or × closes it and focus returns to where it was.
window.bzDetail = (() => {
  let box = null;
  const zh = document.documentElement.lang !== "en";
  function close() {
    if (!box) return;
    const back = box._return;
    box.remove();
    box = null;
    if (back && document.contains(back)) back.focus({preventScroll: true});
  }
  document.addEventListener("keydown", e => { if (e.key === "Escape") close(); });
  function open(host, title, rows, links = []) {
    close();
    box = document.createElement("div");
    box.className = "detail-pop";
    box.setAttribute("role", "dialog");
    box.setAttribute("aria-label", title);
    const head = document.createElement("div");
    head.className = "detail-head";
    const h = document.createElement("strong");
    h.textContent = title;
    const x = document.createElement("button");
    x.type = "button";
    x.className = "detail-close";
    x.textContent = "×";
    x.setAttribute("aria-label", zh ? "关闭详情" : "Close details");
    x.onclick = close;
    head.append(h, x);
    const dl = document.createElement("dl");
    for (const [k, v] of rows) {
      const dt = document.createElement("dt"), dd = document.createElement("dd");
      dt.textContent = k;
      dd.textContent = v;
      dl.append(dt, dd);
    }
    box.append(head, dl);
    if (links.length) {
      const p = document.createElement("p");
      for (const [text, href] of links) {
        const a = document.createElement("a");
        a.textContent = text + " →";
        a.href = href;
        p.append(a, " ");
      }
      box.append(p);
    }
    box._return = document.activeElement;
    dl.id = "detail-values";
    box.setAttribute("aria-describedby",dl.id);
    host.after(box);
    x.focus();
  }
  return {open, close};
})();
