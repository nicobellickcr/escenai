/* CINE: motion helpers for modo cine (docs/cine.md), vertical 9:16, 30 fps. Global CINE.* on GSAP.

   Contract (same as templates/fx.js / HyperFrames): every helper only ADDS finite tweens to the paused scene timeline
   you pass in. No clocks, no Math.random, no timers, no requestAnimationFrame, no repeat:-1. Times are seconds on that
   scene timeline. F = one frame. Nothing here tweens left/top/width/height, display or visibility. Never put a CSS
   transform on an element these helpers move: put rest offsets on a wrapper (`.cn-at`).

   Seam rules: the incoming scene's stage is fully visible on its frame 0; the outgoing scene is still visible on its
   last frame. CINE.enter / CINE.exit / CINE.whip keep opacity >= .8 at every seam (a blank frame between scenes reads
   as a glitch on a phone).

   Colours: CINE.C holds the cine palette, resolved ONCE from the CSS variables that `tools.estilo apply` injects
   (--cn-*), with fallbacks so the shell works before apply. Use it only where CSS cannot reach (canvas 2D drawing);
   in HTML/SVG use var(--cn-*) directly. CINE.font(kind) gives the family list for canvas text ("display" | "body" | "mono").

   API
   CINE.enter(tl, sel, o)              frame 0 of every scene after the hook: stage visible, settles from a 3 % camera
                                       overshoot (scale o.from=1.03 -> 1, 9 F, expo.out). Like a camera finding focus.
   CINE.exit(tl, sel, sceneDur, o)     last 5 F: stage keeps pushing (scale -> o.to=1.04), opacity floor .85. No blur.
   CINE.whip(tl, out, inn, t, o)       <= 6 F whip: `out` slides o.dir*-x and blurs (3 F), `inn` arrives from +x unblurring
                                       (3 F). Either side may be null: in the OUTGOING scene call whip(tl,"#sNN-stage",null,
                                       dur-3F); in the INCOMING scene whip(tl,null,"#sNN-stage",0). o: {dir:1|-1, dist:220, blur:22}
   CINE.callout(tl, sel, t, o)         numbered callout in 8 F: eyebrow wipes on (0-4 F), title rises (2-8 F), subtitle (3-8 F),
                                       leader line draws (2-8 F), dot pops. o.leader / o.dot when they live outside the callout
                                       box; o.out = seconds when it leaves (5 F). Markup: see templates/cine/README.md.
   CINE.stat(tl, sel, values, times, o) up to 3 counters. sel = the .cn-stats strip; values = [{to, from=0, dec=0, pre="",
                                       suf=""}] or plain numbers; times = spoken-word seconds per column. Each column lands
                                       (6 F) 2 F before its word, the number rolls 0.5 s power3.out. Hairlines are CSS.
   CINE.count(tl, el, v, t, d)         one rolling number (used by stat; also the payoff number). v as in stat.
   CINE.glass(tl, sel, t, o)           glass box reveal: scale .9 -> 1 (back.out), edge glow comes up, sheen sweeps once.
                                       sel may match many; o.stagger (s), o.from (scale), o.glow (0..1 final edge glow).
   CINE.scrim(tl, sel, t, o)           scrim behind a text band: opacity 0 -> o.to=1 in o.d=6 F (or set at t if o.d=0).
   CINE.push(tl, sel, t, dur, scale, o) slow camera push on a 2D layer: scale 1 -> scale (<= 1.08) over dur, sine.inOut.
                                       o.origin (transform-origin), o.y (drift px). Push and punch on DIFFERENT elements.
   CINE.punch(tl, sel, t, o)           4 % landing punch for the payoff: 1 -> 1.04 in 2 F, back in 6 F. Punch a wrapper.
   CINE.draw(tl, sel, t, d, ease)      draw an SVG stroke (path needs pathLength="1").

   Captions are NOT here: `python -m tools.captions` writes compositions/captions.html with its own runtime.
*/
(function () {
  "use strict";
  var FPS = 30; // modo cine renders at 30 fps (index.html data-fps="30"); F keeps 2D beats on whole frames
  var F = 1 / FPS;
  var HEX6 = /^#[0-9a-fA-F]{6}$/;

  /* Read a CSS custom property from :root. Only 6-digit hex is accepted for colours because cine3d.js turns them
     into rgba()/THREE.Color; anything else (a hand-edited value, an unset var) falls back. */
  function cssVar(name, fallback) {
    var v = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
    return v || fallback;
  }
  function cssHex(name, fallback) {
    var v = cssVar(name, fallback);
    return HEX6.test(v) ? v : fallback;
  }
  function palette() {
    return {
      noche: cssHex("--cn-noche", "#070B16"),
      fondo: cssHex("--cn-fondo", cssHex("--bg", "#0B1324")),
      superficie: cssHex("--cn-superficie", cssHex("--surface", "#18243D")),
      texto: cssHex("--cn-texto", cssHex("--ink", "#F1F5FA")),
      suave: cssHex("--cn-suave", cssHex("--ink-2", "#9AABC4")),
      frio: cssHex("--cn-frio", cssHex("--accent-2", "#7CC4FF")),
      calido: cssHex("--cn-calido", cssHex("--accent", "#FFB547")),
      ok: cssHex("--cn-ok", "#4FD18B"),
    };
  }
  var FONTS = {
    display: ["--font-display", 'system-ui, sans-serif'],
    body: ["--font-body", 'system-ui, sans-serif'],
    mono: ["--font-mono", 'ui-monospace, monospace'],
  };

  function q(sel) {
    return typeof sel === "string" ? document.querySelector(sel) : sel;
  }
  function fmt(v, x) {
    var n = v.dec ? x.v.toFixed(v.dec) : String(Math.round(x.v));
    return (v.pre || "") + n + (v.suf || "");
  }
  function norm(v) {
    return typeof v === "number" ? { to: v } : v;
  }

  var CINE = {
    F: F,
    FPS: FPS,
    C: palette(),
    cssVar: cssVar,
    cssHex: cssHex,

    /* canvas text family, e.g. ctx.font = "800 64px " + CINE.font("display") */
    font: function (kind) {
      var f = FONTS[kind] || FONTS.display;
      return cssVar(f[0], f[1]);
    },

    enter: function (tl, sel, o) {
      o = o || {};
      tl.fromTo(sel, { opacity: 1, scale: o.from != null ? o.from : 1.03, y: o.y != null ? o.y : 0 },
        { opacity: 1, scale: 1, y: 0, duration: (o.f || 9) * F, ease: "expo.out" }, 0);
    },

    exit: function (tl, sel, sceneDur, o) {
      o = o || {};
      var d = 5 * F;
      tl.to(sel, { scale: o.to != null ? o.to : 1.04, opacity: 0.85, duration: d, ease: "power2.in" }, sceneDur - d);
    },

    whip: function (tl, out, inn, t, o) {
      o = o || {};
      var dir = o.dir || 1;
      var dist = o.dist != null ? o.dist : 220;
      var blur = o.blur != null ? o.blur : 22;
      if (out) {
        tl.fromTo(out, { x: 0, filter: "blur(0px)", opacity: 1 },
          { x: -dir * dist, filter: "blur(" + blur + "px)", opacity: 0.85, duration: 3 * F, ease: "power3.in", immediateRender: false }, t);
      }
      if (inn) {
        tl.fromTo(inn, { x: dir * dist, filter: "blur(" + blur + "px)", opacity: 1 },
          { x: 0, filter: "blur(0px)", opacity: 1, duration: 3 * F, ease: "power3.out" }, out ? t + 3 * F : t);
      }
    },

    callout: function (tl, sel, t, o) {
      o = o || {};
      var root = q(sel);
      var eb = root.querySelector(".cn-eyebrow");
      var ti = root.querySelector(".cn-ctitle");
      var sub = root.querySelector(".cn-csub");
      var line = root.querySelector(".cn-leader-path") || (o.leader && q(o.leader));
      var dot = root.querySelector(".cn-leader-dot") || (o.dot && q(o.dot));
      tl.fromTo(root, { opacity: 0 }, { opacity: 1, duration: F, ease: "none" }, t);
      tl.fromTo(eb, { clipPath: "inset(0 100% 0 0)" }, { clipPath: "inset(0 0% 0 0)", duration: 4 * F, ease: "power2.out" }, t);
      tl.fromTo(ti, { opacity: 0, y: 26 }, { opacity: 1, y: 0, duration: 6 * F, ease: "expo.out" }, t + 2 * F);
      if (sub) tl.fromTo(sub, { opacity: 0, y: 16 }, { opacity: 1, y: 0, duration: 5 * F, ease: "expo.out" }, t + 3 * F);
      if (line) tl.fromTo(line, { strokeDasharray: 1, strokeDashoffset: 1 }, { strokeDashoffset: 0, duration: 6 * F, ease: "power2.inOut" }, t + 2 * F);
      if (dot) tl.fromTo(dot, { opacity: 0, scale: 0.2, transformOrigin: "50% 50%" }, { opacity: 1, scale: 1, duration: 3 * F, ease: "back.out(2)" }, t + 7 * F);
      if (o.out != null) {
        var els = [ti, sub, eb].filter(Boolean);
        tl.to(els, { opacity: 0, y: -10, duration: 5 * F, ease: "power2.in" }, o.out);
        if (line) tl.to(line, { strokeDashoffset: -1, duration: 5 * F, ease: "power2.in" }, o.out);
        if (dot) tl.to(dot, { opacity: 0, duration: 3 * F, ease: "none" }, o.out);
      }
    },

    count: function (tl, el, v, t, d) {
      el = q(el);
      v = norm(v);
      var x = { v: v.from || 0 };
      el.textContent = fmt(v, x);
      tl.fromTo(x, { v: v.from || 0 }, {
        v: v.to, duration: d || 0.5, ease: "power3.out",
        onUpdate: function () { el.textContent = fmt(v, x); },
      }, t);
    },

    stat: function (tl, sel, values, times, o) {
      o = o || {};
      var cols = q(sel).querySelectorAll(".cn-stat");
      values.forEach(function (v, i) {
        var col = cols[i];
        if (!col) return;
        var t = times[i];
        tl.fromTo(col, { opacity: 0, y: 18 }, { opacity: 1, y: 0, duration: 6 * F, ease: "expo.out" }, t - 2 * F);
        CINE.count(tl, col.querySelector(".cn-stat-n"), v, t, o.d || 0.5);
      });
    },

    glass: function (tl, sel, t, o) {
      o = o || {};
      var els = typeof sel === "string" ? document.querySelectorAll(sel) : [sel];
      var st = o.stagger || 0;
      Array.prototype.forEach.call(els, function (el, i) {
        var ti = t + i * st;
        tl.fromTo(el, { opacity: 0, scale: o.from != null ? o.from : 0.9, "--cn-glow": 0 },
          { opacity: 1, scale: 1, "--cn-glow": o.glow != null ? o.glow : 1, duration: 8 * F, ease: "back.out(1.5)" }, ti);
        var sh = el.querySelector(".cn-sheen");
        if (sh) tl.fromTo(sh, { xPercent: -140 }, { xPercent: 140, duration: 12 * F, ease: "power2.inOut" }, ti + 2 * F);
      });
    },

    scrim: function (tl, sel, t, o) {
      o = o || {};
      var d = o.d != null ? o.d : 6 * F;
      if (d === 0) tl.set(sel, { opacity: o.to != null ? o.to : 1 }, t);
      else tl.fromTo(sel, { opacity: o.from != null ? o.from : 0 }, { opacity: o.to != null ? o.to : 1, duration: d, ease: "power1.inOut" }, t);
    },

    push: function (tl, sel, t, dur, scale, o) {
      o = o || {};
      tl.fromTo(sel, { scale: 1, y: 0, transformOrigin: o.origin || "50% 45%" },
        { scale: Math.min(scale || 1.05, 1.08), y: o.y || 0, duration: dur, ease: o.ease || "sine.inOut" }, t);
    },

    punch: function (tl, sel, t, o) {
      o = o || {};
      var s = o.scale || 1.04;
      tl.fromTo(sel, { scale: 1 }, { scale: s, duration: 2 * F, ease: "power2.out", immediateRender: false }, t);
      tl.fromTo(sel, { scale: s }, { scale: 1, duration: 6 * F, ease: "power3.out", immediateRender: false }, t + 2 * F);
    },

    draw: function (tl, sel, t, d, ease) {
      tl.fromTo(sel, { strokeDasharray: 1, strokeDashoffset: 1 }, { strokeDashoffset: 0, duration: d || 0.4, ease: ease || "power2.inOut" }, t);
    },
  };
  window.CINE = CINE;
})();
