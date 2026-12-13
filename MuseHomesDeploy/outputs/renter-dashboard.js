const menu = document.querySelector('.workspace-menu');
const sidebar = document.querySelector('.workspace-sidebar');
menu?.addEventListener('click', () => {
  const expanded = menu.getAttribute('aria-expanded') === 'true';
  menu.setAttribute('aria-expanded', String(!expanded));
  menu.setAttribute('aria-label', expanded ? 'Open workspace menu' : 'Close workspace menu');
  sidebar.classList.toggle('is-open', !expanded);
});

const savedHomes = JSON.parse(localStorage.getItem('muse-saved-homes') || '[]');
const savedGrid = document.querySelector('#saved-grid');
const savedEmpty = document.querySelector('#saved-empty');
const savedCount = document.querySelector('#saved-nav-count');
const savedStat = document.querySelector('#saved-stat');

function renderSavedHomes() {
  if (!savedGrid) return;
  savedGrid.replaceChildren();
  savedCount.textContent = String(savedHomes.length);
  savedStat.textContent = String(savedHomes.length);
  savedEmpty.hidden = savedHomes.length > 0;
  savedHomes.forEach(home => {
    const card = document.createElement('article');
    card.className = 'workspace-saved-card';
    const image = document.createElement('div');
    image.className = `workspace-saved-image ${home.image || ''}`;
    const title = document.createElement('h3');
    title.textContent = home.title || 'Saved home';
    const location = document.createElement('p');
    location.textContent = home.location || '';
    card.append(image, title, location);
    savedGrid.append(card);
  });
}
renderSavedHomes();

// Greeting that matches the time of day
const greeting = document.querySelector('#renter-greeting');
if (greeting) {
  const hour = new Date().getHours();
  greeting.textContent = hour < 12 ? 'Good morning' : hour < 17 ? 'Good afternoon' : 'Good evening';
}
