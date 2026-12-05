// Light / dark theme switch.
// The saved choice is applied by a tiny inline script in each page's <head>
// (so there is no flash of the wrong theme); this file wires up the buttons,
// remembers the choice, and re-colours any charts.
(function () {
  var root = document.documentElement;

  function current() {
    return root.getAttribute("data-theme") === "light" ? "light" : "dark";
  }

  function syncButtons(theme) {
    document.querySelectorAll("[data-theme-option]").forEach(function (btn) {
      var on = btn.getAttribute("data-theme-option") === theme;
      btn.setAttribute("aria-pressed", on ? "true" : "false");
      btn.classList.toggle("active", on);
    });
  }

  function setTheme(theme) {
    root.setAttribute("data-theme", theme);
    try {
      localStorage.setItem("theme", theme);
    } catch (e) {
      /* private mode: the choice just won't be remembered */
    }
    syncButtons(theme);
    if (window.applyChartTheme) window.applyChartTheme();
  }

  document.addEventListener("DOMContentLoaded", function () {
    document.querySelectorAll("[data-theme-option]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        setTheme(btn.getAttribute("data-theme-option"));
      });
    });
    syncButtons(current());
  });
})();
