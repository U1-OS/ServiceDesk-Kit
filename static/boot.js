/* Runs before the stylesheet paints so the saved theme never flashes. Warm light is the default. */
(function () {
  var theme = "light", pal = "";
  try { theme = localStorage.getItem("kit-theme") || "light"; pal = localStorage.getItem("kit-palette") || ""; } catch (e) { /* private mode */ }
  document.documentElement.dataset.theme = theme === "dark" ? "dark" : "light";
  if (pal) document.documentElement.dataset.palette = pal;
})();
