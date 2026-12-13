const cards = [...document.querySelectorAll('.property-card')];
const emptyState = document.querySelector('#empty-state');
const countText = document.querySelector('#result-count');
let activeCity = 'all';

function filterHomes() {
  const city = activeCity;
  const type = document.querySelector('#type').value;
  const budget = Number(document.querySelector('#budget').value || 0);
  let visible = 0;
  cards.forEach(card => {
    const matches = (city === 'all' || card.dataset.city === city)
      && (!type || card.dataset.type === type)
      && (!budget || Number(card.dataset.price) <= budget);
    card.hidden = !matches;
    if (matches) visible += 1;
  });
  emptyState.hidden = visible !== 0;
  countText.textContent = `${visible} ${visible === 1 ? 'home' : 'homes'}`;
}

document.querySelectorAll('.filter').forEach(button => button.addEventListener('click', () => {
  activeCity = button.dataset.filter;
  document.querySelectorAll('.filter').forEach(filter => filter.classList.toggle('active', filter === button));
  filterHomes();
}));
document.querySelector('#search-form').addEventListener('submit', event => {
  event.preventDefault();
  const city = document.querySelector('#location').value;
  activeCity = city || 'all';
  document.querySelectorAll('.filter').forEach(filter => filter.classList.toggle('active', filter.dataset.filter === activeCity));
  filterHomes();
  document.querySelector('#homes').scrollIntoView({ behavior: 'smooth' });
});
document.querySelectorAll('#type, #budget').forEach(select => select.addEventListener('change', filterHomes));
document.querySelectorAll('.heart').forEach(button => button.addEventListener('click', () => {
  button.classList.toggle('saved');
  button.textContent = button.classList.contains('saved') ? '♥' : '♡';
  button.setAttribute('aria-label', button.classList.contains('saved') ? 'Remove saved home' : 'Save home');
}));
document.querySelectorAll('[data-open-auth]').forEach(control => control.addEventListener('click', event => {
  event.preventDefault();
  const mode = control.dataset.openAuth === 'login' ? 'login' : 'signup';
  window.location.href = `auth.html?mode=${mode}${control.dataset.role ? `&role=${control.dataset.role}` : ''}`;
}));

const menuButton = document.querySelector('.menu-toggle');
const nav = document.querySelector('.nav');
if (menuButton && nav) {
  menuButton.addEventListener('click', () => {
    const expanded = menuButton.getAttribute('aria-expanded') === 'true';
    menuButton.setAttribute('aria-expanded', String(!expanded));
    menuButton.setAttribute('aria-label', expanded ? 'Open menu' : 'Close menu');
    nav.classList.toggle('open', !expanded);
  });
  nav.querySelectorAll('a').forEach(link => link.addEventListener('click', () => {
    nav.classList.remove('open');
    menuButton.setAttribute('aria-expanded', 'false');
    menuButton.setAttribute('aria-label', 'Open menu');
  }));
}

if (!window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
  document.querySelector('.hero-copy')?.classList.add('hero-enter');
}
