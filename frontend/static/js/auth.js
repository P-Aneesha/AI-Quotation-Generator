/* QuoteFlow AI — Real Django Session Authentication */
(function (window) {
  'use strict';

  function getCsrfToken() {
    var match = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
    return match ? decodeURIComponent(match[1]) : '';
  }

  async function authRequest(path, payload) {
    var res = await fetch('/api' + path, {
      method: 'POST',
      credentials: 'same-origin',
      headers: {
        'Accept': 'application/json',
        'Content-Type': 'application/json',
        'X-CSRFToken': getCsrfToken()
      },
      body: payload ? JSON.stringify(payload) : '{}'
    });
    var data = await res.json().catch(function () { return {}; });
    if (!res.ok) {
      throw new Error(data.detail || 'Authentication request failed (' + res.status + ').');
    }
    return data;
  }

  function emailValid(value) {
    return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(value);
  }

  function showAlert(message, type) {
    var el = document.getElementById('authAlert');
    if (!el) return;
    el.textContent = message;
    el.className = 'auth-alert show ' + (type || 'error');
  }

  function clearAlert() {
    var el = document.getElementById('authAlert');
    if (el) { el.textContent = ''; el.className = 'auth-alert'; }
  }

  function setSubmitting(form, busy, label) {
    var btn = form.querySelector('button[type="submit"]');
    if (!btn) return;
    btn.disabled = busy;
    var span = btn.querySelector('span');
    if (span && label) span.textContent = label;
  }

  function passwordStrength(value) {
    var score = 0;
    if (value.length >= 8) score++;
    if (/[A-Z]/.test(value) && /[a-z]/.test(value)) score++;
    if (/\d/.test(value)) score++;
    if (/[^A-Za-z0-9]/.test(value)) score++;
    var el = document.getElementById('passwordStrength');
    if (el) {
      el.setAttribute('data-level', String(score));
      var small = el.querySelector('small');
      if (small) {
        small.textContent = ['Use at least 8 characters', 'Weak password', 'Fair password', 'Good password', 'Strong password'][score];
      }
    }
  }

  async function logout() {
    try {
      await authRequest('/auth/logout/', {});
    } catch (_) {}
    window.location.href = '/login/';
  }

  function initAuthPage() {
    document.querySelectorAll('[data-toggle-password]').forEach(function (button) {
      button.addEventListener('click', function () {
        var input = document.getElementById(button.getAttribute('data-toggle-password'));
        if (!input) return;
        var show = input.type === 'password';
        input.type = show ? 'text' : 'password';
        button.innerHTML = show ? '<i class="bi bi-eye-slash"></i>' : '<i class="bi bi-eye"></i>';
        button.setAttribute('aria-label', show ? 'Hide password' : 'Show password');
      });
    });

    var loginForm = document.getElementById('loginForm');
    if (loginForm) {
      loginForm.addEventListener('submit', async function (event) {
        event.preventDefault();
        clearAlert();
        var email = document.getElementById('loginEmail').value.trim().toLowerCase();
        var password = document.getElementById('loginPassword').value;
        var rememberEl = document.getElementById('rememberMe');
        var remember = rememberEl ? rememberEl.checked : true;

        if (!emailValid(email) || !password) {
          showAlert('Enter a valid email address and password.');
          return;
        }
        setSubmitting(loginForm, true, 'Signing in...');
        try {
          await authRequest('/auth/login/', { email: email, password: password, remember: remember });
          window.location.href = '/';
        } catch (err) {
          showAlert(err.message || 'Could not sign in. Please check your credentials.');
          setSubmitting(loginForm, false, 'Sign in');
        }
      });
    }

    var registerForm = document.getElementById('registerForm');
    if (registerForm) {
      var pass = document.getElementById('registerPassword');
      if (pass) pass.addEventListener('input', function () { passwordStrength(pass.value); });

      registerForm.addEventListener('submit', async function (event) {
        event.preventDefault();
        clearAlert();
        var name = document.getElementById('registerName').value.trim();
        var company = document.getElementById('registerCompany').value.trim();
        var email = document.getElementById('registerEmail').value.trim().toLowerCase();
        var password = pass.value;
        var confirm = document.getElementById('registerConfirm').value;

        if (name.length < 2) { showAlert('Enter your full name (at least 2 characters).'); return; }
        if (!emailValid(email)) { showAlert('Enter a valid email address.'); return; }
        if (password.length < 8) { showAlert('Your password must contain at least 8 characters.'); return; }
        if (password !== confirm) { showAlert('The passwords do not match. Please try again.'); return; }
        var terms = document.getElementById('acceptTerms');
        if (terms && !terms.checked) { showAlert('Please confirm the account agreement checkbox.'); return; }

        setSubmitting(registerForm, true, 'Creating account...');
        try {
          await authRequest('/auth/register/', {
            name: name,
            company: company,
            email: email,
            password: password
          });
          window.location.href = '/';
        } catch (err) {
          showAlert(err.message || 'Could not create your account. Please try again.');
          setSubmitting(registerForm, false, 'Create account');
        }
      });
    }

    var forgot = document.getElementById('forgotPasswordLink');
    if (forgot) {
      forgot.addEventListener('click', function (event) {
        event.preventDefault();
        showAlert('Ask your workspace administrator to reset your password via Django Admin.', 'error');
      });
    }
  }

  function initProtectedPage() {
    if (document.body.getAttribute('data-requires-auth') !== 'true') return;
    document.querySelectorAll('[data-auth-logout]').forEach(function (el) {
      el.addEventListener('click', function (event) {
        event.preventDefault();
        logout();
      });
    });

    if (window.QuoteStore && QuoteStore.ready) {
      QuoteStore.ready.then(function () {
        var user = QuoteStore.getUser();
        if (!user) return;
        document.querySelectorAll('[data-auth-user-name]').forEach(function (el) {
          el.textContent = user.name || 'Workspace Owner';
        });
        document.querySelectorAll('[data-auth-user-email]').forEach(function (el) {
          el.textContent = user.email || '';
        });
      });
    }
  }

  document.addEventListener('DOMContentLoaded', function () {
    initAuthPage();
    initProtectedPage();
  });

  window.QuoteFlowAuth = { logout: logout };
})(window);
