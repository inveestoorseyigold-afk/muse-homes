// Muse Homes × Muse Tribe: accessibility helpers on every page.
// - "Larger text" button (remembered on this device)
// - "Need help?" WhatsApp button to the Muse Tribe Operations Lead, naming the page
// - "Skip to content" link and a "Muse Tribe product" line in the footer
(() => {
  const root = document.documentElement;
  const KEY = 'muse-large-text';
  try { if (localStorage.getItem(KEY) === '1') root.classList.add('mt-large'); } catch {}

  const ready = fn => (document.readyState === 'loading' ? document.addEventListener('DOMContentLoaded', fn) : fn());
  ready(() => {
    // Skip link
    const main = document.querySelector('main');
    if (main) {
      if (!main.id) main.id = 'main';
      const skip = document.createElement('a');
      skip.className = 'mt-skip'; skip.href = '#' + main.id; skip.textContent = 'Skip to content';
      document.body.prepend(skip);
    }

    // Larger text toggle
    const tools = document.createElement('div');
    tools.className = 'mt-tools';
    const size = document.createElement('button');
    size.type = 'button'; size.className = 'mt-size';
    size.innerHTML = '<b aria-hidden="true">A+</b><span>Larger text</span>';
    const sync = () => {
      const on = root.classList.contains('mt-large');
      size.setAttribute('aria-pressed', String(on));
      size.setAttribute('aria-label', on ? 'Switch back to normal text size' : 'Make text larger');
      size.querySelector('span').textContent = on ? 'Normal text' : 'Larger text';
    };
    size.addEventListener('click', () => {
      root.classList.toggle('mt-large');
      try { localStorage.setItem(KEY, root.classList.contains('mt-large') ? '1' : '0'); } catch {}
      sync();
    });
    sync();
    tools.append(size);
    const slot = document.querySelector('.header-actions, .workspace-topbar');
    const back = document.querySelector('.account-form-panel .account-back');
    if (slot) { size.classList.add('in-nav'); slot.prepend(size); }
    else if (back) { size.classList.add('in-nav', 'by-back'); back.after(size); }
    else { document.body.append(tools); }

    // Need help? WhatsApp a real person, with the page named
    const page = (document.title.split(/[—|–-]/)[0] || 'Muse Homes').trim();
    const msg = `Hi Hovehn, I need help with Muse Homes (I'm on the "${page}" page).`;
    const help = document.createElement('a');
    help.className = 'mt-help';
    help.href = `https://wa.me/2348149336651?text=${encodeURIComponent(msg)}`;
    help.target = '_blank'; help.rel = 'noopener';
    help.setAttribute('aria-label', 'Need help? Chat with the Muse Tribe team on WhatsApp');
    help.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M17.47 14.38c-.3-.15-1.76-.87-2.03-.97-.27-.1-.47-.15-.67.15-.2.3-.77.97-.94 1.16-.17.2-.35.22-.64.07-.3-.15-1.26-.46-2.39-1.47-.89-.79-1.48-1.76-1.66-2.06-.17-.3-.02-.46.13-.6.13-.13.3-.35.45-.52.15-.17.2-.3.3-.5.1-.2.05-.37-.03-.52-.07-.15-.67-1.62-.92-2.21-.24-.58-.49-.5-.67-.51h-.57c-.2 0-.52.07-.79.37-.27.3-1.04 1.02-1.04 2.48s1.06 2.88 1.21 3.07c.15.2 2.1 3.2 5.08 4.48.71.31 1.26.49 1.69.63.71.22 1.36.19 1.87.12.57-.09 1.76-.72 2.01-1.41.25-.7.25-1.29.17-1.41-.07-.13-.27-.2-.57-.35M12.05 21.79h-.01a9.87 9.87 0 0 1-5.03-1.38l-.36-.21-3.74.98 1-3.65-.24-.37a9.86 9.86 0 0 1-1.51-5.26c0-5.45 4.44-9.88 9.89-9.88 2.64 0 5.12 1.03 6.99 2.9a9.83 9.83 0 0 1 2.89 6.99c0 5.45-4.44 9.88-9.88 9.88m8.41-18.3A11.82 11.82 0 0 0 12.05 0C5.5 0 .16 5.34.16 11.89c0 2.1.55 4.14 1.59 5.95L.06 24l6.31-1.65a11.88 11.88 0 0 0 5.68 1.45h.01c6.55 0 11.89-5.34 11.89-11.89 0-3.18-1.24-6.16-3.49-8.42"/></svg><span>Need help?</span>';
    document.body.append(help);

    // Keep the help button off the page's own text and controls:
    // over content it tucks into a small tab at the screen edge; over empty space it shows in full.
    const spacer = document.createElement('div');
    spacer.className = 'mt-help-space'; spacer.setAttribute('aria-hidden', 'true');
    const footerEl = document.querySelector('footer');
    const mainEl = document.querySelector('main');
    if (footerEl) footerEl.append(spacer);
    else if (mainEl) mainEl.append(spacer);
    else document.body.append(spacer);

    // Does anything readable or tappable sit inside rectangle r? Checks real letters, not just boxes.
    const CONTROL = 'input,select,textarea,button,a.button,[role="button"],img,svg,.property-card,.search-bar';
    const meet = (a, r) => a.left < r.right && a.right > r.left && a.top < r.bottom && a.bottom > r.top;
    const occupied = r => {
      const prev = help.style.visibility; help.style.visibility = 'hidden';
      const seen = new Set(); let hit = false;
      outer: for (const fx of [.05, .25, .5, .75, .95]) for (const fy of [.15, .5, .85]) {
        const el = document.elementFromPoint(r.left + (r.right - r.left) * fx, r.top + (r.bottom - r.top) * fy);
        if (!el || seen.has(el) || el.closest('.mt-help, .mt-help-space')) continue;
        seen.add(el);
        const ctl = el.closest(CONTROL);
        if (ctl && !ctl.closest('.mt-help') && meet(ctl.getBoundingClientRect(), r)) { hit = true; break; }
        const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
        for (let n = walker.nextNode(); n; n = walker.nextNode()) {
          if (!n.textContent.trim()) continue;
          const range = document.createRange(); range.selectNodeContents(n);
          for (const cr of range.getClientRects()) if (meet(cr, r)) { hit = true; break outer; }
        }
      }
      if (!hit) for (const c of document.querySelectorAll('input,select,textarea,button,a.button')) {
        if (c.closest('.mt-help') || !c.offsetParent) continue;
        if (meet(c.getBoundingClientRect(), r)) { hit = true; break; }
      }
      help.style.visibility = prev;
      return hit;
    };
    const fullRect = () => { const w = +help.dataset.w || 170; const R = innerWidth - 18, B = innerHeight - 18; return { left: R - w, right: R, top: B - 56, bottom: B }; };
    const tabRect = () => ({ left: innerWidth - 50, right: innerWidth, top: innerHeight - 70, bottom: innerHeight - 18 });
    let timer;
    const update = () => {
      if (!help.classList.contains('is-tucked') && !help.classList.contains('is-away')) help.dataset.w = help.getBoundingClientRect().width;
      const full = occupied(fullRect());
      const tab = full && occupied(tabRect());
      help.classList.toggle('is-tucked', full && !tab);
      help.classList.toggle('is-away', tab);
    };
    const later = recs => {
      if (Array.isArray(recs) && recs.every(m => m.target === help || help.contains(m.target))) return;
      clearTimeout(timer); timer = setTimeout(update, 140);
    };
    window.addEventListener('scroll', later, { passive: true });
    window.addEventListener('resize', later);
    document.addEventListener('toggle', later, true);
    window.addEventListener('load', update);
    // re-check when the page shows or hides things (messages, buttons, steps)
    new MutationObserver(later).observe(document.body, { subtree: true, childList: true, attributes: true, attributeFilter: ['hidden', 'class', 'open'] });
    update();

    // Top bar: transparent at the top, light glass after scrolling
    const header = document.querySelector('.header');
    if (header) {
      const onScroll = () => header.classList.toggle('is-scrolled', window.scrollY > 8);
      window.addEventListener('scroll', onScroll, { passive: true });
      onScroll();
    }

    // Home page: light logo on the hero photo
    if (document.body.classList.contains('landing-page')) {
      document.querySelectorAll('.header .brand-mark-image').forEach(img => { img.src = 'muse-homes-logo-light.png'; });
    }

    // Family line in the footer
    const footer = document.querySelector('footer');
    if (footer && !footer.querySelector('.mt-family')) {
      const p = document.createElement('p');
      p.className = 'mt-family';
      p.innerHTML = 'Muse Homes is a <a href="https://musetribe.online" target="_blank" rel="noopener">Muse Tribe</a> product.';
      (footer.querySelector('.footer-bottom') || footer).append(p);
    }
  });
})();
