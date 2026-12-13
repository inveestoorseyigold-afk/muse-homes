const form = document.querySelector('#otp-inbox-form');
const contactInput = document.querySelector('#otp-inbox-contact');
const status = document.querySelector('#otp-inbox-status');
const messages = document.querySelector('#otp-inbox-messages');
const API_BASE = (window.MUSE_API_BASE || '/api/v1').replace(/\/$/, '');

const params = new URLSearchParams(window.location.search);
contactInput.value = params.get('contact') || '';

function renderMessages(items) {
  messages.replaceChildren();
  if (!items.length) {
    const empty = document.createElement('p');
    empty.className = 'otp-inbox-empty';
    empty.textContent = 'No current code for this address. Request a code from the signup or sign-in page, then refresh here.';
    messages.append(empty);
    return;
  }
  items.forEach(item => {
    const card = document.createElement('article');
    card.className = 'otp-inbox-message';
    const subject = document.createElement('h2');
    subject.textContent = item.subject;
    const code = document.createElement('strong');
    code.className = 'otp-inbox-code';
    code.textContent = item.code;
    const expiry = document.createElement('p');
    expiry.textContent = `Expires ${new Date(item.expires_at).toLocaleTimeString()}`;
    card.append(subject, code, expiry);
    messages.append(card);
  });
}

async function refreshInbox() {
  if (!contactInput.value.trim()) return;
  status.textContent = 'Checking the local inbox…';
  try {
    const url = `${API_BASE}/auth/dev/inbox?contact=${encodeURIComponent(contactInput.value.trim())}`;
    const response = await fetch(url, { headers: { Accept: 'application/json' }, cache: 'no-store' });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.detail || 'The local inbox is unavailable.');
    renderMessages(data.messages || []);
    status.textContent = 'Local inbox updated.';
  } catch (error) {
    messages.replaceChildren();
    status.textContent = error.message;
  }
}

form.addEventListener('submit', event => {
  event.preventDefault();
  refreshInbox();
});

if (contactInput.value) refreshInbox();
