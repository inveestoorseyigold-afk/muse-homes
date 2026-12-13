const accountForm = document.querySelector('#account-form');
const tabs = [...document.querySelectorAll('.account-tab')];
const nameWrap = document.querySelector('#account-name-wrap');
const roleWrap = document.querySelector('#account-role-wrap');
const contactWrap = document.querySelector('#account-contact-wrap');
const otpWrap = document.querySelector('#account-otp-wrap');
const otpActions = document.querySelector('#account-otp-actions');
const codeNote = document.querySelector('#account-code-note');
const accountTitle = document.querySelector('#account-title');
const submitButton = document.querySelector('#account-submit');
const submitLabel = document.querySelector('#account-submit-label');
const status = document.querySelector('#account-status');
const resultPanel = document.querySelector('#account-result');
const resultTitle = document.querySelector('#account-result-title');
const resultCopy = document.querySelector('#account-result-copy');
const resendButton = document.querySelector('#account-resend');
const devInboxLink = document.querySelector('#account-dev-inbox-link');
const API_BASE = (window.MUSE_API_BASE || '/api/v1').replace(/\/$/, '');
const modeFromUrl = new URLSearchParams(window.location.search).get('mode');
let mode = modeFromUrl === 'login' ? 'login' : 'signup';
let step = 'details';
let challengeId = null;
let resendTimer = null;

function setStatus(message) {
  status.textContent = message;
}

function setBusy(isBusy, label) {
  submitButton.disabled = isBusy;
  submitLabel.textContent = label;
}

function clearResendTimer() {
  clearInterval(resendTimer);
  resendTimer = null;
  resendButton.disabled = true;
  resendButton.textContent = 'Resend code';
}

function startResendTimer(seconds = 60) {
  clearResendTimer();
  let remaining = seconds;
  resendButton.textContent = `Resend in ${remaining}s`;
  resendTimer = setInterval(() => {
    remaining -= 1;
    if (remaining <= 0) {
      clearResendTimer();
      resendButton.disabled = false;
      return;
    }
    resendButton.textContent = `Resend in ${remaining}s`;
  }, 1000);
}

function resetToDetails({ clearMessage = true } = {}) {
  clearResendTimer();
  challengeId = null;
  step = 'details';
  nameWrap.hidden = mode !== 'signup';
  roleWrap.hidden = mode !== 'signup';
  contactWrap.hidden = false;
  otpWrap.hidden = true;
  otpActions.hidden = true;
  accountForm.elements.name.required = mode === 'signup';
  accountForm.elements.identity.required = true;
  accountForm.elements.otp.required = false;
  accountForm.elements.otp.value = '';
  codeNote.textContent = 'We’ll send a one-time code to confirm it’s you. No password to remember.';
  submitLabel.textContent = 'Send my code';
  submitButton.disabled = false;
  if (clearMessage) setStatus('');
  devInboxLink.hidden = true;
}

function setMode(nextMode, updateUrl = true) {
  mode = nextMode;
  tabs.forEach(tab => {
    const selected = tab.dataset.mode === mode;
    tab.classList.toggle('active', selected);
    tab.setAttribute('aria-selected', String(selected));
  });
  accountTitle.innerHTML = mode === 'signup'
    ? 'Welcome to<br><span class="serif-accent">Muse Homes.</span>'
    : 'Welcome back to<br><span class="serif-accent">Muse Homes.</span>';
  accountForm.hidden = false;
  resultPanel.hidden = true;
  document.querySelector('.account-tabs').hidden = false;
  resetToDetails();
  if (updateUrl) history.replaceState({}, '', `${window.location.pathname}?mode=${mode}`);
}

async function readResponse(response) {
  const body = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = typeof body.detail === 'string' ? body.detail : 'We could not complete that step. Please try again.';
    throw new Error(detail);
  }
  return body;
}

async function requestCode({ resend = false } = {}) {
  if (!resend && !accountForm.checkValidity()) {
    accountForm.reportValidity();
    return;
  }
  setBusy(true, resend ? 'Sending again…' : 'Sending code…');
  setStatus('');
  const payload = {
    contact: accountForm.elements.identity.value.trim(),
    flow: mode === 'signup' ? 'SIGN_UP' : 'SIGN_IN',
  };
  if (mode === 'signup') {
    payload.full_name = accountForm.elements.name.value.trim();
    payload.role = accountForm.elements.role.value.toUpperCase();
  }
  try {
    const response = await fetch(`${API_BASE}/auth/otp/start`, {
      method: 'POST',
      credentials: 'include',
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
      body: JSON.stringify(payload),
    });
    const data = await readResponse(response);
    challengeId = data.challenge_id;
    step = 'code';
    nameWrap.hidden = true;
    roleWrap.hidden = true;
    contactWrap.hidden = true;
    otpWrap.hidden = false;
    otpActions.hidden = false;
    accountForm.elements.name.required = false;
    accountForm.elements.identity.required = false;
    accountForm.elements.otp.required = true;
    const expiryMinutes = Math.max(1, Math.ceil((Number(data.expires_in_seconds) || 300) / 60));
    codeNote.textContent = `Enter the 6-digit code sent to ${accountForm.elements.identity.value.trim()}. It expires in ${expiryMinutes} minute${expiryMinutes === 1 ? '' : 's'}.`;
    submitLabel.textContent = 'Confirm code';
    accountForm.elements.otp.focus();
    setStatus(data.message || 'Check your phone or email for the code.');
    devInboxLink.hidden = !data.dev_inbox_available;
    if (data.dev_inbox_available) {
      devInboxLink.href = `dev-inbox.html?contact=${encodeURIComponent(accountForm.elements.identity.value.trim())}`;
    }
    startResendTimer(60);
  } catch (error) {
    setStatus(error.message);
  } finally {
    submitButton.disabled = false;
    if (step === 'details') submitLabel.textContent = 'Send my code';
  }
}

async function verifyCode() {
  const code = accountForm.elements.otp.value.trim();
  if (!/^\d{6}$/.test(code)) {
    accountForm.elements.otp.focus();
    setStatus('Enter the 6-digit code we sent you.');
    return;
  }
  setBusy(true, 'Checking code…');
  try {
    const response = await fetch(`${API_BASE}/auth/otp/verify`, {
      method: 'POST',
      credentials: 'include',
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
      body: JSON.stringify({ challenge_id: challengeId, code, client: 'WEB' }),
    });
    const data = await readResponse(response);
    if (data.next_step === 'CREATE_ACCOUNT') {
      throw new Error(data.message || 'No account is registered with this email or phone. Create an account first.');
    }
    clearResendTimer();
    if (data.next_step === 'IDENTITY_VERIFICATION') {
      window.location.assign('identity.html');
      return;
    }
    const roles = Array.isArray(data.account?.roles) ? data.account.roles : [];
    const isOwner = roles.includes('LANDLORD');
    window.location.assign(isOwner ? 'owner-dashboard.html' : 'renter-dashboard.html');
  } catch (error) {
    setStatus(error.message);
    accountForm.elements.otp.focus();
  } finally {
    submitButton.disabled = false;
    if (!accountForm.hidden) {
      submitLabel.textContent = step === 'code' ? 'Confirm code' : 'Send my code';
    }
  }
}

tabs.forEach(tab => tab.addEventListener('click', () => setMode(tab.dataset.mode)));
setMode(mode, false);
accountForm.addEventListener('submit', event => {
  event.preventDefault();
  if (step === 'details') requestCode();
  else verifyCode();
});
resendButton.addEventListener('click', () => {
  if (!resendButton.disabled && step === 'code') requestCode({ resend: true });
});
document.querySelector('#account-change-contact').addEventListener('click', () => {
  resetToDetails();
  accountForm.elements.identity.focus();
});

const slides = [...document.querySelectorAll('.account-story-photo')];
const slideDots = [...document.querySelectorAll('.account-slide-dot')];
let activeSlide = 0;
let slideTimer;

function showSlide(index, restartTimer = true) {
  activeSlide = (index + slides.length) % slides.length;
  slides.forEach((slide, i) => slide.classList.toggle('is-active', i === activeSlide));
  slideDots.forEach((dot, i) => {
    dot.classList.toggle('is-active', i === activeSlide);
    dot.setAttribute('aria-pressed', String(i === activeSlide));
  });
  if (restartTimer) startSlideTimer();
}

function startSlideTimer() {
  clearInterval(slideTimer);
  if (!window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
    slideTimer = setInterval(() => showSlide(activeSlide + 1, false), 6000);
  }
}

slideDots.forEach((dot, index) => dot.addEventListener('click', () => showSlide(index)));
document.addEventListener('visibilitychange', () => {
  if (document.hidden) clearInterval(slideTimer);
  else startSlideTimer();
});
if (slides.length > 1) startSlideTimer();

// ---- Simpler sign-up helpers (UI only; the API calls above are unchanged) ----
(() => {
  const params = new URLSearchParams(window.location.search);
  if (params.get('role') === 'landlord' && accountForm.elements.role) accountForm.elements.role.value = 'landlord';
  const steps = [...document.querySelectorAll('#account-steps li')];
  const stepOne = document.querySelector('#account-step-one');
  const syncSteps = () => {
    const onCode = !otpWrap.hidden;
    steps.forEach((li, i) => {
      const on = onCode ? i === 1 : i === 0;
      li.classList.toggle('is-on', on);
      li.classList.toggle('is-done', onCode && i === 0);
      if (on) li.setAttribute('aria-current', 'step'); else li.removeAttribute('aria-current');
    });
    if (stepOne) stepOne.textContent = mode === 'signup' ? 'Your details' : 'Phone or email';
    document.querySelector('#account-steps').hidden = !resultPanel.hidden;
  };
  new MutationObserver(syncSteps).observe(otpWrap, { attributes: true, attributeFilter: ['hidden'] });
  new MutationObserver(syncSteps).observe(resultPanel, { attributes: true, attributeFilter: ['hidden'] });
  tabs.forEach(tab => tab.addEventListener('click', syncSteps));
  syncSteps();

  // Phone keypad for numbers, email keyboard once an @ or letter appears
  const contact = accountForm.elements.identity;
  const kb = () => { const v = contact.value.trim(); contact.inputMode = (v === '' || /^[+\d\s()-]+$/.test(v)) && !v.includes('@') ? (v === '' ? 'text' : 'tel') : 'email'; };
  contact.addEventListener('input', kb);

  // The code box keeps digits only and confirms itself once all 6 are in
  const otp = accountForm.elements.otp;
  otp.addEventListener('input', () => {
    const digits = otp.value.replace(/\D/g, '').slice(0, 6);
    if (otp.value !== digits) otp.value = digits;
    if (digits.length === 6 && step === 'code' && !submitButton.disabled) accountForm.requestSubmit();
  });
})();
