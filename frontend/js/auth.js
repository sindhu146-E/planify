/**
 * Planify Authentication (Login & Registration)
 */
document.addEventListener("DOMContentLoaded", () => {
  const loginForm = document.getElementById("login-form");
  const registerForm = document.getElementById("register-form");
  const alertEl = document.getElementById("auth-alert");

  if (window.location.protocol === "file:") {
    Planify.showAlert(
      alertEl,
      "Please run the Flask backend and open http://127.0.0.1:5000 instead of opening the HTML file directly.",
      "error"
    );
  }

  if (loginForm) {
    loginForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      Planify.hideAlert(alertEl);
      Planify.setFieldErrors(loginForm, {});

      const email = loginForm.elements.namedItem("email").value.trim();
      const password = loginForm.elements.namedItem("password").value;
      const clientErrors = {};

      if (!email || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) {
        clientErrors.email = "Please enter a valid email address.";
      }
      if (!password) {
        clientErrors.password = "Password is required.";
      }

      if (Object.keys(clientErrors).length > 0) {
        Planify.setFieldErrors(loginForm, clientErrors);
        Planify.showAlert(alertEl, Object.values(clientErrors)[0], "error");
        loginForm.querySelector(".is-invalid")?.focus();
        return;
      }

      const submitBtn = loginForm.querySelector('button[type="submit"]');
      submitBtn.disabled = true;
      submitBtn.textContent = "Signing in...";

      try {
        await Planify.apiFetch("/api/login", {
          method: "POST",
          body: JSON.stringify({ email, password }),
          skipAuthRedirect: true,
        });
        window.location.href = "/dashboard.html";
      } catch (err) {
        Planify.showAlert(alertEl, err.message || "Invalid email or password.", "error");
        submitBtn.disabled = false;
        submitBtn.textContent = "Sign In";
      }
    });
  }

  if (registerForm) {
    registerForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      const submitBtn = registerForm.querySelector('button[type="submit"]');
      try {
        Planify.hideAlert(alertEl);
        Planify.setFieldErrors(registerForm, {});

        const nameEl = registerForm.elements.namedItem("name");
        const emailEl = registerForm.elements.namedItem("email");
        const passEl = registerForm.elements.namedItem("password");
        const confirmEl = registerForm.elements.namedItem("confirm_password");

        const name = (nameEl?.value || "").trim();
        const email = (emailEl?.value || "").trim();
        const password = passEl?.value || "";
        const confirmPassword = confirmEl?.value || "";
        const clientErrors = {};

        if (name.length < 2) {
          clientErrors.name = "Full name must be at least 2 characters.";
        }
        if (!email || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) {
          clientErrors.email = "Please enter a valid email address.";
        }
        if (password.length < 8 || !/[A-Za-z]/.test(password) || !/\d/.test(password)) {
          clientErrors.password = "Use 8+ characters with at least one letter and one number.";
        }
        if (password !== confirmPassword) {
          clientErrors.confirm_password = "Passwords do not match.";
        }

        if (Object.keys(clientErrors).length > 0) {
          Planify.setFieldErrors(registerForm, clientErrors);
          Planify.showAlert(alertEl, Object.values(clientErrors)[0], "error");
          registerForm.querySelector(".is-invalid")?.focus();
          return;
        }

        submitBtn.disabled = true;
        submitBtn.textContent = "Creating account...";

        await Planify.apiFetch("/api/register", {
          method: "POST",
          body: JSON.stringify({
            name,
            email,
            password,
            confirm_password: confirmPassword,
          }),
          skipAuthRedirect: true,
        });
        window.location.href = "/dashboard.html";
      } catch (err) {
        if (err.errors && Object.keys(err.errors).length > 0) {
          Planify.setFieldErrors(registerForm, err.errors);
        }
        Planify.showAlert(alertEl, err.message || "Registration failed.", "error");
        if (submitBtn) {
          submitBtn.disabled = false;
          submitBtn.textContent = "Create Account";
        }
      }
    });
  }

  // Prefetch CSRF token and check existing session in the background
  (async () => {
    try {
      await Planify.ensureCsrfToken();
      const me = await Planify.apiFetch("/api/me", { skipAuthRedirect: true });
      if (me && me.user) {
        window.location.href = "/dashboard.html";
      }
    } catch {
      // Expected when not logged in or if backend is unreachable (handled on submit)
    }
  })();
});
