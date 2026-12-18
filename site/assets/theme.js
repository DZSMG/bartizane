// Set the effective theme before the first paint. The preference spans both locales.
(() => {
  const system = matchMedia("(prefers-color-scheme: dark)");
  const storageKey = "bartizane-theme";
  let choice = "system";
  function read() {
    try { choice = localStorage.getItem(storageKey) || "system"; } catch {}
    if (!["light", "dark", "system"].includes(choice)) choice = "system";
  }
  function apply(printing = false) {
    document.documentElement.dataset.theme = printing ? "light" :
      (choice === "system" ? (system.matches ? "dark" : "light") : choice);
    const input = document.getElementById("theme");
    if (input) input.value = choice;
    window.dispatchEvent(new Event("bartizane-theme"));
  }
  window.syncReportLinks = () => {
    for (const link of document.querySelectorAll("nav a, #peer, a[data-preserve]")) {
      const url = new URL(link.href);
      url.search = location.search;
      if (link.id === "peer") url.hash = location.hash;
      link.href = url.href;
    }
  };
  window.addEventListener("hashchange", window.syncReportLinks);
  read();
  apply();
  document.addEventListener("DOMContentLoaded", () => {
    const input = document.getElementById("theme");
    window.syncReportLinks();
    for (const region of document.querySelectorAll(".methodology .overflow")) {
      const hint = document.createElement("p");
      hint.className = "scroll-hint";
      hint.textContent = document.documentElement.lang === "en"
        ? "Scroll sideways to see all columns →" : "左右滑动查看完整表格 →";
      region.before(hint);
      new ResizeObserver(() => {
        hint.hidden = region.scrollWidth <= region.clientWidth + 1;
      }).observe(region);
    }
    if (!input) return;
    input.value = choice;
    input.addEventListener("change", () => {
      choice = input.value;
      try { localStorage.setItem(storageKey, choice); } catch {}
      apply();
    });
  });
  system.addEventListener("change", () => apply());
  window.addEventListener("storage", () => { read(); apply(); });
  window.addEventListener("pageshow", () => { read(); apply(); });
  window.addEventListener("beforeprint", () => apply(true));
  window.addEventListener("afterprint", () => apply());
})();
