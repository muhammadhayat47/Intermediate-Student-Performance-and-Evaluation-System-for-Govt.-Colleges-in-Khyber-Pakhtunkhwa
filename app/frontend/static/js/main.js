// Mobile sidebar toggle
document.addEventListener("DOMContentLoaded", () => {
  const toggle = document.getElementById("sidebarToggle");
  const sidebar = document.getElementById("sidebar");
  if (toggle && sidebar) {
    toggle.addEventListener("click", () => sidebar.classList.toggle("open"));
    document.addEventListener("click", (e) => {
      if (
        sidebar.classList.contains("open") &&
        !sidebar.contains(e.target) &&
        !toggle.contains(e.target)
      ) {
        sidebar.classList.remove("open");
      }
    });
  }

  // Smoothly reveal the prediction result panel + scroll it into view
  const result = document.querySelector(".result-panel");
  if (result) {
    result.scrollIntoView({ behavior: "smooth", block: "start" });
  }
});
