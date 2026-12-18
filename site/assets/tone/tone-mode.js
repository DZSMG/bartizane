// Mirror the site's theme choice (data-theme) onto Tone UI's token switch (data-tone-mode).
// Registered before page scripts, so charts redrawn on "bartizane-theme" read the new tokens.
(() => {
  const root = document.documentElement;
  const sync = () => root.setAttribute("data-tone-mode", root.dataset.theme === "dark" ? "dark" : "light");
  sync();
  window.addEventListener("bartizane-theme", sync);
})();
