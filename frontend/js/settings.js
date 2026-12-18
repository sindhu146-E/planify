/**
 * Planify Settings Controller
 */
document.addEventListener("DOMContentLoaded", async () => {
  const user = await Planify.initProtectedPage({
    mountShell: true,
    active: "settings",
    title: "Settings",
  });
  if (!user) return;

  const form = document.getElementById("settings-form");
  const alertEl = document.getElementById("settings-alert");
  const saveBtn = document.getElementById("save-settings-btn");
  const resetBtn = document.getElementById("reset-settings-btn");
  const testAlertBtn = document.getElementById("test-reminder-btn");
  const exportCsvBtn = document.getElementById("export-csv-btn");
  const exportJsonBtn = document.getElementById("export-json-btn");

  const themeRadios = Array.from(form.querySelectorAll('input[name="theme"]'));
  const themeCards = Array.from(form.querySelectorAll("[data-theme-card]"));

  function highlightThemeCard(themeVal) {
    themeCards.forEach((card) => {
      card.classList.toggle("active", card.getAttribute("data-theme-card") === themeVal);
    });
  }

  function populateForm(settings) {
    const theme = settings.theme || "light";
    themeRadios.forEach((r) => {
      r.checked = r.value === theme;
    });
    highlightThemeCard(theme);

    form.elements.namedItem("time_format").value = settings.time_format || "12h";
    form.elements.namedItem("week_start").value = settings.week_start || "sunday";
    form.elements.namedItem("default_category").value = settings.default_category || "Personal";
    form.elements.namedItem("reminder_lead_minutes").value = String(settings.reminder_lead_minutes ?? 0);
    form.elements.namedItem("desktop_alerts_enabled").checked = settings.desktop_alerts_enabled !== false;
    form.elements.namedItem("sound_enabled").checked = settings.sound_enabled !== false;
  }

  // Live theme preview as user clicks a theme card
  themeRadios.forEach((radio) => {
    radio.addEventListener("change", () => {
      if (radio.checked) {
        highlightThemeCard(radio.value);
        Planify.applyTheme(radio.value);
      }
    });
  });

  // Sync if user toggles theme via the topbar moon/sun icon while on Settings
  window.addEventListener("planify:settings-changed", (e) => {
    if (e.detail) populateForm(e.detail);
  });

  populateForm(Planify.getUserSettings());

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    Planify.hideAlert(alertEl);

    const selectedTheme = (themeRadios.find((r) => r.checked) || {}).value || "light";
    const payload = {
      theme: selectedTheme,
      time_format: form.elements.namedItem("time_format").value,
      week_start: form.elements.namedItem("week_start").value,
      default_category: form.elements.namedItem("default_category").value,
      reminder_lead_minutes: Number(form.elements.namedItem("reminder_lead_minutes").value),
      desktop_alerts_enabled: form.elements.namedItem("desktop_alerts_enabled").checked,
      sound_enabled: form.elements.namedItem("sound_enabled").checked,
    };

    saveBtn.disabled = true;
    saveBtn.textContent = "Saving...";

    try {
      const res = await Planify.apiFetch("/api/settings", {
        method: "PUT",
        body: JSON.stringify(payload),
      });
      if (res.settings) {
        Planify.setUserSettings(res.settings);
        populateForm(res.settings);
      }
      Planify.showAlert(alertEl, "Settings saved successfully.", "success");
      Planify.showToast("Settings saved.", "success");
    } catch (err) {
      Planify.showAlert(alertEl, err.message || "Could not save settings.", "error");
    } finally {
      saveBtn.disabled = false;
      saveBtn.textContent = "Save Settings";
    }
  });

  resetBtn.addEventListener("click", async () => {
    const defaults = {
      theme: "light",
      time_format: "12h",
      week_start: "sunday",
      default_category: "Personal",
      reminder_lead_minutes: 0,
      desktop_alerts_enabled: true,
      sound_enabled: true,
    };

    try {
      const res = await Planify.apiFetch("/api/settings", {
        method: "PUT",
        body: JSON.stringify(defaults),
      });
      if (res.settings) {
        Planify.setUserSettings(res.settings);
        populateForm(res.settings);
      }
      Planify.showToast("Settings reset to defaults.", "success");
    } catch (err) {
      Planify.showToast(err.message || "Failed to reset settings.", "error");
    }
  });

  testAlertBtn.addEventListener("click", async () => {
    if (!("Notification" in window)) {
      Planify.showToast("Desktop notifications are not supported by this browser.", "error");
      return;
    }
    if (Notification.permission === "default") {
      const perm = await Notification.requestPermission();
      if (perm !== "granted") {
        Planify.showToast("Permission was not granted for desktop alerts.", "error");
        return;
      }
    } else if (Notification.permission === "denied") {
      Planify.showToast("Notifications are blocked. Enable them in browser site settings.", "error");
      return;
    }

    const now = new Date();
    const hhmm = `${String(now.getHours()).padStart(2, "0")}:${String(now.getMinutes()).padStart(2, "0")}`;
    try {
      const reg = await navigator.serviceWorker?.getRegistration();
      const opts = {
        body: `Test reminder at ${Planify.formatTime(hhmm)} · Planify`,
        tag: "planify-settings-test",
        renotify: true,
        requireInteraction: true,
      };
      if (reg && typeof reg.showNotification === "function") {
        await reg.showNotification("Planify Test Reminder", opts);
      } else {
        new Notification("Planify Test Reminder", opts);
      }
      Planify.showToast("Test desktop alert sent!", "success");
    } catch {
      Planify.showToast("Could not trigger desktop notification.", "error");
    }
  });

  function downloadFile(filename, content, mimeType) {
    const blob = new Blob([content], { type: mimeType });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
  }

  function csvEscape(val) {
    const str = String(val ?? "");
    return `"${str.replace(/"/g, '""')}"`;
  }

  exportCsvBtn.addEventListener("click", async () => {
    try {
      const data = await Planify.apiFetch("/api/events?sort=upcoming");
      const events = data.events || [];
      const headers = ["id", "title", "category", "event_date", "event_time", "location", "status", "description"];
      const rows = [
        headers.join(","),
        ...events.map((ev) => headers.map((h) => csvEscape(ev[h])).join(",")),
      ];
      downloadFile(`planify-events-${Planify.getLocalTodayStr()}.csv`, rows.join("\n"), "text/csv;charset=utf-8;");
      Planify.showToast(`Exported ${events.length} event(s) to CSV.`, "success");
    } catch (err) {
      Planify.showToast(err.message || "Failed to export events.", "error");
    }
  });

  exportJsonBtn.addEventListener("click", async () => {
    try {
      const data = await Planify.apiFetch("/api/events?sort=upcoming");
      const events = data.events || [];
      downloadFile(
        `planify-events-${Planify.getLocalTodayStr()}.json`,
        JSON.stringify({ exported_at: new Date().toISOString(), events }, null, 2),
        "application/json"
      );
      Planify.showToast(`Exported ${events.length} event(s) to JSON.`, "success");
    } catch (err) {
      Planify.showToast(err.message || "Failed to export events.", "error");
    }
  });
});
