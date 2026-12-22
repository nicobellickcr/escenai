/* Runs in the filmed page and in each of its iframes (tools/screen.py puts it there before the page's own scripts).
   __film.hide(css)   keeps those selectors out of the picture, web components included.
   __film.tick(ms)    moves what Playwright's clock does not: CSS and SVG animations and <video>. Then it checks what is hidden.
   __film.paint()     runs the page's requestAnimationFrame callbacks.
   __film.reads(words, sight)  finds a word that may not be on screen. sight: the part of an iframe that is in the picture. */
(() => {
  const later = window.setTimeout.bind(window);
  const media = HTMLMediaElement.prototype, { play, pause } = media;
  let held = false; // false while the page is being prepared in real time

  /* A web component keeps its content apart: the page's styles, queries and list of animations don't reach it. */
  const roots = new Set([document]), attach = Element.prototype.attachShadow;
  Element.prototype.attachShadow = function (o) { const r = attach.call(this, o); roots.add(r); return r; };
  const meet = r => { // the ones written in the HTML never call attachShadow
    for (const e of r.querySelectorAll('*')) if (e.shadowRoot && !roots.has(e.shadowRoot)) { roots.add(e.shadowRoot); meet(e.shadowRoot); }
  };
  const here = () => [...roots].filter(r => r === document || (r.isConnected && r.ownerDocument === document));
  const all = css => here().flatMap(r => [...r.querySelectorAll(css)]);

  let secret = [], sheet = null;
  const dress = () => { // on every tick, because components replace their own sheets
    if (sheet) for (const r of here()) if (!r.adoptedStyleSheets.includes(sheet)) r.adoptedStyleSheets = [...r.adoptedStyleSheets, sheet];
  };
  const drawn = e => getComputedStyle(e).display !== 'none';
  const cover = () => { // the page may have a stronger rule than the sheet: nothing beats the element's own style
    const met = secret.filter(s => all(s).length);
    const shown = s => { all(s).filter(drawn).forEach(e => e.style.setProperty('display', 'none', 'important')); return all(s).some(drawn); };
    return { met, drawn: met.find(shown) || null };
  };

  /* The fake clock calls requestAnimationFrame every 16 ms, which never lands on a film frame. Once time is stopped the
     callbacks wait here for paint(). Set before the page's scripts, because libraries keep the function they found. */
  const waiting = new Map(); let turn = 1e9; // far from the clock's own numbers
  const wrap = (name, mine) => { // the first to write here is the clock library; a page that writes later gets what it wrote
    const own = window[name]; let clock = own, given = own;
    Object.defineProperty(window, name, {
      configurable: true, get: () => given,
      set: f => { if (clock !== own) given = f; else { clock = f; given = x => mine(clock, x); } },
    });
  };
  wrap('requestAnimationFrame', (clock, f) => { if (!held) return clock(f); waiting.set(++turn, f); return turn; });
  wrap('cancelAnimationFrame', (clock, id) => { if (!waiting.delete(id)) clock(id); });

  media.play = function () {
    this.__rolls = true;
    if (!held) return play.call(this);
    if (this.readyState < 1 && this.networkState !== HTMLMediaElement.NETWORK_LOADING) this.load(); // preload="none": nothing would ever arrive
    return Promise.resolve();
  };
  media.pause = function () { this.__rolls = false; pause.call(this); };

  const mine = new WeakSet(); // what this script paused; an animation the page paused itself stays where it is
  const stop = Animation.prototype.pause;
  Animation.prototype.pause = function () { mine.delete(this); stop.call(this); };
  const resting = a => a instanceof CSSAnimation && a.effect?.target // a page also pauses them with a class or :hover
    && !getComputedStyle(a.effect.target, a.effect.pseudoElement).animationPlayState.includes('running');
  const animations = ms => {
    for (const a of here().flatMap(r => r.getAnimations())) {
      if (!(a.timeline instanceof DocumentTimeline)) continue; // it follows the scroll, not the time
      if (resting(a)) continue;
      if (a.playState === 'running') { stop.call(a); mine.add(a); }
      if (a.playState !== 'paused' || !mine.has(a)) continue;
      const end = a.effect ? a.effect.getComputedTiming().endTime : Infinity, t = (a.currentTime || 0) + ms * a.playbackRate;
      if (t >= end || t < 0) a.finish(); else a.currentTime = t;
    }
    for (const g of all('svg')) {
      if (g.ownerSVGElement) continue;
      if (!g.animationsPaused()) { g.pauseAnimations(); mine.add(g); }
      if (mine.has(g)) g.setCurrentTime(g.getCurrentTime() + ms / 1000);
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

  /* Is any of this rectangle of `el` in sight? A fixed element is cut only by the window, an absolute one by the
     positioned boxes around it, and body's overflow belongs to the window. When in doubt: yes. */
  const seen = (el, r, sight) => {
    if (!el || !el.checkVisibility({ opacityProperty: true, visibilityProperty: true })) return false;
    let [l, t, x, b] = [Math.max(r.left, sight[0]), Math.max(r.top, sight[1]), Math.min(r.right, sight[2]), Math.min(r.bottom, sight[3])];
    for (let a = el, loose = false; a && a !== document.body && a !== document.documentElement; a = a.parentElement || a.getRootNode().host) {
      const { overflow, position, display } = getComputedStyle(a);
      if (loose && position === 'static') continue;
      if (overflow !== 'visible' && display !== 'inline' && display !== 'contents') { // scrolled out of its box: not on screen
        const c = a.getBoundingClientRect();
        [l, t, x, b] = [Math.max(l, c.left), Math.max(t, c.top), Math.min(x, c.right), Math.min(b, c.bottom)];
      }
      if (position === 'fixed') break;
      loose = position === 'absolute';
    }
    return x - l > 1 && b - t > 1;
  };

  /* Does the text of node b start away from where the text of node a ends: on another line, or after a gap? */
  const apart = (a, b) => {
    const box = (n, i) => { const r = document.createRange(); r.setStart(n, i); r.setEnd(n, i + 1); return r.getBoundingClientRect(); };
    const p = box(a, a.length - 1), q = box(b, 0), half = p.height / 2;
    return Math.abs(q.top + q.height / 2 - p.top - half) > half || Math.abs(q.left - p.right) > half;
  };

  /* A phrase may start in one tag and end in another. Returns the text in sight that has it. */
  const inText = (root, any, sight) => {
    const walk = document.createTreeWalker(root, NodeFilter.SHOW_TEXT), found = [];
    for (let n = walk.nextNode(); n; n = walk.nextNode()) if (n.data) found.push(n);
    if (found.map(n => n.data).join('').search(any) < 0) return null; // measuring where every text ends is slow
    const nodes = [];
    let text = '';
    found.forEach((n, i) => { // "Mac" over "Para" is not "cpa"
      if (i && apart(found[i - 1], n)) text += '\n';
      nodes.push([text.length, n]); text += n.data;
    });
    const node = i => nodes.findLast(([from]) => from <= i);
    for (const m of text.matchAll(any)) {
      const end = m.index + m[0].length, [a, first] = node(m.index), [z, last] = node(end - 1), range = document.createRange();
      range.setStart(first, m.index - a); range.setEnd(last, end - z);
      if ([first, last].every(n => seen(n.parentElement || root.host, range.getBoundingClientRect(), sight))) return first === last ? first.data : m[0];
    }
    return null;
  };

  const FIELDS = 'input:not([type=hidden], [type=checkbox], [type=radio], [type=range], [type=color]), textarea, select';
  const said = f => {
    if (f.tagName === 'SELECT') return [...(f.multiple || f.size > 1 ? f.options : f.selectedOptions)].map(o => o.text).join(' ');
    return f.value ? (f.type === 'password' ? '' : f.value) : f.placeholder || ''; // a password is drawn as dots
  };

  window.__film = {
    hold() { held = true; all('video').forEach(freeze); },
    hide(css) {
      secret = css; sheet = new CSSStyleSheet();
      for (const s of css) sheet.insertRule(`${s}{display:none!important}`); // one rule each: a wrong one would take the others with it
      dress();
    },
    paint() {
      const now = performance.now();
      for (const [id, f] of [...waiting]) {
        if (!waiting.delete(id)) continue; // one before it cancelled it
        try { f(now); } catch (e) { console.error(e); }
      }
    },
    async tick(ms) {
      if (!held) this.hold(); // a new page, or an iframe that was not there before
      here().forEach(meet); dress();
      animations(ms);
      await Promise.all(all('video').map(v => video(v, ms)));
      return cover();
    },
    reads(words, sight) {
      // \s*: "api key" is also "api<br>key" and "apikey"
      const any = new RegExp(words.map(w => w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&').replace(/\s+/g, '\\s*')).join('|'), 'gi');
      sight ??= [0, 0, innerWidth, innerHeight];
      let text = null;
      if (!here().some(r => (text = inText(r, any, sight)))) {
        const field = all(FIELDS).find(f => said(f).search(any) >= 0 && seen(f, f.getBoundingClientRect(), sight));
        text = field && said(field);
      }
      return text ? text.trim().slice(0, 90) : null;
    },
  };
})();
