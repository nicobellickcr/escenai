/* Runs inside the filmed page (tools/screen.py puts it there before the page's own scripts).
   __film.tick(ms) moves what Playwright's clock does not: CSS animations and <video>.
   __film.reads(words) finds a word that may not be on screen. */
(() => {
  const later = window.setTimeout.bind(window);
  const media = HTMLMediaElement.prototype, { play, pause } = media;
  let held = false; // false while the page is being prepared in real time

  media.play = function () { this.__rolls = true; return held ? Promise.resolve() : play.call(this); };
  media.pause = function () { this.__rolls = false; pause.call(this); };

  const animations = ms => {
    for (const a of document.getAnimations({ subtree: true })) {
      if (a.playState === 'running') a.pause();
      if (a.playState !== 'paused') continue;
      const end = a.effect ? a.effect.getComputedTiming().endTime : Infinity, t = (a.currentTime || 0) + ms;
      if (t >= end) a.finish(); else a.currentTime = t;
    }
  };

  const freeze = v => { if (!v.paused) { v.__rolls = true; pause.call(v); } }; // from now on only tick moves it

  const video = (v, ms) => {
    freeze(v); // one that started by itself (autoplay) since the last frame
    if (!v.__rolls || !v.duration || v.readyState < 1) return null;
    const t = v.currentTime + ms / 1000;
    if (t >= v.duration && !v.loop) { v.__rolls = false; v.dispatchEvent(new Event('ended')); return null; }
    return new Promise(done => {
      const drawn = new Promise(yes => v.requestVideoFrameCallback(yes));
      v.addEventListener('seeked', () => { drawn.then(done); later(done, 120); }, { once: true }); // 120: the same frame again
      later(done, 5000); // a video that never answers must not stop the film
      v.currentTime = t % v.duration;
    });
  };

  const seen = node => {
    const el = node.parentElement, range = document.createRange();
    if (!el || !el.checkVisibility({ opacityProperty: true, visibilityProperty: true })) return false;
    range.selectNodeContents(node);
    const r = range.getBoundingClientRect();
    let [l, t, x, b] = [Math.max(r.left, 0), Math.max(r.top, 0), Math.min(r.right, innerWidth), Math.min(r.bottom, innerHeight)];
    for (let a = el; a && a !== document.documentElement; a = a.parentElement) {
      if (getComputedStyle(a).overflow === 'visible') continue; // scrolled out of its box: not on screen
      const c = a.getBoundingClientRect();
      [l, t, x, b] = [Math.max(l, c.left), Math.max(t, c.top), Math.min(x, c.right), Math.min(b, c.bottom)];
    }
    return x - l > 1 && b - t > 1;
  };

  window.__film = {
    hold() { held = true; document.querySelectorAll('video').forEach(freeze); },
    async tick(ms) { animations(ms); await Promise.all([...document.querySelectorAll('video')].map(v => video(v, ms))); },
    reads(words) {
      const any = new RegExp(words.map(w => w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|'), 'i');
      const walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
      for (let n = walk.nextNode(); n; n = walk.nextNode()) if (any.test(n.data) && seen(n)) return n.data.trim().slice(0, 90);
      return null;
    },
  };
})();
