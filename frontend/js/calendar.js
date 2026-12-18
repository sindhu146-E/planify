/**
 * Planify Monthly Calendar Controller
 */
document.addEventListener("DOMContentLoaded", async () => {
  const user = await Planify.initProtectedPage({
    mountShell: true,
    active: "calendar",
    title: "Calendar",
  });
  if (!user) return;

  const todayStr = Planify.getLocalTodayStr();
  const now = new Date();
  let viewYear = now.getFullYear();
  let viewMonth = now.getMonth(); // 0-indexed
  let selectedDate = todayStr;
  let monthEvents = [];

  const monthYearEl = document.getElementById("calendar-month-year");
  const weekdaysEl = document.getElementById("calendar-weekdays");
  const gridEl = document.getElementById("calendar-grid");
  const selectedHeadingEl = document.getElementById("selected-date-heading");
  const selectedSubEl = document.getElementById("selected-date-sub");
  const selectedListEl = document.getElementById("selected-date-events");

  function pad(n) {
    return String(n).padStart(2, "0");
  }

  function toYmd(y, mZero, d) {
    return `${y}-${pad(mZero + 1)}-${pad(d)}`;
  }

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
      await loadMonth();
    } catch (err) {
      Planify.showToast(err.message || "Could not update status.", "error");
    }
  }

  function renderSelectedDatePanel(eventsByDate) {
    const dayEvents = eventsByDate.get(selectedDate) || [];
    selectedHeadingEl.textContent = Planify.formatDate(selectedDate);
    selectedSubEl.textContent = `${dayEvents.length} event${dayEvents.length === 1 ? "" : "s"} scheduled`;

    if (dayEvents.length === 0) {
      selectedListEl.innerHTML = `
        <div class="empty-state" style="padding: 24px 8px;">
          <h3>No events on this date</h3>
          <p style="margin-bottom: 12px;">Click "+ Add" above to schedule an event for ${Planify.escapeHtml(Planify.formatDate(selectedDate))}.</p>
        </div>
      `;
      return;
    }

    selectedListEl.innerHTML = dayEvents
      .map((ev) => {
        const isDone = ev.status === "completed";
        return `
          <div class="compact-event-item">
            <div class="compact-event-info">
              <div class="compact-event-title ${isDone ? "done" : ""}">${Planify.escapeHtml(ev.title)}</div>
              <div class="compact-event-sub">
                ${Planify.escapeHtml(Planify.formatTime(ev.event_time))}
                ${ev.location ? ` &middot; ${Planify.escapeHtml(ev.location)}` : ""}
              </div>
              <div style="margin-top:6px; display:flex; gap:6px; flex-wrap:wrap;">
                <span class="badge ${Planify.getCategoryBadgeClass(ev.category)}">${Planify.escapeHtml(ev.category)}</span>
                <span class="badge ${isDone ? "badge-completed" : "badge-upcoming"}">${isDone ? "Completed" : "Upcoming"}</span>
              </div>
            </div>
            <div style="display:flex; flex-direction:column; gap:6px; align-items:flex-end;">
              <button type="button" class="btn btn-soft btn-sm" data-action="view" data-id="${ev.id}">Details</button>
              <button type="button" class="btn btn-ghost btn-sm" data-action="toggle" data-id="${ev.id}">${isDone ? "Reopen" : "Done"}</button>
            </div>
          </div>
        `;
      })
      .join("");

    const eventMap = new Map(dayEvents.map((e) => [String(e.id), e]));
    selectedListEl.querySelectorAll("[data-action='view']").forEach((btn) => {
      btn.addEventListener("click", () => {
        const ev = eventMap.get(btn.dataset.id);
        if (!ev) return;
        Planify.openEventDetailsModal(ev, {
          onEdit: (target) => Planify.openEventFormModal({ event: target, onSaved: loadMonth }),
          onDelete: (target) => Planify.openDeleteConfirmModal(target, loadMonth),
          onToggleStatus: toggleStatus,
        });
      });
    });

    selectedListEl.querySelectorAll("[data-action='toggle']").forEach((btn) => {
      btn.addEventListener("click", () => {
        const ev = eventMap.get(btn.dataset.id);
        if (ev) toggleStatus(ev);
      });
    });
  }

  function renderCalendar() {
    const settings = Planify.getUserSettings();
    const startsMonday = settings.week_start === "monday";
    if (weekdaysEl) {
      const names = startsMonday
        ? ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
        : ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
      weekdaysEl.innerHTML = names.map((d) => `<div>${d}</div>`).join("");
    }

    const labelDate = new Date(viewYear, viewMonth, 1);
    monthYearEl.textContent = labelDate.toLocaleDateString(undefined, {
      month: "long",
      year: "numeric",
    });

    const eventsByDate = new Map();
    monthEvents.forEach((ev) => {
      if (!eventsByDate.has(ev.event_date)) {
        eventsByDate.set(ev.event_date, []);
      }
      eventsByDate.get(ev.event_date).push(ev);
    });

    const rawFirstDay = new Date(viewYear, viewMonth, 1).getDay(); // 0=Sun..6=Sat
    const firstWeekday = startsMonday ? (rawFirstDay === 0 ? 6 : rawFirstDay - 1) : rawFirstDay;
    const daysInMonth = new Date(viewYear, viewMonth + 1, 0).getDate();
    const prevMonthDays = new Date(viewYear, viewMonth, 0).getDate();
    const totalCells = Math.ceil((firstWeekday + daysInMonth) / 7) * 7;

    let cellsHtml = "";
    for (let i = 0; i < totalCells; i++) {
      let cellYear = viewYear;
      let cellMonth = viewMonth;
      let dayNum;
      let isOtherMonth = false;

      if (i < firstWeekday) {
        dayNum = prevMonthDays - firstWeekday + i + 1;
        cellMonth = viewMonth - 1;
        if (cellMonth < 0) {
          cellMonth = 11;
          cellYear -= 1;
        }
        isOtherMonth = true;
      } else if (i >= firstWeekday + daysInMonth) {
        dayNum = i - (firstWeekday + daysInMonth) + 1;
        cellMonth = viewMonth + 1;
        if (cellMonth > 11) {
          cellMonth = 0;
          cellYear += 1;
        }
        isOtherMonth = true;
      } else {
        dayNum = i - firstWeekday + 1;
      }

      const dateStr = toYmd(cellYear, cellMonth, dayNum);
      const dayEvents = eventsByDate.get(dateStr) || [];
      const isToday = dateStr === todayStr;
      const isSelected = dateStr === selectedDate;

      const visibleChips = dayEvents
        .slice(0, 3)
        .map(
          (ev) =>
            `<div class="calendar-event-chip ${ev.status === "completed" ? "completed" : ""}" title="${Planify.escapeHtml(ev.title)} (${Planify.escapeHtml(Planify.formatTime(ev.event_time))})">${Planify.escapeHtml(ev.title)}</div>`
        )
        .join("");

      const moreChip =
        dayEvents.length > 3
          ? `<div class="calendar-more-chip">+${dayEvents.length - 3} more</div>`
          : "";

      cellsHtml += `
        <div class="calendar-cell ${isOtherMonth ? "other-month" : ""} ${isToday ? "today" : ""} ${isSelected ? "selected" : ""}" data-date="${dateStr}" role="gridcell" tabindex="0">
          <span class="calendar-day-num">${dayNum}</span>
          <div class="calendar-events-stack">
            ${visibleChips}
            ${moreChip}
          </div>
        </div>
      `;
    }

    gridEl.innerHTML = cellsHtml;

    gridEl.querySelectorAll(".calendar-cell").forEach((cell) => {
      const selectHandler = () => {
        selectedDate = cell.dataset.date;
        const [y, m] = selectedDate.split("-").map(Number);
        if (y !== viewYear || m - 1 !== viewMonth) {
          viewYear = y;
          viewMonth = m - 1;
          loadMonth();
          return;
        }
        renderCalendar();
      };

      cell.addEventListener("click", selectHandler);
      cell.addEventListener("keydown", (e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          selectHandler();
        }
      });
    });

    renderSelectedDatePanel(eventsByDate);
  }

  async function loadMonth() {
    const monthParam = `${viewYear}-${pad(viewMonth + 1)}`;
    try {
      const data = await Planify.apiFetch(`/api/events?month=${monthParam}&sort=upcoming`);
      monthEvents = data.events || [];
      renderCalendar();
    } catch (err) {
      Planify.showToast(err.message || "Failed to load calendar events.", "error");
    }
  }

  document.getElementById("cal-prev-btn").addEventListener("click", () => {
    viewMonth -= 1;
    if (viewMonth < 0) {
      viewMonth = 11;
      viewYear -= 1;
    }
    selectedDate = toYmd(viewYear, viewMonth, 1);
    loadMonth();
  });

  document.getElementById("cal-next-btn").addEventListener("click", () => {
    viewMonth += 1;
    if (viewMonth > 11) {
      viewMonth = 0;
      viewYear += 1;
    }
    selectedDate = toYmd(viewYear, viewMonth, 1);
    loadMonth();
  });

  document.getElementById("cal-today-btn").addEventListener("click", () => {
    const current = new Date();
    viewYear = current.getFullYear();
    viewMonth = current.getMonth();
    selectedDate = Planify.getLocalTodayStr();
    loadMonth();
  });

  document.getElementById("calendar-add-btn").addEventListener("click", () => {
    Planify.openEventFormModal({ defaultDate: selectedDate, onSaved: loadMonth });
  });

  document.getElementById("add-for-date-btn").addEventListener("click", () => {
    Planify.openEventFormModal({ defaultDate: selectedDate, onSaved: loadMonth });
  });

  window.addEventListener("planify:events-changed", loadMonth);

  await loadMonth();
});
