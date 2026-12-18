/**
 * Planify Events Controller (My Events list/filter/CRUD + Standalone Add/Edit Event page)
 */
document.addEventListener("DOMContentLoaded", async () => {
  const isStandaloneAdd = Boolean(document.getElementById("standalone-event-form"));
  const user = await Planify.initProtectedPage({
    mountShell: true,
    active: isStandaloneAdd ? "add-event" : "events",
    title: isStandaloneAdd ? "Add Event" : "My Events",
  });
  if (!user) return;

  if (isStandaloneAdd) {
    await initStandaloneEventPage();
  } else {
    await initEventsListPage();
  }
});

async function initStandaloneEventPage() {
  const form = document.getElementById("standalone-event-form");
  const alertEl = document.getElementById("add-event-alert");
  const submitBtn = document.getElementById("standalone-submit-btn");
  const pageTitle = document.getElementById("add-page-title");

  const params = new URLSearchParams(window.location.search);
  const editId = params.get("edit");
  const presetDate = params.get("date");

  if (editId) {
    pageTitle.textContent = "Edit Event";
    submitBtn.textContent = "Update Event";
    try {
      const data = await Planify.apiFetch(`/api/events/${editId}`);
      const ev = data.event;
      form.elements.namedItem("title").value = ev.title || "";
      form.elements.namedItem("category").value = ev.category || "Personal";
      form.elements.namedItem("event_date").value = ev.event_date || "";
      form.elements.namedItem("event_time").value = ev.event_time || "";
      form.elements.namedItem("location").value = ev.location || "";
      form.elements.namedItem("description").value = ev.description || "";
    } catch (err) {
      Planify.showAlert(alertEl, err.message || "Could not load event for editing.", "error");
    }
  } else {
    const settings = Planify.getUserSettings();
    form.elements.namedItem("category").value = settings.default_category || "Personal";
    form.elements.namedItem("event_date").value = presetDate || Planify.getLocalTodayStr();
    form.elements.namedItem("event_time").value = "09:00";
  }

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    Planify.hideAlert(alertEl);
    Planify.setFieldErrors(form, {});

    const { payload, errors } = Planify.validateEventFields(form);
    if (Object.keys(errors).length > 0) {
      Planify.setFieldErrors(form, errors);
      return;
    }

    submitBtn.disabled = true;
    submitBtn.textContent = editId ? "Updating..." : "Saving...";

    try {
      if (editId) {
        await Planify.apiFetch(`/api/events/${editId}`, {
          method: "PUT",
          body: JSON.stringify(payload),
        });
        Planify.showToast("Event updated successfully.", "success");
      } else {
        await Planify.apiFetch("/api/events", {
          method: "POST",
          body: JSON.stringify(payload),
        });
        Planify.showToast("Event created successfully.", "success");
      }
      window.location.href = "/events.html";
    } catch (err) {
      if (err.errors) Planify.setFieldErrors(form, err.errors);
      Planify.showAlert(alertEl, err.message || "Failed to save event.", "error");
      submitBtn.disabled = false;
      submitBtn.textContent = editId ? "Update Event" : "Save Event";
    }
  });
}

async function initEventsListPage() {
  const grid = document.getElementById("events-grid");
  const countLabel = document.getElementById("events-count-label");
  const searchInput = document.getElementById("filter-search");
  const categorySelect = document.getElementById("filter-category");
  const dateInput = document.getElementById("filter-date");
  const statusSelect = document.getElementById("filter-status");
  const sortSelect = document.getElementById("filter-sort");
  const resetBtn = document.getElementById("reset-filters-btn");
  const addBtn = document.getElementById("add-event-modal-btn");

  const params = new URLSearchParams(window.location.search);
  if (params.get("sort")) {
    sortSelect.value = params.get("sort");
  }

  let debounceTimer = null;

  addBtn.addEventListener("click", () => {
    Planify.openEventFormModal({ onSaved: loadEvents });
  });

  function scheduleLoad() {
    clearTimeout(debounceTimer);
    debounceTimer = setTimeout(loadEvents, 220);
  }

  searchInput.addEventListener("input", scheduleLoad);
  categorySelect.addEventListener("change", loadEvents);
  dateInput.addEventListener("change", loadEvents);
  statusSelect.addEventListener("change", loadEvents);
  sortSelect.addEventListener("change", loadEvents);

  resetBtn.addEventListener("click", () => {
    searchInput.value = "";
    categorySelect.value = "all";
    dateInput.value = "";
    statusSelect.value = "all";
    sortSelect.value = "upcoming";
    loadEvents();
  });

  async function toggleStatus(ev) {
    const nextStatus = ev.status === "completed" ? "upcoming" : "completed";
    try {
      await Planify.apiFetch(`/api/events/${ev.id}`, {
        method: "PUT",
        body: JSON.stringify({ status: nextStatus }),
      });
      Planify.showToast(
        nextStatus === "completed" ? "Event marked as completed." : "Event marked as upcoming.",
        "success"
      );
      Planify.loadNotifications();
      await loadEvents();
    } catch (err) {
      Planify.showToast(err.message || "Could not update status.", "error");
    }
  }

  function renderEvents(events) {
    countLabel.textContent = `Showing ${events.length} event${events.length === 1 ? "" : "s"}`;

    if (events.length === 0) {
      grid.innerHTML = `
        <div class="card empty-state" style="grid-column: 1 / -1;">
          <div class="empty-state-icon">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="4" width="18" height="18" rx="2"></rect><line x1="16" y1="2" x2="16" y2="6"></line><line x1="8" y1="2" x2="8" y2="6"></line><line x1="3" y1="10" x2="21" y2="10"></line></svg>
          </div>
          <h3>No events match your filters</h3>
          <p>Try clearing your search or filters, or create a new event to get started.</p>
          <button type="button" id="empty-add-btn" class="btn btn-primary">Create Event</button>
        </div>
      `;
      document.getElementById("empty-add-btn")?.addEventListener("click", () => {
        Planify.openEventFormModal({ onSaved: loadEvents });
      });
      return;
    }

    grid.innerHTML = events
      .map((ev) => {
        const isDone = ev.status === "completed";
        return `
          <article class="event-card ${isDone ? "completed" : ""}">
            <div class="event-card-top">
              <span class="badge ${Planify.getCategoryBadgeClass(ev.category)}">${Planify.escapeHtml(ev.category)}</span>
              <span class="badge ${isDone ? "badge-completed" : "badge-upcoming"}">${isDone ? "Completed" : "Upcoming"}</span>
            </div>
            <h3 class="event-title">${Planify.escapeHtml(ev.title)}</h3>
            <p class="event-desc">${ev.description ? Planify.escapeHtml(ev.description) : "No description provided."}</p>
            <div class="event-meta">
              <div class="event-meta-row">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="4" width="18" height="18" rx="2"></rect><line x1="16" y1="2" x2="16" y2="6"></line><line x1="8" y1="2" x2="8" y2="6"></line><line x1="3" y1="10" x2="21" y2="10"></line></svg>
                <span>${Planify.escapeHtml(Planify.formatDate(ev.event_date))} at ${Planify.escapeHtml(Planify.formatTime(ev.event_time))}</span>
              </div>
              <div class="event-meta-row">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 10c0 7-9 13-9 13s-9-6-9-13a9 9 0 0 1 18 0z"></path><circle cx="12" cy="10" r="3"></circle></svg>
                <span>${ev.location ? Planify.escapeHtml(ev.location) : "No location specified"}</span>
              </div>
            </div>
            <div class="event-card-actions">
              <button type="button" class="btn btn-sm ${isDone ? "btn-secondary" : "btn-soft"}" data-action="toggle" data-id="${ev.id}">
                ${isDone ? "Reopen" : "Complete"}
              </button>
              <div class="action-group">
                <button type="button" class="btn btn-ghost btn-sm" data-action="view" data-id="${ev.id}">View</button>
                <button type="button" class="btn btn-ghost btn-sm" data-action="edit" data-id="${ev.id}">Edit</button>
                <button type="button" class="btn btn-ghost btn-sm" style="color: var(--danger);" data-action="delete" data-id="${ev.id}">Delete</button>
              </div>
            </div>
          </article>
        `;
      })
      .join("");

    const eventMap = new Map(events.map((e) => [String(e.id), e]));

    grid.querySelectorAll("[data-action]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const ev = eventMap.get(btn.dataset.id);
        if (!ev) return;
        const action = btn.dataset.action;

        if (action === "view") {
          Planify.openEventDetailsModal(ev, {
            onEdit: (target) => Planify.openEventFormModal({ event: target, onSaved: loadEvents }),
            onDelete: (target) => Planify.openDeleteConfirmModal(target, loadEvents),
            onToggleStatus: toggleStatus,
          });
        } else if (action === "edit") {
          Planify.openEventFormModal({ event: ev, onSaved: loadEvents });
        } else if (action === "delete") {
          Planify.openDeleteConfirmModal(ev, loadEvents);
        } else if (action === "toggle") {
          toggleStatus(ev);
        }
      });
    });
  }

  async function loadEvents() {
    const query = new URLSearchParams();
    if (searchInput.value.trim()) query.set("search", searchInput.value.trim());
    if (categorySelect.value !== "all") query.set("category", categorySelect.value);
    if (dateInput.value) query.set("date", dateInput.value);
    if (statusSelect.value !== "all") query.set("status", statusSelect.value);
    query.set("sort", sortSelect.value);

    try {
      const data = await Planify.apiFetch(`/api/events?${query.toString()}`);
      renderEvents(data.events || []);

      const viewId = params.get("view");
      if (viewId) {
        const target = (data.events || []).find((e) => String(e.id) === String(viewId));
        if (target) {
          Planify.openEventDetailsModal(target, {
            onEdit: (t) => Planify.openEventFormModal({ event: t, onSaved: loadEvents }),
            onDelete: (t) => Planify.openDeleteConfirmModal(t, loadEvents),
            onToggleStatus: toggleStatus,
          });
        }
        params.delete("view");
      }
    } catch (err) {
      Planify.showToast(err.message || "Could not fetch events.", "error");
    }
  }

  window.addEventListener("planify:events-changed", loadEvents);

  await loadEvents();
}
