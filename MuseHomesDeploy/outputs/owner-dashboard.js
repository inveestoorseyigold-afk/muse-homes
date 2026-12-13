const ownerMenu = document.querySelector('.workspace-menu');
const ownerSidebar = document.querySelector('.workspace-sidebar');
ownerMenu?.addEventListener('click', () => {
  const expanded = ownerMenu.getAttribute('aria-expanded') === 'true';
  ownerMenu.setAttribute('aria-expanded', String(!expanded));
  ownerMenu.setAttribute('aria-label', expanded ? 'Open workspace menu' : 'Close workspace menu');
  ownerSidebar.classList.toggle('is-open', !expanded);
});

const dialog = document.querySelector('#listing-dialog');
const listingForm = document.querySelector('#listing-form');
const steps = [...document.querySelectorAll('.listing-step')];
const stepLabels = [...document.querySelectorAll('[data-step-label]')];
const back = document.querySelector('#listing-back');
const next = document.querySelector('#listing-next');
const submit = document.querySelector('#listing-submit');
const feedback = document.querySelector('#listing-feedback');
let currentStep = 1;

document.querySelectorAll('[data-open-listing]').forEach(button => button.addEventListener('click', () => {
  currentStep = 1;
  renderStep();
  dialog.showModal();
}));

function renderStep() {
  steps.forEach(section => { section.hidden = Number(section.dataset.step) !== currentStep; });
  stepLabels.forEach(label => label.classList.toggle('is-active', Number(label.dataset.stepLabel) <= currentStep));
  back.hidden = currentStep === 1;
  next.hidden = currentStep === 3;
  submit.hidden = currentStep !== 3;
  feedback.textContent = '';
}

function validateCurrentStep() {
  const section = steps[currentStep - 1];
  const controls = [...section.querySelectorAll('input,select,textarea')].filter(field => field.required);
  const invalid = controls.find(field => !field.reportValidity());
  return !invalid;
}

next.addEventListener('click', () => {
  if (!validateCurrentStep()) return;
  currentStep = Math.min(3, currentStep + 1);
  renderStep();
});
back.addEventListener('click', () => { currentStep = Math.max(1, currentStep - 1); renderStep(); });

listingForm.addEventListener('submit', event => {
  event.preventDefault();
  if (!validateCurrentStep()) return;
  const data = new FormData(listingForm);
  const properties = JSON.parse(localStorage.getItem('muse-owner-properties') || '[]');
  properties.push({ name: data.get('name'), city: data.get('city'), area: data.get('area'), rent: data.get('rent'), type: data.get('type'), savedAt: new Date().toISOString() });
  localStorage.setItem('muse-owner-properties', JSON.stringify(properties));
  feedback.textContent = 'Property details saved in this browser. Connect the listing review service to submit it for verification.';
  renderProperties();
  setTimeout(() => dialog.close(), 1300);
});

function renderProperties() {
  const properties = JSON.parse(localStorage.getItem('muse-owner-properties') || '[]');
  const list = document.querySelector('#owner-property-list');
  document.querySelector('#owner-property-count').textContent = String(properties.length);
  document.querySelector('#owner-property-empty').hidden = properties.length > 0;
  list.replaceChildren();
  properties.forEach(property => {
    const item = document.createElement('article');
    item.className = 'owner-property-row';
    const body = document.createElement('div');
    const title = document.createElement('h3');
    title.textContent = property.name;
    const detail = document.createElement('p');
    detail.textContent = `${property.area}, ${property.city} · ₦${Number(property.rent).toLocaleString('en-NG')} / year`;
    body.append(title, detail);
    const status = document.createElement('span');
    status.className = 'owner-check-state';
    status.textContent = 'Details saved';
    item.append(body, status);
    list.append(item);
  });
}
renderProperties();
