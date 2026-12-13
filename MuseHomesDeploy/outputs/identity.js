const API_BASE = (window.MUSE_API_BASE || '/api/v1').replace(/\/$/, '');
const statusTitle = document.querySelector('#identity-status-title');
const statusCopy = document.querySelector('#identity-status-copy');
const feedback = document.querySelector('#identity-feedback');
const signOutButton = document.querySelector('#identity-sign-out');
const retryButton = document.querySelector('#identity-retry');
const followupLink = document.querySelector('#identity-followup');
const setupSteps = [...document.querySelectorAll('#identity-steps [data-step]')];
const identityLede = document.querySelector('#identity-lede');
const setupStepsPanel = document.querySelector('#identity-steps');
const accountPrivacyNote = document.querySelector('.identity-privacy-note');
const primaryLink = document.querySelector('#identity-primary');
const primaryLabel = document.querySelector('#identity-primary-label');

function setProgress(doneCount, currentIndex, labels = []) {
  setupSteps.forEach((item, index) => {
    item.classList.toggle('is-complete', index < doneCount);
    item.classList.toggle('is-current', index === currentIndex);
    if (index === currentIndex) item.setAttribute('aria-current', 'step');
    else item.removeAttribute('aria-current');
    const state = item.querySelector('.identity-step-state');
    state.textContent = labels[index] || (index < doneCount ? 'Done' : index === currentIndex ? 'Next' : 'Waiting');
  });
}

function showSignedOutState() {
  statusTitle.textContent = 'Sign in to view your account setup';
  statusCopy.textContent = 'Use the email or phone number you confirmed to continue.';
  identityLede.textContent = 'Your account progress is private. Sign in to see the identity-check status and next step.';
  setupStepsPanel.hidden = true;
  accountPrivacyNote.hidden = true;
  followupLink.hidden = true;
  retryButton.hidden = true;
  signOutButton.hidden = true;
  setupStepsPanel.hidden = true;
  primaryLink.href = 'auth.html?mode=login';
  primaryLabel.textContent = 'Sign in';
}

async function readJson(response) {
  const body = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(typeof body.detail === 'string' ? body.detail : 'We could not load your account status.');
  return body;
}

async function loadIdentityStatus() {
  retryButton.hidden = true;
  feedback.textContent = '';
  try {
    const response = await fetch(`${API_BASE}/identity/status`, {
      credentials: 'include',
      headers: { Accept: 'application/json' },
    });
    if (response.status === 401) {
      showSignedOutState();
      return;
    }
    const state = await readJson(response);
    setupStepsPanel.hidden = false;
    accountPrivacyNote.hidden = false;
    signOutButton.hidden = false;
    primaryLink.href = 'homes.html';
    primaryLabel.textContent = 'Explore homes';
    followupLink.hidden = true;
    if (state.next_step === 'DASHBOARD') {
      setProgress(3, -1, ['Done', 'Done', 'Done']);
      statusTitle.textContent = 'Identity check complete';
      statusCopy.textContent = 'Your identity check is complete. Your account workspace is the next step.';
      identityLede.textContent = 'The identity check is complete. Continue to the next part of your account setup.';
      try {
        const accountResponse = await fetch(`${API_BASE}/auth/me`, {
          credentials: 'include',
          headers: { Accept: 'application/json' },
        });
        if (accountResponse.status === 401) {
          showSignedOutState();
          return;
        }
        const account = await readJson(accountResponse);
        const isOwner = Array.isArray(account.roles) && account.roles.includes('LANDLORD');
        primaryLink.href = isOwner ? 'owner-dashboard.html' : 'renter-dashboard.html';
        primaryLabel.textContent = isOwner ? 'Open owner workspace' : 'Open renter workspace';
      } catch {
        statusCopy.textContent = 'Your identity check is complete. Sign in again if you cannot continue to your workspace.';
        primaryLink.href = 'auth.html?mode=login';
        primaryLabel.textContent = 'Sign in again';
      }
      return;
    }
    if (state.next_step === 'WAIT_FOR_PROVIDER') {
      setProgress(1, 1, ['Done', 'In progress', 'Waiting']);
      statusTitle.textContent = 'Identity check in progress';
      statusCopy.textContent = state.message;
      return;
    }
    if (state.next_step === 'REVIEW') {
      setProgress(1, 1, ['Done', 'Needs review', 'Waiting']);
      statusTitle.textContent = 'This check needs more review';
      statusCopy.textContent = state.message;
      followupLink.hidden = false;
      return;
    }
    if (state.next_step === 'CONTACT_SUPPORT') {
      setProgress(1, 1, ['Done', 'Follow-up needed', 'Waiting']);
      statusTitle.textContent = 'Get help with your identity check';
      statusCopy.textContent = state.message;
      followupLink.hidden = false;
      return;
    }
    setProgress(1, 1, ['Done', 'Provider setup', 'Waiting']);
    identityLede.textContent = 'Your email or phone is confirmed. Before the identity check can start, we’ll show who handles it, what information is used and why.';
    statusTitle.textContent = 'Your contact is confirmed';
    statusCopy.textContent = state.message;
  } catch (error) {
    statusTitle.textContent = 'We could not load your status';
    statusCopy.textContent = 'Check your connection, then try again. Your identity number is not needed here.';
    feedback.textContent = error instanceof TypeError
      ? 'The account service could not be reached.'
      : error.message;
    setupStepsPanel.hidden = true;
    signOutButton.hidden = true;
    retryButton.hidden = false;
  }
}

signOutButton.addEventListener('click', async () => {
  signOutButton.disabled = true;
  feedback.textContent = 'Signing out…';
  try {
    const response = await fetch(`${API_BASE}/auth/sign-out`, {
      method: 'POST',
      credentials: 'include',
      headers: { Accept: 'application/json' },
    });
    if (!response.ok && response.status !== 204) throw new Error('We could not sign out. Please try again.');
    window.location.assign('index.html');
  } catch (error) {
    feedback.textContent = error.message;
    signOutButton.disabled = false;
  }
});

retryButton.addEventListener('click', loadIdentityStatus);

setProgress(0, -1, ['Waiting', 'Waiting', 'Waiting']);
setupStepsPanel.hidden = true;
signOutButton.hidden = true;
loadIdentityStatus();
