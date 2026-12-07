/* King Solomon · Project Journal — progressive enhancement. The page is fully readable without this file. */
(() => {
  'use strict';
  const doc = document.documentElement;
  doc.classList.add('js');
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));
  const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;

  /* ---------- reading progress + active chapter chip ---------- */
  const bar = $('.progress i');
  let ticking = false;
  const onScroll = () => {
    if (ticking) return; ticking = true;
    requestAnimationFrame(() => {
      const max = doc.scrollHeight - innerHeight;
      if (bar) bar.style.setProperty('--p', max > 0 ? Math.min(1, scrollY / max).toFixed(4) : 0);
      ticking = false;
    });
  };
  addEventListener('scroll', onScroll, { passive: true }); onScroll();

  const chips = $$('.topbar__nav a[href^="#"]');
  const targets = [...new Set(chips.map(a => a.getAttribute('href')))].map(h => $(h)).filter(Boolean);
  if ('IntersectionObserver' in window && targets.length) {
    const io = new IntersectionObserver(entries => {
      entries.forEach(e => {
        if (!e.isIntersecting) return;
        const id = '#' + e.target.id;
        chips.forEach(c => {
          const on = c.getAttribute('href') === id;
          c.setAttribute('aria-current', on ? 'true' : 'false');
          if (on && c.closest('.subnav')) c.scrollIntoView({ block: 'nearest', inline: 'center', behavior: reduce ? 'auto' : 'smooth' });
        });
      });
    }, { rootMargin: '-45% 0px -50% 0px' });
    targets.forEach(t => io.observe(t));
  }

  /* ---------- reveal + chart (content is never left hidden) ---------- */
  const rv = $$('.rv, .gantt');
  if ('IntersectionObserver' in window) {
    const io2 = new IntersectionObserver(es => es.forEach(e => {
      if (e.isIntersecting) { e.target.classList.add('in'); io2.unobserve(e.target); }
    }), { rootMargin: '0px 0px -8% 0px', threshold: 0.05 });
    rv.forEach(el => io2.observe(el));
  } else rv.forEach(el => el.classList.add('in'));
  setTimeout(() => rv.forEach(el => el.classList.add('in')), 6000); // safety net

  /* ---------- gallery: filter by date, sort, show more ---------- */
  const gal = $('[data-gallery]');
  const items = gal ? JSON.parse($('#gallery-data').textContent) : [];
  if (gal) {
    const grid = $('.grid', gal);
    const tiles = $$('.tile', grid);
    const moreBtn = $('[data-more]', gal);
    const countEl = $('[data-count]', gal);
    const sortBtn = $('[data-sort]', gal);
    const initial = +gal.dataset.initial || 12;
    let filter = 'all', newestFirst = true, expanded = false;

    const visibleList = () => {
      const list = tiles.filter(t => filter === 'all' || t.dataset.date === filter);
      list.sort((a, b) => newestFirst ? (+a.dataset.order) - (+b.dataset.order) : (+b.dataset.order) - (+a.dataset.order));
      return list;
    };
    const render = () => {
      const list = visibleList();
      tiles.forEach(t => { t.hidden = true; });
      list.forEach((t, i) => { grid.appendChild(t); t.hidden = !expanded && i >= initial; });
      const hiddenCount = list.filter(t => t.hidden).length;
      if (moreBtn) {
        moreBtn.hidden = hiddenCount === 0;
        moreBtn.querySelector('span').textContent = `הצגת כל ${list.length} התמונות`;
      }
      if (countEl) countEl.textContent = `${list.length} תמונות`;
    };
    $$('.seg button', gal).forEach(b => b.addEventListener('click', () => {
      filter = b.dataset.filter;
      $$('.seg button', gal).forEach(x => x.setAttribute('aria-pressed', x === b ? 'true' : 'false'));
      expanded = false; render();
    }));
    sortBtn && sortBtn.addEventListener('click', () => {
      newestFirst = !newestFirst;
      sortBtn.querySelector('span').textContent = newestFirst ? 'מהחדש לישן' : 'מהישן לחדש';
      sortBtn.setAttribute('aria-label', 'סדר תצוגה: ' + (newestFirst ? 'מהחדש לישן' : 'מהישן לחדש'));
      render();
    });
    moreBtn && moreBtn.addEventListener('click', () => {
      const firstHidden = visibleList().find(t => t.hidden);
      expanded = true; render();
      firstHidden && firstHidden.focus({ preventScroll: true });
    });
    render();

    tiles.forEach(t => t.addEventListener('click', () => {
      const seq = visibleList().map(x => +x.dataset.index);
      lightbox.open(seq, +t.dataset.index, t);
    }));
  }

  /* ---------- lightbox: <dialog>, keyboard, 1:1 swipe with momentum projection ---------- */
  const lightbox = (() => {
    const dlg = $('#lightbox');
    if (!dlg) return { open() {} };
    const track = $('.lb__track', dlg), img = $('img', track), cap = $('.lb__cap', dlg), count = $('.lb__count', dlg), stage = $('.lb__stage', dlg);
    let seq = [], pos = 0, opener = null, x = 0, raf = 0;

    const show = (p) => {
      pos = (p + seq.length) % seq.length;
      const m = items[seq[pos]];
      img.src = m.full; img.srcset = m.srcset; img.sizes = '92vw'; img.alt = m.caption;
      cap.innerHTML = '';
      const t = document.createElement('time'); t.dateTime = m.date; t.textContent = m.dateLabel;
      cap.append(m.caption, t);
      count.textContent = `${pos + 1} / ${seq.length}`;
      // preload neighbours
      [1, -1].forEach(d => { const n = items[seq[(pos + d + seq.length) % seq.length]]; const im = new Image(); im.src = n.full; });
    };
    // critically damped spring toward target (Apple: damping 1.0, response ~0.35s) — starts from the live value, carries velocity
    const spring = (to, v0, done) => {
      cancelAnimationFrame(raf);
      if (reduce) { x = to; track.style.transform = `translateX(${x}px)`; done && done(); return; }
      const w = 2 * Math.PI / 0.35; let v = v0, last = performance.now();
      const step = (now) => {
        const dt = Math.min(0.032, (now - last) / 1000); last = now;
        const a = -w * w * (x - to) - 2 * w * v; v += a * dt; x += v * dt;
        track.style.transform = `translateX(${x}px)`;
        if (Math.abs(x - to) < 0.5 && Math.abs(v) < 5) { x = to; track.style.transform = `translateX(${x}px)`; done && done(); return; }
        raf = requestAnimationFrame(step);
      };
      raf = requestAnimationFrame(step);
    };
    // RTL: "next" is to the left. Swiping right-to-left (negative dx) moves to next.
    const go = (dir, v = 0) => {
      const W = stage.clientWidth;
      spring(dir > 0 ? -W : W, v, () => {
        show(pos + dir); x = dir > 0 ? W * 0.35 : -W * 0.35;
        track.style.transform = `translateX(${x}px)`; spring(0, 0);
      });
    };
    $('[data-next]', dlg).addEventListener('click', () => go(1));
    $('[data-prev]', dlg).addEventListener('click', () => go(-1));
    $('[data-close]', dlg).addEventListener('click', () => dlg.close());
    dlg.addEventListener('click', e => { if (e.target === dlg || e.target === stage) dlg.close(); });
    dlg.addEventListener('keydown', e => {
      if (e.key === 'ArrowLeft') { e.preventDefault(); go(1); }
      else if (e.key === 'ArrowRight') { e.preventDefault(); go(-1); }
    });
    dlg.addEventListener('close', () => { cancelAnimationFrame(raf); opener && opener.focus({ preventScroll: true }); });

    // pointer drag — track 1:1 from the grab point, project momentum on release (Apple decel 0.998)
    let start = null, hist = [];
    stage.addEventListener('pointerdown', e => {
      if (e.pointerType === 'mouse' && e.button !== 0) return;
      cancelAnimationFrame(raf);
      start = { px: e.clientX, x0: x, id: e.pointerId, moved: false }; hist = [{ t: e.timeStamp, x: e.clientX }];
    });
    stage.addEventListener('pointermove', e => {
      if (!start || e.pointerId !== start.id) return;
      const dx = e.clientX - start.px;
      if (!start.moved && Math.abs(dx) < 10) return; // hysteresis
      if (!start.moved) { start.moved = true; stage.setPointerCapture(e.pointerId); }
      x = start.x0 + dx; track.style.transform = `translateX(${x}px)`;
      hist.push({ t: e.timeStamp, x: e.clientX }); if (hist.length > 6) hist.shift();
    });
    const end = e => {
      if (!start || e.pointerId !== start.id) return;
      const moved = start.moved; start = null;
      if (!moved) return;
      const a = hist[0], b = hist[hist.length - 1];
      const v = b.t > a.t ? (b.x - a.x) / (b.t - a.t) * 1000 : 0; // px/s
      const projected = x + (v / 1000) * 0.998 / (1 - 0.998);
      const W = stage.clientWidth;
      if (projected < -W * 0.35) go(1, v); else if (projected > W * 0.35) go(-1, v); else spring(0, v);
    };
    stage.addEventListener('pointerup', end); stage.addEventListener('pointercancel', end);

    return {
      open(s, index, el) {
        seq = s; opener = el; x = 0; track.style.transform = '';
        show(Math.max(0, seq.indexOf(index)));
        dlg.showModal();
        $('[data-close]', dlg).focus();
      }
    };
  })();

  /* ---------- site videos: poster button → native controls; only one plays at a time ---------- */
  const vids = $$('.vcard video');
  // Without JS the native controls stay visible; with JS show a branded play button first.
  $$('.vcard__play').forEach(btn => { const v = btn.parentElement.querySelector('video'); v.controls = false; btn.hidden = false; });
  $$('.vcard__play').forEach(btn => btn.addEventListener('click', () => {
    const v = btn.parentElement.querySelector('video');
    btn.hidden = true; v.controls = true; v.play().catch(() => {});
  }));
  vids.forEach(v => v.addEventListener('play', () => vids.forEach(o => o !== v && o.pause())));

  /* ---------- YouTube: load only on click (privacy-enhanced domain) ---------- */
  $$('.yt[data-yt]').forEach(b => b.addEventListener('click', () => {
    const f = document.createElement('iframe');
    f.src = `https://www.youtube-nocookie.com/embed/${b.dataset.yt}?autoplay=1&rel=0&playsinline=1`;
    f.title = b.getAttribute('aria-label') || 'YouTube';
    f.allow = 'autoplay; encrypted-media; picture-in-picture; fullscreen';
    f.allowFullscreen = true;
    const box = document.createElement('div'); box.className = 'yt'; box.appendChild(f); // same frame size
    b.replaceWith(box);
  }));

  /* ---------- archive: hero film + grid/strip view + paging ---------- */
  const hv = $('[data-hero-video]'), ht = $('[data-hero-toggle]');
  if (hv) {
    const setP = paused => { if (!ht) return; ht.setAttribute('aria-pressed', paused); ht.setAttribute('aria-label', paused ? 'הפעלת סרט הרקע' : 'השהיית סרט הרקע'); };
    if (reduce) { hv.removeAttribute('autoplay'); hv.pause(); if (ht) ht.hidden = true; }
    else if ('IntersectionObserver' in window) new IntersectionObserver(([e]) => {
      if (ht && ht.getAttribute('aria-pressed') === 'true') return;
      e.isIntersecting ? hv.play().catch(() => {}) : hv.pause();
    }).observe(hv);
    ht && ht.addEventListener('click', () => { if (hv.paused) { hv.play().catch(() => {}); setP(false); } else { hv.pause(); setP(true); } });
  }
  const arch = $('[data-archive]');
  if (arch) {
    const list = $('[data-view-target]', arch), btns = $$('[data-view]', arch), more = $('[data-more]', arch);
    const per = +arch.dataset.page || 12;
    const setView = v => {
      list.classList.toggle('is-list', v === 'list');
      btns.forEach(b => b.setAttribute('aria-pressed', b.dataset.view === v));
      try { localStorage.setItem('ks-view', v); } catch (_) {}
    };
    let saved = 'grid'; try { saved = localStorage.getItem('ks-view') || 'grid'; } catch (_) {}
    setView(saved === 'list' ? 'list' : 'grid');
    btns.forEach(b => b.addEventListener('click', () => setView(b.dataset.view)));
    const items = $$('.ed[data-i]', list);
    let shown = per;
    const page = () => {
      items.forEach((li, i) => { li.hidden = i >= shown; });
      if (more) { more.hidden = shown >= items.length; more.querySelector('span').textContent = `עדכונים נוספים (${Math.max(0, items.length - shown)})`; }
    };
    page();
    more && more.addEventListener('click', () => { shown += per; page(); });
  }
})();
