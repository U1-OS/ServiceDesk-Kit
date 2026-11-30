/* Runs before the stylesheet paints so the saved theme never flashes. Warm light + left sidebar are defaults. */
(function () {
  var theme = "light", pal = "", navLayout = "left";
  try {
    theme = localStorage.getItem("kit-theme") || "light";
    pal = localStorage.getItem("kit-palette") || "";
    navLayout = localStorage.getItem("kit-nav-layout") || "left";
  } catch (e) { /* private mode */ }
  document.documentElement.dataset.theme = theme === "dark" ? "dark" : "light";
  document.documentElement.dataset.navLayout = navLayout === "top" ? "top" : "left";
  if (pal) document.documentElement.dataset.palette = pal;
})();
