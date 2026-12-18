/**
 * Planify Shared Utilities, API Client, App Shell, and Modals
 */
const Planify = (() => {
  let csrfToken = null;
  let currentUser = null;
  let userSettings = {
    theme: "light",
    time_format: "12h",
    week_start: "sunday",
    default_category: "Personal",
    reminder_lead_minutes: 0,
    sound_enabled: true,
    desktop_alerts_enabled: true,
  };
  let cachedReminders = [];
  let reminderTimerId = null;
  let refreshTimerId = null;
  const snoozedUntil = new Map();
  const baseDocumentTitle = typeof document !== "undefined" ? document.title : "Planify";

  function resolveTheme(themePref) {
    if (themePref === "system" && typeof window !== "undefined" && window.matchMedia) {
      return window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
    }
    return themePref === "dark" ? "dark" : "light";
  }

  function applyTheme(themePref) {
    const resolved = resolveTheme(themePref);
    if (typeof document !== "undefined") {
      document.documentElement.setAttribute("data-theme", resolved);
    }
    try {
      localStorage.setItem("planify_theme_pref", themePref);
      localStorage.setItem("planify_theme_resolved", resolved);
    } catch {
      // Ignore storage errors
    }
    updateThemeToggleIcon(resolved);
    return resolved;
  }

  function updateThemeToggleIcon(resolvedTheme) {
    const btn = typeof document !== "undefined" ? document.getElementById("theme-toggle-btn") : null;
    if (!btn) return;
    if (resolvedTheme === "dark") {
      btn.title = "Switch to Light Theme";
      btn.setAttribute("aria-label", "Switch to Light Theme");
      btn.innerHTML =
        '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="5"></circle><line x1="12" y1="1" x2="12" y2="3"></line><line x1="12" y1="21" x2="12" y2="23"></line><line x1="4.22" y1="4.22" x2="5.64" y2="5.64"></line><line x1="18.36" y1="18.36" x2="19.78" y2="19.78"></line><line x1="1" y1="12" x2="3" y2="12"></line><line x1="21" y1="12" x2="23" y2="12"></line><line x1="4.22" y1="19.78" x2="5.64" y2="18.36"></line><line x1="18.36" y1="5.64" x2="19.78" y2="4.22"></line></svg>';
    } else {
      btn.title = "Switch to Dark Theme";
      btn.setAttribute("aria-label", "Switch to Dark Theme");
      btn.innerHTML =
        '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"></path></svg>';
    }
  }

  // Apply cached theme immediately to avoid flash on public and protected pages
  try {
    const cachedPref = localStorage.getItem("planify_theme_pref");
    if (cachedPref) applyTheme(cachedPref);
  } catch {
    // Ignore storage errors
  }

  function escapeHtml(value) {
    if (value === null || value === undefined) return "";
    return String(value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function getLocalNowParam() {
    const now = new Date();
    const pad = (n) => String(n).padStart(2, "0");
    return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}T${pad(now.getHours())}:${pad(now.getMinutes())}`;
  }

  function getLocalTodayStr() {
    const now = new Date();
    const pad = (n) => String(n).padStart(2, "0");
    return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`;
  }

  function formatDate(dateStr) {
    if (!dateStr) return "";
    const parts = dateStr.split("-").map(Number);
    if (parts.length !== 3) return dateStr;
    const d = new Date(parts[0], parts[1] - 1, parts[2]);
    return d.toLocaleDateString(undefined, {
      weekday: "short",
      month: "short",
      day: "numeric",
      year: "numeric",
    });
  }

  function formatTime(timeStr) {
    if (!timeStr) return "";
    const [hStr, mStr] = timeStr.split(":");
    const h = Number(hStr);
    const m = Number(mStr);
    if (Number.isNaN(h) || Number.isNaN(m)) return timeStr;
    if (userSettings.time_format === "24h") {
      return `${String(h).padStart(2, "0")}:${String(m).padStart(2, "0")}`;
    }
    const period = h >= 12 ? "PM" : "AM";
    const hour12 = h % 12 === 0 ? 12 : h % 12;
    return `${hour12}:${String(m).padStart(2, "0")} ${period}`;
  }

  function getCategoryBadgeClass(category) {
    const map = {
      Personal: "badge-personal",
      Education: "badge-education",
      Work: "badge-work",
      Birthday: "badge-birthday",
      Other: "badge-other",
    };
    return map[category] || "badge-other";
  }

  function getInitials(name) {
    if (!name) return "U";
    const parts = name.trim().split(/\s+/);
    if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
    return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
  }

  async function ensureCsrfToken(forceRefresh = false) {
    if (window.location.protocol === "file:") {
      throw new Error("Open Planify through the Flask server at http://127.0.0.1:5000 instead of opening the HTML file directly.");
    }
    if (csrfToken && !forceRefresh) return csrfToken;
    const res = await fetch("/api/csrf-token", { credentials: "same-origin" });
    const contentType = res.headers.get("content-type") || "";
    if (!res.ok || !contentType.includes("application/json")) {
      throw new Error("Cannot reach the Planify backend API. Start the server (python -m backend.app) and open http://127.0.0.1:5000.");
    }
    const data = await res.json();
    csrfToken = data.csrf_token;
    return csrfToken;
  }

  async function apiFetch(url, options = {}) {
    const method = (options.method || "GET").toUpperCase();
    const headers = { ...(options.headers || {}) };

    if (options.body && !(options.body instanceof FormData)) {
      headers["Content-Type"] = "application/json";
    }

    if (["POST", "PUT", "PATCH", "DELETE"].includes(method)) {
      const token = await ensureCsrfToken();
      if (token) {
        headers["X-CSRF-Token"] = token;
      }
    }

    let response;
    try {
      response = await fetch(url, {
        ...options,
        method,
        headers,
        credentials: "same-origin",
      });
    } catch {
      throw new Error("Cannot connect to the Planify backend server. Make sure Flask is running on http://127.0.0.1:5000.");
    }

    let data = {};
    const contentType = response.headers.get("content-type") || "";
    if (contentType.includes("application/json")) {
      data = await response.json();
    } else if (!response.ok) {
      throw new Error("Backend API not available at this address. Please open http://127.0.0.1:5000.");
    }

    if (data.csrf_token) {
      csrfToken = data.csrf_token;
    }

    if (response.status === 401 && !options.skipAuthRedirect) {
      window.location.href = "/login.html";
      throw new Error(data.error || "Session expired.");
    }

    if (!response.ok) {
      const err = new Error(data.error || "Request failed.");
      err.status = response.status;
      err.errors = data.errors || {};
      throw err;
    }

    return data;
  }

  function showToast(message, type = "info") {
    let container = document.getElementById("toast-container");
    if (!container) {
      container = document.createElement("div");
      container.id = "toast-container";
      container.className = "toast-container";
      document.body.appendChild(container);
    }
    const toast = document.createElement("div");
    toast.className = `toast toast-${type}`;
    toast.textContent = message;
    container.appendChild(toast);
    setTimeout(() => {
      toast.remove();
    }, 3500);
  }

  function setFieldErrors(form, errors = {}) {
    form.querySelectorAll(".field-error").forEach((el) => {
      el.textContent = "";
    });
    form.querySelectorAll(".form-control.is-invalid").forEach((el) => {
      el.classList.remove("is-invalid");
    });

    Object.entries(errors).forEach(([field, msg]) => {
      const input = form.querySelector(`[name="${field}"]`);
      const errEl = form.querySelector(`[data-error-for="${field}"]`);
      if (input) input.classList.add("is-invalid");
      if (errEl) errEl.textContent = msg;
    });
  }

  function showAlert(alertEl, message, type = "error") {
    if (!alertEl) return;
    alertEl.className = `alert alert-${type} show`;
    alertEl.textContent = message;
  }

  function hideAlert(alertEl) {
    if (!alertEl) return;
    alertEl.className = "alert";
    alertEl.textContent = "";
  }

  async function requireAuth() {
    try {
      const data = await apiFetch("/api/me");
      currentUser = data.user;
      return currentUser;
    } catch {
      return null;
    }
  }

  function getUser() {
    return currentUser;
  }

  function updateShellUser(user) {
    currentUser = user;
    const nameEl = document.getElementById("topbar-user-name");
    const avatarEl = document.getElementById("topbar-user-avatar");
    if (nameEl) nameEl.textContent = user.name;
    if (avatarEl) avatarEl.textContent = getInitials(user.name);
  }

  function playReminderChime() {
    try {
      const AudioCtx = window.AudioContext || window.webkitAudioContext;
      if (!AudioCtx) return;
      const ctx = new AudioCtx();
      const now = ctx.currentTime;
      [587.33, 880].forEach((freq, idx) => {
        const osc = ctx.createOscillator();
        const gain = ctx.createGain();
        osc.type = "sine";
        osc.frequency.setValueAtTime(freq, now + idx * 0.16);
        gain.gain.setValueAtTime(0.001, now + idx * 0.16);
        gain.gain.exponentialRampToValueAtTime(0.12, now + idx * 0.16 + 0.03);
        gain.gain.exponentialRampToValueAtTime(0.001, now + idx * 0.16 + 0.32);
        osc.connect(gain);
        gain.connect(ctx.destination);
        osc.start(now + idx * 0.16);
        osc.stop(now + idx * 0.16 + 0.34);
      });
    } catch {
      // Audio playback blocked before user gesture
    }
  }

  function getReminderStorageKey(ev) {
    const uid = currentUser ? currentUser.id : "anon";
    return `planify_reminded_${uid}_${ev.id}_${ev.event_date}_${ev.event_time}`;
  }

  function markReminderHandled(ev) {
    try {
      localStorage.setItem(getReminderStorageKey(ev), "1");
    } catch {
      // Ignore storage errors
    }
  }

  function isReminderHandled(ev) {
    try {
      return localStorage.getItem(getReminderStorageKey(ev)) === "1";
    } catch {
      return false;
    }
  }

  let swRegistration = null;

  async function registerReminderServiceWorker() {
    if (!("serviceWorker" in navigator)) return null;
    try {
      swRegistration = await navigator.serviceWorker.register("/sw.js");
      return swRegistration;
    } catch {
      return null;
    }
  }

  async function sendBrowserNotification(ev) {
    if (!("Notification" in window) || Notification.permission !== "granted") return;
    const title = `Planify Reminder: ${ev.title}`;
    const options = {
      body: `Scheduled for ${formatTime(ev.event_time)}${ev.location ? ` · ${ev.location}` : ""}`,
      tag: `planify-event-${ev.id}-${ev.event_date}-${ev.event_time}`,
      renotify: true,
      requireInteraction: true,
      data: { url: "/dashboard.html" },
    };

    try {
      const reg = swRegistration || (await registerReminderServiceWorker());
      if (reg && typeof reg.showNotification === "function") {
        await reg.showNotification(title, options);
        return;
      }
    } catch {
      // Fallback to standard Notification API below
    }

    try {
      const n = new Notification(title, options);
      n.onclick = () => {
        window.focus();
        n.close();
      };
    } catch {
      // Ignore desktop notification failure
    }
  }

  function showActiveReminderPopup(ev) {
    let stack = document.getElementById("reminder-popup-stack");
    if (!stack) {
      stack = document.createElement("div");
      stack.id = "reminder-popup-stack";
      stack.className = "reminder-popup-stack";
      document.body.appendChild(stack);
    }

    if (stack.querySelector(`[data-popup-event-id="${ev.id}"]`)) return;

    const card = document.createElement("div");
    card.className = "reminder-popup-card";
    card.setAttribute("data-popup-event-id", String(ev.id));
    card.innerHTML = `
      <div class="reminder-popup-header">
        <span class="reminder-popup-tag">Event Reminder</span>
        <span class="badge ${getCategoryBadgeClass(ev.category)}">${escapeHtml(ev.category)}</span>
      </div>
      <div class="reminder-popup-title">${escapeHtml(ev.title)}</div>
      <div class="reminder-popup-meta">
        Scheduled for ${escapeHtml(formatTime(ev.event_time))}
        ${ev.location ? ` &middot; ${escapeHtml(ev.location)}` : ""}
      </div>
      <div class="reminder-popup-actions">
        <button type="button" class="btn btn-primary btn-sm" data-rem-action="complete">Mark Done</button>
        <button type="button" class="btn btn-soft btn-sm" data-rem-action="snooze">Snooze 5m</button>
        <button type="button" class="btn btn-ghost btn-sm" data-rem-action="dismiss">Dismiss</button>
      </div>
    `;

    card.querySelector('[data-rem-action="complete"]').addEventListener("click", async () => {
      try {
        await apiFetch(`/api/events/${ev.id}`, {
          method: "PUT",
          body: JSON.stringify({ status: "completed" }),
        });
        markReminderHandled(ev);
        card.remove();
        updateTabReminderTitle(stack);
        showToast(`"${ev.title}" marked as completed.`, "success");
        loadNotifications();
        window.dispatchEvent(new CustomEvent("planify:events-changed"));
      } catch (err) {
        showToast(err.message || "Could not complete event.", "error");
      }
    });

    card.querySelector('[data-rem-action="snooze"]').addEventListener("click", () => {
      snoozedUntil.set(String(ev.id), Date.now() + 5 * 60 * 1000);
      card.remove();
      updateTabReminderTitle(stack);
      showToast(`Snoozed "${ev.title}" for 5 minutes.`, "info");
    });

    card.querySelector('[data-rem-action="dismiss"]').addEventListener("click", () => {
      markReminderHandled(ev);
      card.remove();
      updateTabReminderTitle(stack);
    });

    stack.appendChild(card);
    updateTabReminderTitle(stack);
    if (userSettings.sound_enabled) {
      playReminderChime();
    }
    if (userSettings.desktop_alerts_enabled) {
      sendBrowserNotification(ev);
    }
  }

  function updateTabReminderTitle(stack) {
    if (typeof document === "undefined") return;
    const cards = stack ? stack.querySelectorAll(".reminder-popup-card") : [];
    if (cards.length > 0) {
      const firstTitle = cards[0].querySelector(".reminder-popup-title")?.textContent || "Event";
      document.title = `(${cards.length}) Reminder: ${firstTitle} – Planify`;
    } else {
      document.title = baseDocumentTitle;
    }
  }

  function checkDueReminders() {
    if (!cachedReminders || cachedReminders.length === 0) return;
    const nowMs = Date.now();
    const todayStr = getLocalTodayStr();

    cachedReminders.forEach((ev) => {
      if (ev.status !== "upcoming" || ev.event_date !== todayStr) return;

      const snoozeTime = snoozedUntil.get(String(ev.id));
      if (snoozeTime) {
        if (nowMs < snoozeTime) return;
        snoozedUntil.delete(String(ev.id));
        showActiveReminderPopup(ev);
        return;
      }

      if (isReminderHandled(ev)) return;

      const [y, m, d] = ev.event_date.split("-").map(Number);
      const [hh, mm] = ev.event_time.split(":").map(Number);
      const eventMs = new Date(y, m - 1, d, hh, mm, 0, 0).getTime();
      const leadMs = (Number(userSettings.reminder_lead_minutes) || 0) * 60 * 1000;
      const triggerAtMs = eventMs - leadMs;
      const diffFromTrigger = nowMs - triggerAtMs;
      const diffFromEvent = nowMs - eventMs;

      // Trigger from lead time (e.g., 5m before) up to 15 minutes after scheduled time
      if (diffFromTrigger >= 0 && diffFromEvent <= 15 * 60 * 1000) {
        showActiveReminderPopup(ev);
      }
    });
  }

  function startReminderScheduler() {
    if (!reminderTimerId) {
      reminderTimerId = setInterval(checkDueReminders, 10000);
    }
    if (!refreshTimerId) {
      refreshTimerId = setInterval(loadNotifications, 60000);
    }
    if (typeof document !== "undefined" && !startReminderScheduler._visBound) {
      startReminderScheduler._visBound = true;
      document.addEventListener("visibilitychange", () => {
        if (!document.hidden) {
          loadNotifications();
        }
      });
    }
    checkDueReminders();
  }

  async function loadNotifications() {
    const badge = document.getElementById("notif-badge");
    const list = document.getElementById("notif-list");
    if (!badge || !list) return;

    try {
      const data = await apiFetch(`/api/dashboard?now=${encodeURIComponent(getLocalNowParam())}`);
      const reminders = data.reminders || [];
      cachedReminders = reminders;

      if (reminders.length > 0) {
        badge.textContent = reminders.length > 9 ? "9+" : String(reminders.length);
        badge.classList.add("show");
      } else {
        badge.classList.remove("show");
      }

      if (reminders.length === 0) {
        list.innerHTML = `<div class="notif-item"><div class="notif-item-meta">No upcoming event reminders for the next 7 days.</div></div>`;
      } else {
        list.innerHTML = reminders
          .slice(0, 6)
          .map(
            (ev) => `
            <div class="notif-item" data-event-id="${ev.id}">
              <div class="notif-item-top">
                <span class="notif-item-title">${escapeHtml(ev.title)}</span>
                <span class="countdown-pill ${ev.is_overdue || ev.countdown_label === "Starting now" ? "urgent" : ev.is_soon ? "soon" : ""}">${escapeHtml(ev.countdown_label)}</span>
              </div>
              <div class="notif-item-meta">${escapeHtml(formatDate(ev.event_date))} at ${escapeHtml(formatTime(ev.event_time))}</div>
            </div>`
          )
          .join("");

        list.querySelectorAll(".notif-item[data-event-id]").forEach((item) => {
          item.addEventListener("click", () => {
            const id = item.getAttribute("data-event-id");
            window.location.href = `/events.html?view=${id}`;
          });
        });
      }

      checkDueReminders();
    } catch {
      // Non-critical header notification fetch failure
    }
  }

  function setupShellInteractions() {
    const shell = document.getElementById("app-shell");
    const desktopToggle = document.getElementById("sidebar-toggle");
    const mobileMenuBtn = document.getElementById("mobile-menu-btn");
    const backdrop = document.getElementById("sidebar-backdrop");
    const logoutBtn = document.getElementById("sidebar-logout-btn");
    const notifBtn = document.getElementById("notif-btn");
    const notifDropdown = document.getElementById("notif-dropdown");

    if (desktopToggle && shell) {
      desktopToggle.addEventListener("click", () => {
        if (window.innerWidth <= 1024 && window.innerWidth > 767) {
          shell.classList.toggle("sidebar-expanded");
        } else {
          shell.classList.toggle("sidebar-collapsed");
        }
      });
    }

    if (mobileMenuBtn && shell) {
      mobileMenuBtn.addEventListener("click", () => {
        shell.classList.toggle("mobile-nav-open");
      });
    }

    if (backdrop && shell) {
      backdrop.addEventListener("click", () => {
        shell.classList.remove("mobile-nav-open");
      });
    }

    if (notifBtn && notifDropdown) {
      notifBtn.addEventListener("click", (e) => {
        e.stopPropagation();
        notifDropdown.classList.toggle("open");
      });

      document.addEventListener("click", (e) => {
        if (!notifDropdown.contains(e.target) && e.target !== notifBtn) {
          notifDropdown.classList.remove("open");
        }
      });
    }

    const desktopNotifBtn = document.getElementById("enable-desktop-notif-btn");
    const topbarAlertBtn = document.getElementById("topbar-enable-alerts-btn");

    function syncAlertButtons() {
      if (!("Notification" in window)) return;
      const perm = Notification.permission;
      if (topbarAlertBtn) {
        if (perm === "granted") {
          topbarAlertBtn.style.display = "inline-flex";
          topbarAlertBtn.className = "btn btn-sm badge-completed";
          topbarAlertBtn.textContent = "Alerts On";
          topbarAlertBtn.title = "Desktop popup reminders are enabled";
        } else if (perm === "denied") {
          topbarAlertBtn.style.display = "inline-flex";
          topbarAlertBtn.className = "btn btn-sm btn-secondary";
          topbarAlertBtn.textContent = "Alerts Blocked";
          topbarAlertBtn.title = "Allow notifications in browser site settings";
        } else {
          topbarAlertBtn.style.display = "inline-flex";
          topbarAlertBtn.className = "btn btn-sm btn-soft";
          topbarAlertBtn.textContent = "Enable Alerts";
        }
      }
      if (desktopNotifBtn) {
        desktopNotifBtn.style.display = perm === "default" ? "inline-flex" : "none";
      }
    }

    async function handleEnableAlertsClick(e) {
      e.stopPropagation();
      if (!("Notification" in window)) {
        showToast("Your browser does not support desktop notifications.", "error");
        return;
      }
      if (Notification.permission === "denied") {
        showToast("Notifications are blocked. Click the lock/site icon in the address bar to allow them.", "error");
        return;
      }
      if (Notification.permission === "granted") {
        await sendBrowserNotification({
          id: "test",
          title: "Desktop Alerts Active",
          event_date: getLocalTodayStr(),
          event_time: new Date().toTimeString().slice(0, 5),
          location: "You will see popups like this when an event is due.",
        });
        return;
      }

      const perm = await Notification.requestPermission();
      syncAlertButtons();
      if (perm === "granted") {
        await registerReminderServiceWorker();
        showToast("Desktop event notifications enabled!", "success");
        await sendBrowserNotification({
          id: "welcome",
          title: "Planify Alerts Enabled",
          event_date: getLocalTodayStr(),
          event_time: new Date().toTimeString().slice(0, 5),
          location: "You will be reminded when your events start.",
        });
      } else {
        showToast("Desktop notifications were not enabled.", "error");
      }
    }

    syncAlertButtons();
    if (desktopNotifBtn) desktopNotifBtn.addEventListener("click", handleEnableAlertsClick);
    if (topbarAlertBtn) topbarAlertBtn.addEventListener("click", handleEnableAlertsClick);

    const themeToggleBtn = document.getElementById("theme-toggle-btn");
    if (themeToggleBtn) {
      updateThemeToggleIcon(resolveTheme(userSettings.theme));
      themeToggleBtn.addEventListener("click", async () => {
        const currentResolved = resolveTheme(userSettings.theme);
        const nextTheme = currentResolved === "dark" ? "light" : "dark";
        userSettings = { ...userSettings, theme: nextTheme };
        applyTheme(nextTheme);
        try {
          const res = await apiFetch("/api/settings", {
            method: "PUT",
            body: JSON.stringify({ theme: nextTheme }),
          });
          if (res.settings) setUserSettings(res.settings);
          window.dispatchEvent(new CustomEvent("planify:settings-changed", { detail: userSettings }));
        } catch (err) {
          showToast(err.message || "Could not save theme preference.", "error");
        }
      });
    }

    if (logoutBtn) {
      logoutBtn.addEventListener("click", async () => {
        try {
          await apiFetch("/api/logout", { method: "POST" });
          window.location.href = "/login.html";
        } catch (err) {
          showToast(err.message || "Could not log out.", "error");
        }
      });
    }
  }

  function closeAllModals() {
    document.querySelectorAll(".modal-overlay.open").forEach((m) => m.classList.remove("open"));
  }

  function bindModalCloseHandlers() {
    document.querySelectorAll("[data-close-modal]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const target = btn.getAttribute("data-close-modal");
        if (target) {
          document.getElementById(target)?.classList.remove("open");
        } else {
          closeAllModals();
        }
      });
    });

    document.querySelectorAll(".modal-overlay").forEach((overlay) => {
      overlay.addEventListener("click", (e) => {
        if (e.target === overlay) {
          overlay.classList.remove("open");
        }
      });
    });
  }

  function getUserSettings() {
    return { ...userSettings };
  }

  function setUserSettings(newSettings) {
    userSettings = { ...userSettings, ...newSettings };
    applyTheme(userSettings.theme);
  }

  async function loadUserSettings() {
    try {
      const data = await apiFetch("/api/settings");
      if (data.settings) {
        setUserSettings(data.settings);
      }
    } catch {
      // Fallback to defaults if settings fetch fails
    }
    return getUserSettings();
  }

  async function initProtectedPage(options = {}) {
    if (options.mountShell) {
      mountAppShell(options.active || "dashboard", options.title || "Dashboard");
    }
    setupShellInteractions();
    bindModalCloseHandlers();
    await ensureCsrfToken();
    const user = await requireAuth();
    if (!user) return null;
    updateShellUser(user);
    await loadUserSettings();
    registerReminderServiceWorker();
    await loadNotifications();
    startReminderScheduler();
    return user;
  }

  function mountAppShell(activeNav, pageTitle) {
    const shell = document.getElementById("app-shell");
    if (!shell) return;

    const existingMain = shell.querySelector(".page-content");
    const navItems = [
      {
        id: "dashboard",
        label: "Dashboard",
        href: "/dashboard.html",
        icon: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="3" width="7" height="9" rx="1"></rect><rect x="14" y="3" width="7" height="5" rx="1"></rect><rect x="14" y="12" width="7" height="9" rx="1"></rect><rect x="3" y="16" width="7" height="5" rx="1"></rect></svg>',
      },
      {
        id: "events",
        label: "My Events",
        href: "/events.html",
        icon: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><line x1="8" y1="6" x2="21" y2="6"></line><line x1="8" y1="12" x2="21" y2="12"></line><line x1="8" y1="18" x2="21" y2="18"></line><line x1="3" y1="6" x2="3.01" y2="6"></line><line x1="3" y1="12" x2="3.01" y2="12"></line><line x1="3" y1="18" x2="3.01" y2="18"></line></svg>',
      },
      {
        id: "calendar",
        label: "Calendar",
        href: "/calendar.html",
        icon: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="4" width="18" height="18" rx="2"></rect><line x1="16" y1="2" x2="16" y2="6"></line><line x1="8" y1="2" x2="8" y2="6"></line><line x1="3" y1="10" x2="21" y2="10"></line></svg>',
      },
      {
        id: "add-event",
        label: "Add Event",
        href: "/add-event.html",
        icon: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"></circle><line x1="12" y1="8" x2="12" y2="16"></line><line x1="8" y1="12" x2="16" y2="12"></line></svg>',
      },
      {
        id: "profile",
        label: "Profile",
        href: "/profile.html",
        icon: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2"></path><circle cx="12" cy="7" r="4"></circle></svg>',
      },
      {
        id: "settings",
        label: "Settings",
        href: "/settings.html",
        icon: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="3"></circle><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"></path></svg>',
      },
    ];

    const navHtml = navItems
      .map(
        (item) => `
      <a href="${item.href}" class="nav-item ${activeNav === item.id ? "active" : ""}">
        ${item.icon}
        <span class="nav-label">${item.label}</span>
      </a>`
      )
      .join("");

    const sidebarHtml = `
      <div id="sidebar-backdrop" class="sidebar-backdrop"></div>
      <aside class="sidebar" aria-label="Sidebar Navigation">
        <div class="sidebar-header">
          <a href="/dashboard.html" class="brand">
            <span class="brand-mark">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
                <rect x="3" y="4" width="18" height="18" rx="3"></rect>
                <line x1="16" y1="2" x2="16" y2="6"></line>
                <line x1="8" y1="2" x2="8" y2="6"></line>
                <line x1="3" y1="10" x2="21" y2="10"></line>
              </svg>
            </span>
            <span class="brand-text">Planify</span>
          </a>
        </div>
        <nav class="sidebar-nav">${navHtml}</nav>
        <div class="sidebar-footer">
          <button type="button" id="sidebar-logout-btn" class="nav-item">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"></path><polyline points="16 17 21 12 16 7"></polyline><line x1="21" y1="12" x2="9" y2="12"></line></svg>
            <span class="nav-label">Logout</span>
          </button>
        </div>
      </aside>
    `;

    const topbarHtml = `
      <header class="topbar">
        <div class="topbar-left">
          <button type="button" id="mobile-menu-btn" class="icon-btn mobile-only" aria-label="Open menu">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><line x1="3" y1="12" x2="21" y2="12"></line><line x1="3" y1="6" x2="21" y2="6"></line><line x1="3" y1="18" x2="21" y2="18"></line></svg>
          </button>
          <button type="button" id="sidebar-toggle" class="icon-btn desktop-only" aria-label="Toggle sidebar">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><line x1="3" y1="12" x2="21" y2="12"></line><line x1="3" y1="6" x2="21" y2="6"></line><line x1="3" y1="18" x2="21" y2="18"></line></svg>
          </button>
          <h2 class="page-heading">${escapeHtml(pageTitle)}</h2>
        </div>

        <div class="topbar-right">
          <button type="button" id="topbar-enable-alerts-btn" class="btn btn-sm btn-soft" style="display:none;">Enable Alerts</button>
          <button type="button" id="theme-toggle-btn" class="icon-btn" title="Switch to Dark Theme" aria-label="Switch to Dark Theme">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"></path></svg>
          </button>
          <div class="notif-wrapper">
            <button type="button" id="notif-btn" class="icon-btn" aria-label="Upcoming event reminders">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9"></path><path d="M13.73 21a2 2 0 0 1-3.46 0"></path></svg>
              <span id="notif-badge" class="notif-badge">0</span>
            </button>
            <div id="notif-dropdown" class="notif-dropdown" role="region" aria-label="Reminders">
              <div class="notif-dropdown-header">
                <span>Upcoming Reminders</span>
                <div style="display:flex; align-items:center; gap:10px;">
                  <button type="button" id="enable-desktop-notif-btn" class="btn btn-soft btn-sm" style="padding:3px 8px; font-size:0.74rem; display:none;">Enable Alerts</button>
                  <a href="/events.html" style="font-size: 0.8rem; color: var(--primary);">View all</a>
                </div>
              </div>
              <div id="notif-list" class="notif-list">
                <div class="notif-item"><div class="notif-item-meta">Loading reminders...</div></div>
              </div>
            </div>
          </div>

          <a href="/profile.html" class="user-pill" title="Manage Profile">
            <span id="topbar-user-avatar" class="avatar-circle">U</span>
            <span id="topbar-user-name" class="user-pill-name">Account</span>
          </a>
        </div>
      </header>
    `;

    const mainArea = document.createElement("div");
    mainArea.className = "main-area";
    mainArea.innerHTML = topbarHtml;
    if (existingMain) {
      mainArea.appendChild(existingMain);
    }

    shell.innerHTML = sidebarHtml;
    shell.appendChild(mainArea);
    injectSharedModals();
  }

  function injectSharedModals() {
    if (document.getElementById("shared-event-modal")) return;
    const modalRoot = document.createElement("div");
    modalRoot.innerHTML = `
      <!-- Create / Edit Event Modal -->
      <div id="shared-event-modal" class="modal-overlay" role="dialog" aria-modal="true" aria-labelledby="event-modal-title">
        <div class="modal-dialog">
          <div class="modal-header">
            <h3 id="event-modal-title" class="modal-title">Add New Event</h3>
            <button type="button" class="icon-btn" data-close-modal="shared-event-modal" aria-label="Close modal">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><line x1="18" y1="6" x2="6" y2="18"></line><line x1="6" y1="6" x2="18" y2="18"></line></svg>
            </button>
          </div>
          <form id="shared-event-form" novalidate>
            <div class="modal-body">
              <div id="shared-event-alert" class="alert"></div>
              <input type="hidden" name="event_id" value="" />
              <div class="form-group">
                <label class="form-label" for="modal-title-input">Event Title <span class="required">*</span></label>
                <input class="form-control" type="text" id="modal-title-input" name="title" placeholder="e.g., Quarterly Team Review" maxlength="150" required />
                <span class="field-error" data-error-for="title"></span>
              </div>

              <div class="form-row">
                <div class="form-group">
                  <label class="form-label" for="modal-category-input">Category <span class="required">*</span></label>
                  <select class="form-control" id="modal-category-input" name="category" required>
                    <option value="Personal">Personal</option>
                    <option value="Education">Education</option>
                    <option value="Work">Work</option>
                    <option value="Birthday">Birthday</option>
                    <option value="Other">Other</option>
                  </select>
                  <span class="field-error" data-error-for="category"></span>
                </div>
                <div class="form-group">
                  <label class="form-label" for="modal-location-input">Location</label>
                  <input class="form-control" type="text" id="modal-location-input" name="location" placeholder="Room, Address, or Link" maxlength="200" />
                  <span class="field-error" data-error-for="location"></span>
                </div>
              </div>

              <div class="form-row">
                <div class="form-group">
                  <label class="form-label" for="modal-date-input">Date <span class="required">*</span></label>
                  <input class="form-control" type="date" id="modal-date-input" name="event_date" required />
                  <span class="field-error" data-error-for="event_date"></span>
                </div>
                <div class="form-group">
                  <label class="form-label" for="modal-time-input">Time <span class="required">*</span></label>
                  <input class="form-control" type="time" id="modal-time-input" name="event_time" required />
                  <span class="field-error" data-error-for="event_time"></span>
                </div>
              </div>

              <div class="form-group" style="margin-bottom: 0;">
                <label class="form-label" for="modal-desc-input">Description</label>
                <textarea class="form-control" id="modal-desc-input" name="description" placeholder="Add notes, agenda items, or reminders..." maxlength="2000"></textarea>
                <span class="field-error" data-error-for="description"></span>
              </div>
            </div>
            <div class="modal-footer">
              <button type="button" class="btn btn-secondary" data-close-modal="shared-event-modal">Cancel</button>
              <button type="submit" id="shared-event-submit" class="btn btn-primary">Save Event</button>
            </div>
          </form>
        </div>
      </div>

      <!-- View Event Details Modal -->
      <div id="shared-detail-modal" class="modal-overlay" role="dialog" aria-modal="true" aria-labelledby="detail-modal-title">
        <div class="modal-dialog">
          <div class="modal-header">
            <h3 id="detail-modal-title" class="modal-title">Event Details</h3>
            <button type="button" class="icon-btn" data-close-modal="shared-detail-modal" aria-label="Close modal">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><line x1="18" y1="6" x2="6" y2="18"></line><line x1="6" y1="6" x2="18" y2="18"></line></svg>
            </button>
          </div>
          <div id="shared-detail-body" class="modal-body"></div>
          <div id="shared-detail-footer" class="modal-footer"></div>
        </div>
      </div>

      <!-- Delete Confirmation Modal -->
      <div id="shared-delete-modal" class="modal-overlay" role="dialog" aria-modal="true" aria-labelledby="delete-modal-title">
        <div class="modal-dialog modal-sm">
          <div class="modal-header">
            <h3 id="delete-modal-title" class="modal-title">Delete Event</h3>
            <button type="button" class="icon-btn" data-close-modal="shared-delete-modal" aria-label="Close modal">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><line x1="18" y1="6" x2="6" y2="18"></line><line x1="6" y1="6" x2="18" y2="18"></line></svg>
            </button>
          </div>
          <div class="modal-body">
            <p id="shared-delete-msg" style="color: var(--text-secondary);">Are you sure you want to delete this event? This action cannot be undone.</p>
          </div>
          <div class="modal-footer">
            <button type="button" class="btn btn-secondary" data-close-modal="shared-delete-modal">Cancel</button>
            <button type="button" id="shared-delete-confirm" class="btn btn-danger">Delete Event</button>
          </div>
        </div>
      </div>
    `;
    document.body.appendChild(modalRoot);
  }

  function validateEventFields(form) {
    const field = (name) => form.elements.namedItem(name);
    const title = field("title").value.trim();
    const category = field("category").value;
    const event_date = field("event_date").value.trim();
    const event_time = field("event_time").value.trim();
    const location = field("location").value.trim();
    const description = field("description").value.trim();
    const errors = {};

    if (!title) errors.title = "Event title is required.";
    if (!["Personal", "Education", "Work", "Birthday", "Other"].includes(category)) {
      errors.category = "Please choose a valid category.";
    }
    if (!/^\d{4}-\d{2}-\d{2}$/.test(event_date)) {
      errors.event_date = "Please select a valid date.";
    }
    if (!/^\d{2}:\d{2}$/.test(event_time)) {
      errors.event_time = "Please select a valid time.";
    }

    return {
      payload: { title, category, event_date, event_time, location, description },
      errors,
    };
  }

  function openEventFormModal({ event = null, defaultDate = null, onSaved = null } = {}) {
    const modal = document.getElementById("shared-event-modal");
    const form = document.getElementById("shared-event-form");
    const titleEl = document.getElementById("event-modal-title");
    const alertEl = document.getElementById("shared-event-alert");
    const submitBtn = document.getElementById("shared-event-submit");
    if (!modal || !form) return;

    const field = (name) => form.elements.namedItem(name);

    hideAlert(alertEl);
    setFieldErrors(form, {});
    form.reset();

    if (event) {
      titleEl.textContent = "Edit Event";
      submitBtn.textContent = "Update Event";
      field("event_id").value = event.id;
      field("title").value = event.title || "";
      field("category").value = event.category || "Personal";
      field("event_date").value = event.event_date || "";
      field("event_time").value = event.event_time || "";
      field("location").value = event.location || "";
      field("description").value = event.description || "";
    } else {
      titleEl.textContent = "Add New Event";
      submitBtn.textContent = "Create Event";
      field("event_id").value = "";
      field("category").value = userSettings.default_category || "Personal";
      field("event_date").value = defaultDate || getLocalTodayStr();
      field("event_time").value = "09:00";
    }

    form.onsubmit = async (e) => {
      e.preventDefault();
      hideAlert(alertEl);
      setFieldErrors(form, {});

      const { payload, errors } = validateEventFields(form);
      if (Object.keys(errors).length > 0) {
        setFieldErrors(form, errors);
        return;
      }

      const id = field("event_id").value;
      submitBtn.disabled = true;
      submitBtn.textContent = id ? "Updating..." : "Creating...";

      try {
        if (id) {
          await apiFetch(`/api/events/${id}`, {
            method: "PUT",
            body: JSON.stringify(payload),
          });
          showToast("Event updated successfully.", "success");
        } else {
          await apiFetch("/api/events", {
            method: "POST",
            body: JSON.stringify(payload),
          });
          showToast("Event created successfully.", "success");
        }
        modal.classList.remove("open");
        loadNotifications();
        if (typeof onSaved === "function") await onSaved();
      } catch (err) {
        if (err.errors) setFieldErrors(form, err.errors);
        showAlert(alertEl, err.message || "Could not save event.", "error");
      } finally {
        submitBtn.disabled = false;
        submitBtn.textContent = id ? "Update Event" : "Create Event";
      }
    };

    modal.classList.add("open");
    field("title").focus();
  }

  function openEventDetailsModal(event, { onEdit, onDelete, onToggleStatus } = {}) {
    const modal = document.getElementById("shared-detail-modal");
    const body = document.getElementById("shared-detail-body");
    const footer = document.getElementById("shared-detail-footer");
    if (!modal || !body || !footer) return;

    const isDone = event.status === "completed";
    body.innerHTML = `
      <div class="detail-list">
        <div style="display:flex; gap:8px; flex-wrap:wrap;">
          <span class="badge ${getCategoryBadgeClass(event.category)}">${escapeHtml(event.category)}</span>
          <span class="badge ${isDone ? "badge-completed" : "badge-upcoming"}">${isDone ? "Completed" : "Upcoming"}</span>
        </div>
        <div class="detail-row">
          <span class="detail-label">Title</span>
          <span class="detail-value" style="font-weight:700; font-size:1.1rem;">${escapeHtml(event.title)}</span>
        </div>
        <div class="form-row">
          <div class="detail-row">
            <span class="detail-label">Date</span>
            <span class="detail-value">${escapeHtml(formatDate(event.event_date))}</span>
          </div>
          <div class="detail-row">
            <span class="detail-label">Time</span>
            <span class="detail-value">${escapeHtml(formatTime(event.event_time))}</span>
          </div>
        </div>
        <div class="detail-row">
          <span class="detail-label">Location</span>
          <span class="detail-value">${event.location ? escapeHtml(event.location) : "No location specified"}</span>
        </div>
        <div class="detail-row">
          <span class="detail-label">Description</span>
          <span class="detail-value" style="white-space:pre-wrap;">${event.description ? escapeHtml(event.description) : "No description added."}</span>
        </div>
      </div>
    `;

    footer.innerHTML = `
      <button type="button" class="btn btn-secondary btn-sm" id="detail-toggle-btn">${isDone ? "Mark Upcoming" : "Mark Completed"}</button>
      <button type="button" class="btn btn-soft btn-sm" id="detail-edit-btn">Edit</button>
      <button type="button" class="btn btn-danger btn-sm" id="detail-delete-btn">Delete</button>
    `;

    document.getElementById("detail-toggle-btn").onclick = async () => {
      modal.classList.remove("open");
      if (onToggleStatus) await onToggleStatus(event);
    };
    document.getElementById("detail-edit-btn").onclick = () => {
      modal.classList.remove("open");
      if (onEdit) onEdit(event);
    };
    document.getElementById("detail-delete-btn").onclick = () => {
      modal.classList.remove("open");
      if (onDelete) onDelete(event);
    };

    modal.classList.add("open");
  }

  function openDeleteConfirmModal(event, onDeleted) {
    const modal = document.getElementById("shared-delete-modal");
    const msg = document.getElementById("shared-delete-msg");
    const confirmBtn = document.getElementById("shared-delete-confirm");
    if (!modal || !confirmBtn) return;

    msg.textContent = `Are you sure you want to delete "${event.title}"? This action cannot be undone.`;
    confirmBtn.disabled = false;
    confirmBtn.textContent = "Delete Event";

    confirmBtn.onclick = async () => {
      confirmBtn.disabled = true;
      confirmBtn.textContent = "Deleting...";
      try {
        await apiFetch(`/api/events/${event.id}`, { method: "DELETE" });
        modal.classList.remove("open");
        showToast("Event deleted.", "success");
        loadNotifications();
        if (typeof onDeleted === "function") await onDeleted();
      } catch (err) {
        showToast(err.message || "Failed to delete event.", "error");
        confirmBtn.disabled = false;
        confirmBtn.textContent = "Delete Event";
      }
    };

    modal.classList.add("open");
  }

  return {
    escapeHtml,
    getLocalNowParam,
    getLocalTodayStr,
    formatDate,
    formatTime,
    getCategoryBadgeClass,
    getInitials,
    ensureCsrfToken,
    apiFetch,
    showToast,
    setFieldErrors,
    showAlert,
    hideAlert,
    requireAuth,
    getUser,
    getUserSettings,
    setUserSettings,
    loadUserSettings,
    applyTheme,
    updateShellUser,
    loadNotifications,
    initProtectedPage,
    bindModalCloseHandlers,
    closeAllModals,
    validateEventFields,
    openEventFormModal,
    openEventDetailsModal,
    openDeleteConfirmModal,
  };
})();
