/* Runs before the stylesheet paints so the saved theme never flashes. Dark is the default. */
(function () {
  var theme = "dark";
  try { theme = localStorage.getItem("kit-theme") || "dark"; } catch (e) { /* private mode */ }
  document.documentElement.dataset.theme = theme === "light" ? "light" : "dark";
})();
