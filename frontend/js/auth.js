const API = "http://localhost:5000/api";

// ── Tab switching ─────────────────────────────────
document.getElementById("tabLogin").addEventListener("click", function() {
  document.getElementById("loginPanel").style.display = "block";
  document.getElementById("registerPanel").style.display = "none";
  document.getElementById("otpPanel").style.display = "none";
  document.getElementById("tabLogin").classList.add("active");
  document.getElementById("tabRegister").classList.remove("active");
});

document.getElementById("tabRegister").addEventListener("click", function() {
  document.getElementById("loginPanel").style.display = "none";
  document.getElementById("registerPanel").style.display = "block";
  document.getElementById("otpPanel").style.display = "none";
  document.getElementById("tabRegister").classList.add("active");
  document.getElementById("tabLogin").classList.remove("active");
});

// ── Password toggles ──────────────────────────────
document.getElementById("loginPwToggle").addEventListener("click", function() {
  var el = document.getElementById("loginPassword");
  el.type = el.type === "password" ? "text" : "password";
  this.textContent = el.type === "password" ? "👁" : "🙈";
});

document.getElementById("regPwToggle").addEventListener("click", function() {
  var el = document.getElementById("regPassword");
  el.type = el.type === "password" ? "text" : "password";
  this.textContent = el.type === "password" ? "👁" : "🙈";
});

// ── Helpers ───────────────────────────────────────
function showError(id, msg) {
  var el = document.getElementById(id);
  el.textContent = msg;
  el.style.display = msg ? "block" : "none";
}

function saveAndRedirect(data) {
  localStorage.setItem("cv_token", data.token);
  localStorage.setItem("cv_user", JSON.stringify(data.user));
  window.location.href = "/dashboard.html";
}

// ── OTP state ─────────────────────────────────────
var pendingEmail = "";
var resendTimer = null;

function showOtpPanel(email) {
  pendingEmail = email;
  document.getElementById("loginPanel").style.display = "none";
  document.getElementById("registerPanel").style.display = "none";
  document.getElementById("otpPanel").style.display = "block";
  document.getElementById("otpEmailDisplay").textContent = email;
  showError("otpError", "");
  resetOtpInputs();
  startResendCountdown(60);
}

function resetOtpInputs() {
  var digits = document.querySelectorAll(".otp-digit");
  digits.forEach(function(d) {
    d.value = "";
    d.classList.remove("filled", "error");
  });
  digits[0].focus();
  updateVerifyBtn();
}

function getOtpValue() {
  return Array.from(document.querySelectorAll(".otp-digit")).map(function(d) { return d.value; }).join("");
}

function updateVerifyBtn() {
  var otp = getOtpValue();
  document.getElementById("otpVerifyBtn").disabled = otp.length !== 6;
}

// ── OTP digit input behaviour ─────────────────────
document.querySelectorAll(".otp-digit").forEach(function(input, idx, all) {
  input.addEventListener("input", function(e) {
    var val = this.value.replace(/\D/g, "");
    // Handle paste of full OTP into one box
    if (val.length > 1) {
      var chars = val.slice(0, 6).split("");
      chars.forEach(function(c, i) {
        if (all[i]) { all[i].value = c; all[i].classList.add("filled"); all[i].classList.remove("error"); }
      });
      var nextIdx = Math.min(chars.length, 5);
      all[nextIdx].focus();
      updateVerifyBtn();
      return;
    }
    this.value = val;
    if (val) {
      this.classList.add("filled");
      this.classList.remove("error");
      if (idx < all.length - 1) all[idx + 1].focus();
    } else {
      this.classList.remove("filled");
    }
    updateVerifyBtn();
  });

  input.addEventListener("keydown", function(e) {
    if (e.key === "Backspace" && !this.value && idx > 0) {
      all[idx - 1].focus();
      all[idx - 1].value = "";
      all[idx - 1].classList.remove("filled");
      updateVerifyBtn();
    }
    if (e.key === "ArrowLeft" && idx > 0) all[idx - 1].focus();
    if (e.key === "ArrowRight" && idx < all.length - 1) all[idx + 1].focus();
  });

  // Allow re-clicking a filled box to clear it
  input.addEventListener("click", function() { this.select(); });
});

// ── Verify OTP ────────────────────────────────────
document.getElementById("otpVerifyBtn").addEventListener("click", async function() {
  var otp = getOtpValue();
  if (otp.length !== 6) return;

  showError("otpError", "");
  this.disabled = true;
  this.textContent = "Verifying…";

  try {
    var r = await fetch(API + "/auth/verify-otp", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email: pendingEmail, otp: otp }),
    });
    var data = await r.json();
    if (!r.ok) {
      // Shake error animation
      document.querySelectorAll(".otp-digit").forEach(function(d) { d.classList.add("error"); });
      setTimeout(function() {
        document.querySelectorAll(".otp-digit").forEach(function(d) { d.classList.remove("error"); });
      }, 500);
      throw new Error(data.message);
    }
    saveAndRedirect(data);
  } catch(err) {
    showError("otpError", err.message);
    this.disabled = false;
    this.textContent = "Verify & Activate";
  }
});

// ── Resend OTP ────────────────────────────────────
function startResendCountdown(seconds) {
  var btn = document.getElementById("otpResendBtn");
  var countdown = document.getElementById("otpCountdown");
  btn.disabled = true;
  if (resendTimer) clearInterval(resendTimer);
  var remaining = seconds;
  countdown.textContent = "(" + remaining + "s)";
  resendTimer = setInterval(function() {
    remaining--;
    countdown.textContent = "(" + remaining + "s)";
    if (remaining <= 0) {
      clearInterval(resendTimer);
      btn.disabled = false;
      countdown.textContent = "";
    }
  }, 1000);
}

document.getElementById("otpResendBtn").addEventListener("click", async function() {
  this.disabled = true;
  showError("otpError", "");
  try {
    var r = await fetch(API + "/auth/resend-otp", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email: pendingEmail }),
    });
    var data = await r.json();
    if (!r.ok) throw new Error(data.message);
    resetOtpInputs();
    startResendCountdown(60);
    // Show success briefly
    showError("otpError", ""); 
    var info = document.getElementById("otpError");
    info.textContent = "New code sent! Check your inbox.";
    info.style.display = "block";
    info.style.color = "#5F6DF0";
    info.style.background = "rgba(95,109,240,0.08)";
    info.style.borderColor = "rgba(95,109,240,0.2)";
    setTimeout(function() { info.style.display = "none"; info.style.color = ""; info.style.background = ""; info.style.borderColor = ""; }, 4000);
  } catch(err) {
    showError("otpError", err.message);
    this.disabled = false;
  }
});

// ── Back button ───────────────────────────────────
document.getElementById("otpBackBtn").addEventListener("click", function() {
  if (resendTimer) clearInterval(resendTimer);
  document.getElementById("otpPanel").style.display = "none";
  document.getElementById("registerPanel").style.display = "block";
  document.getElementById("tabRegister").classList.add("active");
  document.getElementById("tabLogin").classList.remove("active");
});

// ── Login form ────────────────────────────────────
document.getElementById("loginForm").addEventListener("submit", async function(e) {
  e.preventDefault();
  showError("loginError", "");
  var btn = document.getElementById("loginBtn");
  btn.disabled = true;
  btn.textContent = "Signing in...";
  try {
    var r = await fetch(API + "/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        email: document.getElementById("loginEmail").value.trim(),
        password: document.getElementById("loginPassword").value,
      }),
    });
    var data = await r.json();
    if (!r.ok) {
      // If unverified, redirect to OTP panel
      if (data.pendingVerification && data.email) {
        showOtpPanel(data.email);
        btn.disabled = false;
        btn.textContent = "Sign In";
        return;
      }
      throw new Error(data.message);
    }
    saveAndRedirect(data);
  } catch(err) {
    showError("loginError", err.message);
    btn.disabled = false;
    btn.textContent = "Sign In";
  }
});

// ── Register form ─────────────────────────────────
document.getElementById("registerForm").addEventListener("submit", async function(e) {
  e.preventDefault();
  showError("registerError", "");
  var btn = document.getElementById("registerBtn");
  btn.disabled = true;
  btn.textContent = "Sending code...";
  try {
    var r = await fetch(API + "/auth/register", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        name: document.getElementById("regName").value.trim(),
        email: document.getElementById("regEmail").value.trim(),
        password: document.getElementById("regPassword").value,
      }),
    });
    var data = await r.json();
    if (!r.ok) throw new Error(data.message);
    // Always expect pendingVerification for email signups
    if (data.pendingVerification) {
      showOtpPanel(data.email);
    } else {
      saveAndRedirect(data);
    }
  } catch(err) {
    showError("registerError", err.message);
  } finally {
    btn.disabled = false;
    btn.textContent = "Create Account";
  }
});

// ── Google login (COMPLETELY UNTOUCHED) ──────────
window.handleGoogleLogin = async function(response) {
  try {
    var r = await fetch(API + "/auth/google", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ idToken: response.credential }),
    });
    var data = await r.json();
    if (!r.ok) throw new Error(data.message);
    saveAndRedirect(data);
  } catch(err) {
    showError("loginError", err.message);
  }
};

if (localStorage.getItem("cv_token")) {
  window.location.href = "/dashboard.html";
}
