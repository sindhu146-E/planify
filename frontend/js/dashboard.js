/**
 * Planify Dashboard Controller
 */
document.addEventListener("DOMContentLoaded", async () => {
  const user = await Planify.initProtectedPage({
    mountShell: true,
    active: "dashboard",
    title: "Dashboard",
  });
  if (!user) return;

  const welcomeHeading = document.getElementById("welcome-heading");
  const todayLabel = document.getElementById("today-date-label");
  if (welcomeHeading) {
    welcomeHeading.textContent = `Welcome back, ${user.name}!`;
  }
  if (todayLabel) {
    todayLabel.textContent = Planify.formatDate(Planify.getLocalTodayStr());
  }

  document.getElementById("quick-add-btn")?.addEventListener("click", () => {
    Planify.openEventFormModal({ onSaved: loadDashboard });
  });

  async function toggleStatus(ev) {
    const nextStatus = ev.status === "completed" ? "upcoming" : "completed";
    try {
      await Planify.apiFetch(`/api/events/${ev.id}`, {
        method: "PUT",
        body: JSON.stringify({ status: nextStatus }),
      });
      Planify.showToast(
        nextStatus === "completed" ? "Event marked as completed." : "Event moved back to upcoming.",
        "success"
      );
      Planify.loadNotifications();
      await loadDashboard();
    } catch (err) {
      Planify.showToast(err.message || "Could not update event status.", "error");
    }
  }

  function bindEventRowActions(container, events) {
    const eventMap = new Map(events.map((e) => [String(e.id), e]));

    container.querySelectorAll("[data-action='view']").forEach((btn) => {
      btn.addEventListener("click", () => {
        const ev = eventMap.get(btn.dataset.id);
        if (!ev) return;
        Planify.openEventDetailsModal(ev, {
          onEdit: (target) => Planify.openEventFormModal({ event: target, onSaved: loadDashboard }),
          onDelete: (target) => Planify.openDeleteConfirmModal(target, loadDashboard),
          onToggleStatus: toggleStatus,
        });
      });
    });

    container.querySelectorAll("[data-action='toggle']").forEach((btn) => {
      btn.addEventListener("click", () => {
        const ev = eventMap.get(btn.dataset.id);
        if (ev) toggleStatus(ev);
      });
    });
  }

  function renderCompactList(container, events, emptyTitle, emptyDesc, showCountdown = false) {
    if (!events || events.length === 0) {
      container.innerHTML = `
        <div class="empty-state" style="padding: 24px 12px;">
          <h3>${Planify.escapeHtml(emptyTitle)}</h3>
          <p style="margin-bottom: 0;">${Planify.escapeHtml(emptyDesc)}</p>
        </div>
      `;
      return;
    }

    container.innerHTML = events
      .map((ev) => {
        const isDone = ev.status === "completed";
        const rightTag = showCountdown
          ? `<span class="countdown-pill ${ev.is_overdue || ev.countdown_label === "Starting now" ? "urgent" : ev.is_soon ? "soon" : ""}">${Planify.escapeHtml(ev.countdown_label)}</span>`
          : `<span class="badge ${Planify.getCategoryBadgeClass(ev.category)}">${Planify.escapeHtml(ev.category)}</span>`;

        return `
          <div class="compact-event-item">
            <div class="compact-event-info">
              <div class="compact-event-title ${isDone ? "done" : ""}">${Planify.escapeHtml(ev.title)}</div>
              <div class="compact-event-sub">
                ${Planify.escapeHtml(Planify.formatDate(ev.event_date))} &middot; ${Planify.escapeHtml(Planify.formatTime(ev.event_time))}
                ${ev.location ? ` &middot; ${Planify.escapeHtml(ev.location)}` : ""}
              </div>
            </div>
            <div style="display:flex; align-items:center; gap:8px; flex-shrink:0;">
              ${rightTag}
              <button type="button" class="btn btn-ghost btn-sm" data-action="toggle" data-id="${ev.id}" title="${isDone ? "Mark upcoming" : "Mark completed"}">
                ${isDone ? "Undo" : "Done"}
              </button>
              <button type="button" class="btn btn-soft btn-sm" data-action="view" data-id="${ev.id}">Details</button>
            </div>
          </div>
        `;
      })
      .join("");

    bindEventRowActions(container, events);
  }

  async function loadDashboard() {
    try {
      const data = await Planify.apiFetch(
        `/api/dashboard?now=${encodeURIComponent(Planify.getLocalNowParam())}`
      );
      const stats = data.stats || {};
      document.getElementById("stat-total").textContent = stats.total_events ?? 0;
      document.getElementById("stat-upcoming").textContent = stats.upcoming_events ?? 0;
      document.getElementById("stat-completed").textContent = stats.completed_events ?? 0;
      document.getElementById("stat-today").textContent = stats.todays_events ?? 0;

      renderCompactList(
        document.getElementById("todays-events-list"),
        data.todays_events,
        "Nothing scheduled today",
        "Use Quick Add Event to schedule a task, meeting, or reminder for today."
      );

      renderCompactList(
        document.getElementById("recent-events-list"),
        data.recent_events,
        "No events created yet",
        "Your recently added events will appear here."
      );

      renderCompactList(
        document.getElementById("reminders-list"),
        data.reminders,
        "No upcoming reminders",
        "You have no pending events within the next 7 days.",
        true
      );
    } catch (err) {
      Planify.showToast(err.message || "Failed to load dashboard.", "error");
    }
  }

  window.addEventListener("planify:events-changed", loadDashboard);

  await loadDashboard();
});
