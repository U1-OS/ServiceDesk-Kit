/* Runs before the stylesheet paints so the saved theme never flashes. Warm light is the default. */
(function () {
  var theme = "light";
  try { theme = localStorage.getItem("kit-theme") || "light"; } catch (e) { /* private mode */ }
  document.documentElement.dataset.theme = theme === "dark" ? "dark" : "light";
})();
