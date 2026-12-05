// Offline FAQ chat widget — talks to the local /api/chat endpoint only.
document.addEventListener("DOMContentLoaded", () => {
  const toggle = document.getElementById("chatToggle");
  const panel = document.getElementById("chatPanel");
  const closeBtn = document.getElementById("chatClose");
  const form = document.getElementById("chatForm");
  const input = document.getElementById("chatInput");
  const messages = document.getElementById("chatMessages");

  if (!toggle || !panel || !form) return;

  const open = () => {
    panel.classList.add("open");
    toggle.classList.add("hidden");
    input.focus();
  };
  const close = () => {
    panel.classList.remove("open");
    toggle.classList.remove("hidden");
  };

  toggle.addEventListener("click", open);
  closeBtn.addEventListener("click", close);

  function addBubble(text, who) {
    const el = document.createElement("div");
    el.className = "chat-bubble chat-bubble-" + who;
    el.textContent = text;
    el.style.whiteSpace = "pre-line";
    messages.appendChild(el);
    messages.scrollTop = messages.scrollHeight;
  }

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const text = input.value.trim();
    if (!text) return;
    addBubble(text, "user");
    input.value = "";
    input.disabled = true;

    try {
      const res = await fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: text }),
      });
      const data = await res.json();
      addBubble(data.reply || "Sorry, something went wrong.", "bot");
    } catch (err) {
      addBubble("Couldn't reach the server. Is the Flask app still running?", "bot");
    } finally {
      input.disabled = false;
      input.focus();
    }
  });
});
