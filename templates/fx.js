/* Series motion vocabulary (series/design.md). Canonical copy: templates/fx.js (make-video step 0 copies it). Every helper adds tweens to a paused scene timeline at time t.
   Deterministic: everything is a function of timeline time (no clocks, no Math.random). */
(function () {
  const FX = {
    /* springy pop-in */
    pop(tl, sel, t, o = {}) {
      tl.fromTo(sel, { opacity: 0, scale: o.from ?? 0.6, y: o.y ?? 30 },
        { opacity: 1, scale: 1, y: 0, duration: o.d ?? 0.4, ease: o.ease ?? "back.out(1.9)", stagger: o.stagger ?? 0 }, t);
    },
    /* soft rise with blur (body text, labels) */
    rise(tl, sel, t, o = {}) {
      tl.fromTo(sel, { opacity: 0, y: o.y ?? 40, filter: "blur(8px)" },
        { opacity: 1, y: 0, filter: "blur(0px)", duration: o.d ?? 0.35, ease: "expo.out", stagger: o.stagger ?? 0 }, t);
    },
    /* plain fade */
    fade(tl, sel, t, d = 0.3, to = 1) {
      tl.fromTo(sel, { opacity: 0 }, { opacity: to, duration: d, ease: "power2.out" }, t);
    },
    /* exit: one clean move, shorter than the entrance */
    out(tl, sel, t, o = {}) {
      tl.to(sel, { opacity: 0, y: o.y ?? -50, filter: "blur(8px)", duration: o.d ?? 0.2, ease: "power3.in" }, t);
    },
    /* SEAM-SAFE ENTRY (added after ep 001, whose cuts "blinked" empty for 1-2 frames).
       The scene's anchor is fully visible on frame 0 and settles into place: no fade from nothing.
       Use it for the first element of every scene; pop/rise the rest on their words. */
    enter(tl, sel, o = {}) {
      tl.fromTo(sel, { opacity: 1, scale: o.from ?? 1.04, y: o.y ?? 24 },
        { opacity: 1, scale: 1, y: 0, duration: o.d ?? 0.35, ease: "expo.out" }, 0);
    },
    /* SEAM-SAFE EXIT: a short motion-blurred lift in the last 0.12 s that stays clearly visible (60 %),
       so outgoing and incoming scenes meet with content on both sides of the cut.
       (ep 002 QA: fading to 15 % read as a dim blink at 6 cuts.) */
    exit(tl, sel, sceneDur, o = {}) {
      const d = o.d ?? 0.12;
      tl.to(sel, { opacity: 0.6, y: o.y ?? -24, filter: "blur(4px)", duration: d, ease: "power2.in" }, sceneDur - d);
    },
    /* slow camera push-in, <= 5 % */
    push(tl, sel, dur, amt = 1.04, origin = "50% 40%") {
      tl.fromTo(sel, { scale: 1 }, { scale: amt, duration: dur, ease: "power1.inOut", transformOrigin: origin }, 0);
    },
    /* draw an SVG stroke (path needs pathLength="1") */
    draw(tl, sel, t, d = 0.5, ease = "power2.inOut") {
      tl.fromTo(sel, { strokeDasharray: 1, strokeDashoffset: 1 }, { strokeDashoffset: 0, duration: d, ease }, t);
    },
    /* type text character by character into an element */
    type(tl, el, text, t, cps = 22) {
      const st = { n: 0 };
      tl.fromTo(st, { n: 0 }, {
        n: text.length, duration: Math.max(0.05, text.length / cps), ease: "none",
        onUpdate: () => { el.textContent = text.slice(0, Math.round(st.n)); },
      }, t);
      el.textContent = "";
    },
    /* count a number up (integer), with optional suffix */
    count(tl, el, from, to, t, d = 1, suffix = "") {
      const c = { v: from };
      tl.fromTo(c, { v: from }, { v: to, duration: d, ease: "power3.out",
        onUpdate: () => { el.textContent = String(Math.round(c.v)) + suffix; } }, t);
    },
    /* cursor blink: deterministic on/off steps between t0 and t1 */
    blink(tl, sel, t0, t1, period = 0.5) {
      for (let t = t0; t < t1; t += period) {
        tl.set(sel, { opacity: 1 }, t);
        tl.set(sel, { opacity: 0 }, Math.min(t + period / 2, t1));
      }
      tl.set(sel, { opacity: 1 }, t1);
    },
    /* swap an element's text from a to b at time t (seek-safe: driven by onUpdate, not callbacks) */
    swap(tl, el, a, b, t) {
      const s = { p: 0 };
      tl.fromTo(s, { p: 0 }, { p: 1, duration: 0.02, ease: "none", onUpdate: () => { el.textContent = s.p >= 0.5 ? b : a; } }, t);
    },
    /* one glow flash on an element's overlay (opacity only) */
    flash(tl, sel, t, peak = 1, rest = 0.2) {
      tl.fromTo(sel, { opacity: 0 }, { opacity: peak, duration: 0.12, ease: "power2.out" }, t);
      tl.to(sel, { opacity: rest, duration: 0.6, ease: "power2.out" }, t + 0.12);
    },
  };
  window.FX = FX;
})();
