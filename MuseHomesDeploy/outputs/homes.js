const cards = [...document.querySelectorAll('.explorer-card')];
const form = document.querySelector('#homes-filter-form');
const resultCount = document.querySelector('#homes-result-count');
const emptyState = document.querySelector('#homes-empty');
const inspectorImage = document.querySelector('#inspector-image');
const inspectorTitle = document.querySelector('#inspector-title');
const inspectorLocation = document.querySelector('#inspector-location');
const inspectorSpecs = document.querySelector('#inspector-specs');
const costRent = document.querySelector('#cost-rent');
const costFee = document.querySelector('#cost-fee');
const costTotal = document.querySelector('#cost-total');
const inspectorSave = document.querySelector('#inspector-save');

const homes = {
  ikoyi: { title: 'Warm, light-filled terrace loft', location: 'Lagos · Ikoyi', specs: '2 bedrooms · 2 bathrooms', rent: 3000000, image: 'image-ikoyi' },
  lekki: { title: 'Contemporary 3 bedroom duplex', location: 'Lagos · Lekki', specs: '3 bedrooms · 3 bathrooms', rent: 5040000, image: 'image-lekki' },
  bodija: { title: 'Calm duplex with a garden', location: 'Ibadan · Bodija', specs: '2 bedrooms · 2 bathrooms', rent: 1800000, image: 'image-bodija' }
};

const naira = amount => `₦${Math.round(amount).toLocaleString('en-NG')}`;

function selectHome(card) {
  cards.forEach(item => {
    const selected = item === card;
    item.classList.toggle('is-selected', selected);
    item.setAttribute('aria-pressed', String(selected));
  });
  const home = homes[card.dataset.home];
  inspectorImage.className = `inspector-image ${home.image}`;
  inspectorTitle.textContent = home.title;
  inspectorLocation.textContent = home.location;
  inspectorSpecs.textContent = home.specs;
  costRent.textContent = naira(home.rent);
  costFee.textContent = naira(home.rent * .025);
  costTotal.textContent = naira(home.rent * 1.025);
  inspectorSave.classList.remove('is-saved');
  inspectorSave.textContent = '♡';
  inspectorSave.setAttribute('aria-label', 'Save this home');
}

cards.forEach(card => card.addEventListener('click', () => selectHome(card)));

form.addEventListener('submit', event => {
  event.preventDefault();
  const city = document.querySelector('#homes-location').value;
  const type = document.querySelector('#homes-type').value;
  const budget = Number(document.querySelector('#homes-budget').value || 0);
  let firstVisible = null;
  let visibleCount = 0;
  cards.forEach(card => {
    const matches = (!city || card.dataset.city === city)
      && (!type || card.dataset.type === type)
      && (!budget || Number(card.dataset.monthly) <= budget);
    card.hidden = !matches;
    if (matches) {
      visibleCount += 1;
      firstVisible ||= card;
    }
  });
  resultCount.textContent = `${visibleCount} ${visibleCount === 1 ? 'home' : 'homes'}`;
  emptyState.hidden = visibleCount > 0;
  document.querySelector('.home-inspector').hidden = visibleCount === 0;
  if (firstVisible) selectHome(firstVisible);
});

inspectorSave.addEventListener('click', () => {
  const saved = inspectorSave.classList.toggle('is-saved');
  inspectorSave.textContent = saved ? '♥' : '♡';
  inspectorSave.setAttribute('aria-label', saved ? 'Remove saved home' : 'Save this home');
});

const menuButton = document.querySelector('.menu-toggle');
const nav = document.querySelector('.homes-header .nav');
if (menuButton && nav) {
  menuButton.addEventListener('click', () => {
    const open = menuButton.getAttribute('aria-expanded') === 'true';
    menuButton.setAttribute('aria-expanded', String(!open));
    menuButton.setAttribute('aria-label', open ? 'Open menu' : 'Close menu');
    nav.classList.toggle('open', !open);
  });
}
