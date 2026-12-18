/**
 * Planify Profile Controller
 */
document.addEventListener("DOMContentLoaded", async () => {
  const user = await Planify.initProtectedPage({
    mountShell: true,
    active: "profile",
    title: "Profile",
  });
  if (!user) return;

  const avatarEl = document.getElementById("profile-avatar-lg");
  const nameDisplay = document.getElementById("profile-display-name");
  const emailDisplay = document.getElementById("profile-display-email");
  const createdDisplay = document.getElementById("profile-created-at");
  const nameInput = document.getElementById("profile-name-input");
  const emailReadonly = document.getElementById("profile-email-readonly");

  const nameForm = document.getElementById("profile-name-form");
  const nameAlert = document.getElementById("profile-name-alert");
  const passwordForm = document.getElementById("profile-password-form");
  const passwordAlert = document.getElementById("profile-password-alert");

  function renderProfile(profileUser, stats = {}) {
    avatarEl.textContent = Planify.getInitials(profileUser.name);
    nameDisplay.textContent = profileUser.name;
    emailDisplay.textContent = profileUser.email;
    nameInput.value = profileUser.name;
    emailReadonly.value = profileUser.email;

    if (profileUser.created_at) {
      const joined = new Date(profileUser.created_at).toLocaleDateString(undefined, {
        month: "long",
        day: "numeric",
        year: "numeric",
      });
      createdDisplay.textContent = `Member since ${joined}`;
    }

    document.getElementById("profile-stat-total").textContent = stats.total_events ?? 0;
    document.getElementById("profile-stat-completed").textContent = stats.completed_events ?? 0;
    Planify.updateShellUser(profileUser);
  }

  async function loadProfile() {
    try {
      const data = await Planify.apiFetch("/api/profile");
      renderProfile(data.user, data.stats);
    } catch (err) {
      Planify.showToast(err.message || "Failed to load profile.", "error");
    }
  }

  nameForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    Planify.hideAlert(nameAlert);
    Planify.setFieldErrors(nameForm, {});

    const name = nameInput.value.trim();
    if (name.length < 2) {
      Planify.setFieldErrors(nameForm, { name: "Full name must be at least 2 characters." });
      return;
    }

    const btn = document.getElementById("save-name-btn");
    btn.disabled = true;
    btn.textContent = "Saving...";

    try {
      const res = await Planify.apiFetch("/api/profile", {
        method: "PUT",
        body: JSON.stringify({ name }),
      });
      renderProfile(res.user, {
        total_events: document.getElementById("profile-stat-total").textContent,
        completed_events: document.getElementById("profile-stat-completed").textContent,
      });
      Planify.showAlert(nameAlert, "Your name has been updated.", "success");
      Planify.showToast("Profile updated.", "success");
    } catch (err) {
      if (err.errors) Planify.setFieldErrors(nameForm, err.errors);
      Planify.showAlert(nameAlert, err.message || "Could not update name.", "error");
    } finally {
      btn.disabled = false;
      btn.textContent = "Save Changes";
    }
  });

  passwordForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    Planify.hideAlert(passwordAlert);
    Planify.setFieldErrors(passwordForm, {});

    const current_password = passwordForm.elements.namedItem("current_password").value;
    const new_password = passwordForm.elements.namedItem("new_password").value;
    const confirm_new_password = passwordForm.elements.namedItem("confirm_new_password").value;
    const errors = {};

    if (!current_password) {
      errors.current_password = "Current password is required.";
    }
    if (new_password.length < 8 || !/[A-Za-z]/.test(new_password) || !/\d/.test(new_password)) {
      errors.new_password = "Use 8+ characters with at least one letter and one number.";
    }
    if (new_password !== confirm_new_password) {
      errors.confirm_new_password = "New passwords do not match.";
    }

    if (Object.keys(errors).length > 0) {
      Planify.setFieldErrors(passwordForm, errors);
      return;
    }

    const btn = document.getElementById("save-password-btn");
    btn.disabled = true;
    btn.textContent = "Updating...";

    try {
      await Planify.apiFetch("/api/profile", {
        method: "PUT",
        body: JSON.stringify({
          current_password,
          new_password,
          confirm_new_password,
        }),
      });
      passwordForm.reset();
      Planify.showAlert(passwordAlert, "Your password has been changed.", "success");
      Planify.showToast("Password updated.", "success");
    } catch (err) {
      if (err.errors) Planify.setFieldErrors(passwordForm, err.errors);
      Planify.showAlert(passwordAlert, err.message || "Could not update password.", "error");
    } finally {
      btn.disabled = false;
      btn.textContent = "Update Password";
    }
  });

  document.getElementById("profile-logout-btn").addEventListener("click", async () => {
    try {
      await Planify.apiFetch("/api/logout", { method: "POST" });
      window.location.href = "/login.html";
    } catch (err) {
      Planify.showToast(err.message || "Logout failed.", "error");
    }
  });

  await loadProfile();
});
