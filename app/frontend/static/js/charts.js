// Shared Chart.js defaults matching the dashboard's design tokens.
// Colours are read from the page's CSS variables, so charts follow the
// light / dark theme (see theme.js, which calls applyChartTheme on a switch).
function applyChartTheme() {
  if (!window.Chart) return;
  const css = getComputedStyle(document.documentElement);
  Chart.defaults.font.family = "'IBM Plex Sans', sans-serif";
  Chart.defaults.color = css.getPropertyValue("--ink-600").trim() || "#a6afc9";
  Chart.defaults.borderColor = css.getPropertyValue("--line").trim() || "#2a3454";
  if (Chart.instances) {
    Object.values(Chart.instances).forEach((chart) => chart.update());
  }
}
window.applyChartTheme = applyChartTheme;
applyChartTheme();

const PALETTE = {
  low: "#36c98b",
  medium: "#f59e42",
  high: "#f2645f",
  poor: "#f2645f",
  average: "#f59e42",
  good: "#3ec6d8",
  excellent: "#36c98b",
  ink: "#f4f6fc",
  inkLight: "#a4b0cf",
};

function buildDonut(canvasId, labels, values, colorMap) {
  const el = document.getElementById(canvasId);
  if (!el || !window.Chart) return;
  new Chart(el, {
    type: "doughnut",
    data: {
      labels,
      datasets: [
        {
          data: values,
          backgroundColor: labels.map((l) => colorMap[l.toLowerCase()] || "#46527a"),
          borderWidth: 0,
        },
      ],
    },
    options: {
      cutout: "68%",
      plugins: {
        legend: { position: "bottom", labels: { boxWidth: 10, padding: 16 } },
      },
    },
  });
}

function buildComparisonBar(canvasId, models, values, label, color) {
  const el = document.getElementById(canvasId);
  if (!el || !window.Chart) return;
  new Chart(el, {
    type: "bar",
    data: {
      labels: models,
      datasets: [{ label, data: values, backgroundColor: color, borderRadius: 2, maxBarThickness: 34 }],
    },
    options: {
      indexAxis: "y",
      plugins: { legend: { display: false } },
      scales: {
        x: {},
        y: { grid: { display: false } },
      },
    },
  });
}
