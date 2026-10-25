(() => {
  const carousel = document.querySelector('[data-ambient-scenes]');
  if (!carousel) return;
  const scenes = [...carousel.querySelectorAll('.ac-scene')];
  const videos = scenes.map((scene) => scene.querySelector('video'));
  const buttons = [...document.querySelectorAll('[data-scene]')];
  const pause = document.querySelector('[data-scene-pause]');
  const reduced = window.matchMedia('(prefers-reduced-motion: reduce)');
  let active = 0;
  let paused = reduced.matches;
  let timer;
  const play = (video) => {
    if (!video.querySelector('source')) {
      [['webm', 'video/webm'], ['mp4', 'video/mp4']].forEach(([format, type]) => {
        const source = document.createElement('source');
        source.src = video.dataset[format];
        source.type = type;
        video.append(source);
      });
      video.load();
    }
    video.muted = true;
    video.play().catch(() => { /* The authored poster remains if autoplay is unavailable. */ });
  };
  const sync = () => {
    clearInterval(timer);
    const moving = !paused && !reduced.matches && !document.hidden;
    pause.textContent = reduced.matches ? 'Reduced motion' : paused ? 'Play scenes' : 'Pause motion';
    pause.disabled = reduced.matches;
    pause.setAttribute('aria-pressed', String(paused));
    videos.forEach((video, i) => { if (moving && i === active) play(video); else video.pause(); });
    if (moving) timer = setInterval(() => show((active + 1) % scenes.length), 12000);
  };
  const show = (index) => {
    active = index;
    scenes.forEach((scene, i) => scene.classList.toggle('is-active', i === index));
    buttons.forEach((button, i) => button.setAttribute('aria-pressed', String(i === index)));
    sync();
  };
  buttons.forEach((button, i) => button.addEventListener('click', () => show(i)));
  pause.addEventListener('click', () => { paused = !paused; sync(); });
  reduced.addEventListener('change', () => { paused = reduced.matches; sync(); });
  document.addEventListener('visibilitychange', sync);
  show(0);
})();
