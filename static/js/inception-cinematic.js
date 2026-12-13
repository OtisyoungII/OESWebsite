const film = document.querySelector('[data-inception-film]');
const canvas = document.querySelector('[data-inception-canvas]');
const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)');

if (film && canvas) {
  const context = canvas.getContext('2d', { alpha: true });
  if (context && !reducedMotion.matches) {
    let width = 1;
    let height = 1;
    let frame = 0;
    let start = 0;
    let lastPaint = 0;
    let visible = true;
    let finished = false;
    const mobile = () => window.innerWidth < 720;
    const particleCount = mobile() ? 42 : 100;
    const particles = Array.from({ length: particleCount }, (_, index) => ({
      lane: (index % 19) / 18,
      depth: ((index * 37) % particleCount) / particleCount,
      speed: .38 + ((index * 17) % 11) / 15,
      size: index % 9 === 0 ? 2.3 : 1.2,
    }));

    function resize() {
      const bounds = film.getBoundingClientRect();
      const ratio = Math.min(window.devicePixelRatio || 1, 1.5);
      width = Math.max(1, Math.round(bounds.width));
      height = Math.max(1, Math.round(bounds.height));
      canvas.width = Math.round(width * ratio);
      canvas.height = Math.round(height * ratio);
      context.setTransform(ratio, 0, 0, ratio, 0, 0);
    }

    function paint(milliseconds) {
      const seconds = milliseconds / 1000;
      context.clearRect(0, 0, width, height);
      const focusX = width * (mobile() ? .76 : .77);
      const focusY = height * (mobile() ? .29 : .47);
      const ignition = Math.min(1, Math.max(0, (seconds - .65) / 1.25));
      const pulse = Math.max(0, 1 - Math.abs(seconds - 2.45) / 1.2);
      const release = Math.max(0, 1 - Math.abs(seconds - 4) / 1.15);

      // Perspective data lanes converge on the OES core, then illuminate the frame.
      context.save();
      context.globalCompositeOperation = 'screen';
      for (let lane = 0; lane < (mobile() ? 9 : 16); lane += 1) {
        const fraction = lane / (mobile() ? 8 : 15);
        const originY = height * (.12 + fraction * .85);
        const wave = Math.sin(seconds * 4 + lane * .9) * (7 + 14 * ignition);
        const gradient = context.createLinearGradient(0, originY, focusX, focusY);
        gradient.addColorStop(0, 'rgba(115,245,189,0)');
        gradient.addColorStop(.55, `rgba(123,255,128,${.1 + .22 * ignition})`);
        gradient.addColorStop(1, `rgba(218,255,173,${.12 + .55 * ignition})`);
        context.beginPath();
        context.moveTo(-80, originY);
        context.bezierCurveTo(width * .35, originY + wave, width * .54, focusY + wave, focusX, focusY);
        context.strokeStyle = gradient;
        context.lineWidth = lane % 4 === 0 ? 2 : .65;
        context.stroke();
      }
      for (const particle of particles) {
        const travel = (particle.depth + seconds * particle.speed * .3) % 1;
        const spread = (1 - travel) * width * .75;
        const x = focusX - spread;
        const y = focusY + (particle.lane - .5) * height * (1 - travel) * 1.1;
        const alpha = Math.min(1, Math.sin(travel * Math.PI) * (1.2 + ignition));
        context.fillStyle = `rgba(185,255,141,${alpha})`;
        context.shadowColor = '#a8ff6a';
        context.shadowBlur = particle.size * 6;
        context.fillRect(x, y, particle.size, particle.size);
      }
      // Two bounded energy releases carry the logo ignition into the announcement.
      if (pulse > 0 || release > 0) {
        const force = Math.max(pulse, release);
        context.shadowColor = '#b7ff6f';
        context.shadowBlur = 19 * force;
        for (let ray = 0; ray < 56; ray += 1) {
          const angle = ray * Math.PI * 2 / 56;
          const length = (68 + (ray * 23 % 145)) * (pulse + release * .75);
          context.beginPath();
          context.moveTo(focusX + Math.cos(angle) * 42, focusY + Math.sin(angle) * 42);
          context.lineTo(focusX + Math.cos(angle) * length, focusY + Math.sin(angle) * length);
          context.strokeStyle = `rgba(196,255,125,${.7 * force})`;
          context.lineWidth = ray % 5 === 0 ? 2.5 : 1;
          context.stroke();
        }
        for (let ring = 0; ring < 3; ring += 1) {
          context.beginPath();
          context.arc(focusX, focusY, 65 + ring * 48 + force * 44, 0, Math.PI * 2);
          context.strokeStyle = `rgba(190,255,119,${(.42 - ring * .09) * force})`;
          context.lineWidth = ring === 0 ? 2.4 : 1;
          context.stroke();
        }
      }
      context.restore();
      if (seconds < 1.1) film.dataset.filmPhase = 'opening';
      else if (seconds < 3.8) film.dataset.filmPhase = 'ignition';
      else if (seconds < 5.7) film.dataset.filmPhase = 'reveal';
      else film.dataset.filmPhase = 'complete';
    }

    function animate(now) {
      if (!visible || document.hidden || reducedMotion.matches || finished) { frame = 0; return; }
      if (!start) start = now;
      if (now - lastPaint >= 1000 / 30) {
        const elapsed = now - start;
        paint(elapsed);
        lastPaint = now;
        if (elapsed > 10000) { finished = true; frame = 0; return; }
      }
      frame = requestAnimationFrame(animate);
    }

    const observer = new IntersectionObserver(([entry]) => {
      visible = entry.isIntersecting;
      if (visible && !frame && !finished && !document.hidden) frame = requestAnimationFrame(animate);
      if (!visible && frame) { cancelAnimationFrame(frame); frame = 0; }
    }, { threshold: .05 });
    const resizeObserver = new ResizeObserver(resize);
    resizeObserver.observe(film);
    observer.observe(film);
    document.addEventListener('visibilitychange', () => {
      if (!document.hidden && visible && !frame && !finished) frame = requestAnimationFrame(animate);
    });
    reducedMotion.addEventListener('change', () => {
      if (reducedMotion.matches) { cancelAnimationFrame(frame); frame = 0; context.clearRect(0, 0, width, height); film.dataset.filmPhase = 'complete'; }
      else if (visible && !finished && !frame) frame = requestAnimationFrame(animate);
    });
  } else film.dataset.filmPhase = 'complete';
}

const showcase = document.querySelector('[data-inception-showcase]');
if (showcase) {
  const catalog = {
    chaseingreen: { index: '01 / 04', name: 'ChaseInGreen', description: 'Research the market. Plan the risk. Keep a clearer record of decisions.', status: 'Available on the App Store', color: '#dfaf5e', action: 'Open App Store', href: 'https://apps.apple.com/us/app/chaseingreen/id6770096789', details: '/?product=chaseingreen#products' },
    lottovate: { index: '02 / 04', name: 'Lottovate', description: 'Explore historical results and organize personal picks. No number or outcome is guaranteed.', status: 'Public TestFlight beta', color: '#f8a279', action: 'Join TestFlight', href: 'https://testflight.apple.com/join/CD35ByXj', details: '/products' },
    sportfolio: { index: '03 / 04', name: 'Sportfolio', description: 'Follow the play from live scoring to a lasting athlete record.', status: 'Baseball web field test', color: '#68dbf8', action: 'Try web field test', href: document.body.dataset.sportfolioUrl, details: '/?product=sportfolio#products' },
    'rush-and-risk': { index: '04 / 04', name: 'Rush or Risk', description: 'Catch the record. Read the hazard. Keep the mix alive.', status: 'TestFlight beta · Commercial release pending', color: '#ef8cbe', action: 'Explore the game', href: '/rush-or-risk', details: '/rush-or-risk' },
  };
  const stage = showcase.querySelector('.inception-showcase__stage');
  const action = showcase.querySelector('[data-showcase-action]');
  const details = showcase.querySelector('[data-showcase-details]');
  const tabs = [...showcase.querySelectorAll('[data-showcase-tab]')];
  let current = 'chaseingreen';
  let timer = 0;
  let visible = false;

  function select(id) {
    const item = catalog[id];
    if (!item) return;
    current = id;
    stage.style.setProperty('--showcase-color', item.color);
    stage.setAttribute('aria-label', `${item.name} featured product`);
    showcase.querySelector('[data-showcase-index]').textContent = item.index;
    showcase.querySelector('[data-showcase-name]').textContent = item.name;
    showcase.querySelector('[data-showcase-description]').textContent = item.description;
    showcase.querySelector('[data-showcase-status]').textContent = item.status;
    action.firstChild.textContent = `${item.action} `;
    action.href = item.href;
    if (id === 'lottovate') {
      action.dataset.productEvent = 'testflight_link_activated';
      action.dataset.productTarget = id;
    } else {
      delete action.dataset.productEvent;
      delete action.dataset.productTarget;
    }
    if (item.href?.startsWith('https://')) { action.target = '_blank'; action.rel = 'noopener noreferrer'; }
    else { action.removeAttribute('target'); action.removeAttribute('rel'); }
    details.href = item.details;
    showcase.querySelectorAll('[data-showcase-art]').forEach((art) => art.classList.toggle('is-active', art.dataset.showcaseArt === id));
    tabs.forEach((tab) => { tab.setAttribute('aria-selected', String(tab.dataset.showcaseTab === id)); tab.tabIndex = tab.dataset.showcaseTab === id ? 0 : -1; });
  }
  function pause() { clearInterval(timer); timer = 0; }
  function play() {
    if (timer || !visible || reducedMotion.matches || document.hidden) return;
    timer = setInterval(() => select(tabs[(tabs.findIndex((tab) => tab.dataset.showcaseTab === current) + 1) % tabs.length].dataset.showcaseTab), 5800);
  }
  tabs.forEach((tab, index) => {
    tab.addEventListener('click', () => { select(tab.dataset.showcaseTab); pause(); play(); });
    tab.addEventListener('keydown', (event) => {
      const next = event.key === 'ArrowRight' ? (index + 1) % tabs.length
        : event.key === 'ArrowLeft' ? (index - 1 + tabs.length) % tabs.length
          : event.key === 'Home' ? 0 : event.key === 'End' ? tabs.length - 1 : -1;
      if (next < 0) return;
      event.preventDefault();
      select(tabs[next].dataset.showcaseTab);
      tabs[next].focus();
      pause();
    });
  });
  showcase.addEventListener('pointerenter', pause);
  showcase.addEventListener('pointerleave', play);
  showcase.addEventListener('focusin', pause);
  showcase.addEventListener('focusout', play);
  document.addEventListener('visibilitychange', () => document.hidden ? pause() : play());
  reducedMotion.addEventListener('change', () => reducedMotion.matches ? pause() : play());
  new IntersectionObserver(([entry]) => { visible = entry.isIntersecting; visible ? play() : pause(); }, { threshold: .12 }).observe(showcase);
}
