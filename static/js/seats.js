// Task 5: Live Seat Availability Polling, Multi-Seat Selection, Ripple Animation & 2-Minute Hold Timer
(function () {
  const container = document.getElementById("seat-app");
  if (!container) return;

  // Trigger smooth theater curtain opening animation on page arrival
  const curtain = document.getElementById("theater-entry");
  if (curtain) {
    curtain.classList.add("playing");
    setTimeout(() => curtain.classList.add("open"), 160);
    setTimeout(() => curtain.classList.remove("playing", "open"), 760);
  }

  const availabilityUrl = container.dataset.availabilityUrl;
  const seatButtons = Array.from(document.querySelectorAll(".seat-btn"));
  const selectedIdsInput = document.getElementById("seat-ids-csv");
  const selectedSummary = document.getElementById("selected-summary");
  const selectedTotal = document.getElementById("selected-total");
  const reserveBtn = document.getElementById("reserve-btn");
  const timerEl = document.getElementById("hold-timer");

  let selectedIds = new Set();
  let remainingSeconds = parseInt(container.dataset.remainingSeconds || "0", 10);

  seatButtons.forEach((btn) => {
    if (btn.classList.contains("selected")) {
      selectedIds.add(btn.dataset.seatId);
    }
    btn.addEventListener("click", () => {
      if (btn.classList.contains("booked") || btn.classList.contains("reserved")) return;
      const sid = btn.dataset.seatId;
      if (selectedIds.has(sid)) {
        selectedIds.delete(sid);
        btn.classList.remove("selected");
        btn.classList.add("available");
      } else {
        if (selectedIds.size >= 10) {
          alert("You can select up to 10 seats per booking.");
          return;
        }
        selectedIds.add(sid);
        btn.classList.remove("available");
        btn.classList.add("selected");
        const ring = document.createElement("span");
        ring.className = "seat-ripple";
        btn.appendChild(ring);
        setTimeout(() => ring.remove(), 400);
      }
      updateSummary();
    });
  });

  function updateSummary() {
    const chosen = seatButtons.filter((b) => selectedIds.has(b.dataset.seatId));
    const labels = chosen.map((b) => b.dataset.seatLabel);
    const total = chosen.reduce((acc, b) => acc + parseFloat(b.dataset.seatPrice || "0"), 0);
    if (selectedIdsInput) selectedIdsInput.value = Array.from(selectedIds).join(",");
    if (selectedSummary) selectedSummary.textContent = labels.length ? labels.join(", ") : "None selected";
    if (selectedTotal) selectedTotal.textContent = `₹${total.toFixed(2)}`;
    if (reserveBtn) reserveBtn.disabled = labels.length === 0;
  }

  function renderTimer() {
    if (!timerEl) return;
    if (remainingSeconds <= 0) {
      timerEl.textContent = "No active lock";
      timerEl.className = "badge bg-secondary";
      return;
    }
    const mins = Math.floor(remainingSeconds / 60);
    const secs = remainingSeconds % 60;
    timerEl.textContent = `Hold expires in ${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}`;
    timerEl.className = remainingSeconds <= 30 ? "badge bg-danger" : "badge bg-warning text-dark";
  }

  async function pollAvailability() {
    if (!availabilityUrl) return;
    try {
      const res = await fetch(availabilityUrl, { headers: { "X-Requested-With": "XMLHttpRequest" } });
      if (!res.ok) return;
      const data = await res.json();
      const states = data.states || {};
      seatButtons.forEach((btn) => {
        const sid = btn.dataset.seatId;
        const remoteState = states[sid];
        if (!remoteState) return;
        if (remoteState === "booked" || remoteState === "reserved") {
          selectedIds.delete(sid);
          btn.className = `seat-btn ${remoteState}`;
          btn.disabled = true;
        } else if (remoteState === "selected") {
          btn.className = "seat-btn selected";
          btn.disabled = false;
        } else {
          btn.disabled = false;
          if (!selectedIds.has(sid)) btn.className = "seat-btn available";
        }
      });
      if (typeof data.remaining_seconds === "number") remainingSeconds = data.remaining_seconds;
      updateSummary();
      renderTimer();
    } catch (_) {}
  }

  updateSummary();
  renderTimer();
  setInterval(() => {
    if (remainingSeconds > 0) {
      remainingSeconds -= 1;
      renderTimer();
    }
  }, 1000);
  setInterval(pollAvailability, 5000);
})();
