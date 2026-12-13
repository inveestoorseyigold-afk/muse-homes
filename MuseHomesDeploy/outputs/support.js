const searchForm = document.querySelector('#support-search');
const query = document.querySelector('#support-query');
const articles = [...document.querySelectorAll('.support-article')];
const count = document.querySelector('#support-count');
const empty = document.querySelector('#support-empty');

function filterArticles(value = '') {
  const words = value.trim().toLowerCase().split(/\s+/).filter(Boolean);
  let visible = 0;
  articles.forEach(article => {
    const searchable = `${article.dataset.search} ${article.textContent}`.toLowerCase();
    const matches = words.every(word => searchable.includes(word));
    article.hidden = !matches;
    if (matches) visible += 1;
  });
  count.textContent = `${visible} ${visible === 1 ? 'article' : 'articles'}`;
  empty.hidden = visible > 0;
}

searchForm.addEventListener('submit', event => {
  event.preventDefault();
  filterArticles(query.value);
  document.querySelector('#help-articles').scrollIntoView({ behavior: 'smooth' });
});
query.addEventListener('input', () => filterArticles(query.value));
document.querySelectorAll('.support-category').forEach(category => category.addEventListener('click', () => {
  query.value = category.dataset.topic.split(' ').slice(0, 2).join(' ');
  filterArticles(query.value);
}));

const menuButton = document.querySelector('.support-header .menu-toggle');
const nav = document.querySelector('.support-header .nav');
if (menuButton && nav) {
  menuButton.addEventListener('click', () => {
    const open = menuButton.getAttribute('aria-expanded') === 'true';
    menuButton.setAttribute('aria-expanded', String(!open));
    menuButton.setAttribute('aria-label', open ? 'Open menu' : 'Close menu');
    nav.classList.toggle('open', !open);
  });
  nav.querySelectorAll('a').forEach(link => link.addEventListener('click', () => {
    nav.classList.remove('open');
    menuButton.setAttribute('aria-expanded', 'false');
    menuButton.setAttribute('aria-label', 'Open menu');
  }));
}
