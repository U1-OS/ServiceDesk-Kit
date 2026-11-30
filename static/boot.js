/* Runs before the stylesheet paints so the saved theme never flashes. Warm light + left sidebar are defaults. */
(function () {
  var mode = "light", pal = "", navLayout = "left";
  try {
    mode = localStorage.getItem("kit-theme-mode") || localStorage.getItem("kit-theme") || "light";
    pal = localStorage.getItem("kit-palette") || "";
    navLayout = localStorage.getItem("kit-nav-layout") || "left";
  } catch (e) { /* private mode */ }
  var resolved = mode;
  if (mode === "system") {
    try {
      resolved = window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
    } catch (e) { resolved = "light"; }
  }
  if (resolved !== "dark" && resolved !== "midnight") resolved = "light";
  document.documentElement.dataset.themeMode = (mode === "light" || mode === "dark" || mode === "midnight" || mode === "system") ? mode : "light";
  document.documentElement.dataset.theme = resolved;
  document.documentElement.dataset.navLayout = navLayout === "top" ? "top" : "left";
  if (pal) document.documentElement.dataset.palette = pal;
})();
