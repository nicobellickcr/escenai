/* SCREEN: a filmed page (python -m tools.screen) on a slab that zooms by itself to what the cursor is after.
   The recording has no mouse in it: its path comes in window.SCREENS and is drawn here, sharp at any zoom.
   const scr = SCREEN.play("#s02-scr", "demo", { cursor: "#s02-cursor", from: 0, box, zoom: 1.5, still: false, show: 0 })
        demo   name of the shot in assets/screen/
        from   second of the recording that shows at scene second 0 (same as data-media-start)
        box    slab in frame px, default: as big as fits in { x: 60, y: 140, w: 960, h: 900, r: 48 }; its proportions are the recording's
        zoom   closest it gets (stay under the `scale` of the recording); still: true = never zooms
        show   scene second in which the cursor appears (default: just before it moves, once it is over the slab)
   scr.at(t)             draws the slab and the cursor at scene second t: call it from CAM.each
   scr.xy(t, [px, py])   where a point of the page is on the frame, to draw an arrow or a circle around it */
(function () {
  "use strict";
  const BOX = { x: 60, y: 140, w: 960, h: 900, r: 48 }, MOVE_S = 0.6, REST_S = 0.8, FILL = 0.5, RING_S = 0.45;
  const clamp = (v, a, b) => Math.max(a, Math.min(b, v)), mix = (a, b, p) => a + (b - a) * p;
  const ease = p => { p = clamp(p, 0, 1); return p * p * (3 - 2 * p); };

  /* Where to look, and from when: every click, every place where the cursor stays, and back to the whole page. */
  function looks(d, zoom) {
    const [W, H] = d.size, list = [];
    d.events.forEach((e, i) => {
      if (e.do !== "move" || !e.box) return;
      const after = d.events.slice(i + 1).find(n => n.t > e.t + 0.05), next = d.events[i + 1];
      const clicked = next && next.do === "click";
      if (!clicked && (after ? after.t : d.dur) - e.t < REST_S) return;
      const z = clamp(FILL * W / e.box[2], 1, zoom), hw = W / 2 / z, hh = H / 2 / z;
      list.push({ t: Math.max(0, e.t - MOVE_S), z, x: clamp(e.box[0] + e.box[2] / 2, hw, W - hw), y: clamp(e.box[1] + e.box[3] / 2, hh, H - hh) });
      if (clicked) list.push({ t: e.t + 0.35, z: 1, x: W / 2, y: H / 2, back: true });
    });
    return list.filter((l, i) => !(l.back && list[i + 1] && list[i + 1].t - l.t < 1)); // no way back when the next look starts right after
  }
  /* second of the recording in which the cursor first does something: it moves, or clicks where it already was */
  function firstMove(d) {
    const i = d.cursor.findIndex(c => Math.hypot(c[0] - d.cursor[0][0], c[1] - d.cursor[0][1]) > 1);
    return Math.min(i < 0 ? Infinity : Math.max(0, i - 1) / d.fps, d.events.length ? d.events[0].t : Infinity);
  }

  window.SCREEN = {
    play(sel, name, o = {}) {
      const d = (window.SCREENS || {})[name], el = document.querySelector(sel), from = o.from || 0;
      if (!d) throw new Error(`SCREEN: no recording called ${name} in assets/screen/screens.js`);
      const [W, H] = d.size, fit = Math.min(BOX.w / W, BOX.h / H); // the slab takes the shape of the recording
      const b = { ...BOX, x: BOX.x + (BOX.w - W * fit) / 2, w: W * fit, h: H * fit, ...o.box }, k = b.w / W;
      if (Math.abs(b.h / H / k - 1) > 0.01) throw new Error(`SCREEN: ${name} is ${W}x${H}, its box ${b.w}x${b.h}: give the box the same proportions`);
      const zoomer = el.querySelector(".scr-z"), cursor = o.cursor && document.querySelector(o.cursor);
      const list = o.still ? [] : looks(d, o.zoom || 1.5), scene = el.closest("[data-composition-id]") || document;
      for (const e of [el, ...scene.querySelectorAll(".scr-shadow, .scr-edge")]) {
        gsap.set(e, { left: b.x, top: b.y, width: b.w, height: b.h, borderRadius: b.r });
      }

      const view = r => list.reduce((v, l) => {
        const p = ease((r - l.t) / MOVE_S);
        return p ? { z: Math.exp(mix(Math.log(v.z), Math.log(l.z), p)), x: mix(v.x, l.x, p), y: mix(v.y, l.y, p) } : v;
      }, { z: 1, x: W / 2, y: H / 2 });
      const xy = (t, p) => { const v = view(from + t); return [b.x + b.w / 2 + (p[0] - v.x) * k * v.z, b.y + b.h / 2 + (p[1] - v.y) * k * v.z]; };
      const tip = t => {
        const i = clamp((from + t) * d.fps, 0, d.cursor.length - 1), n = Math.floor(i), A = d.cursor[n], B = d.cursor[Math.min(n + 1, d.cursor.length - 1)];
        return xy(t, [mix(A[0], B[0], i - n), mix(A[1], B[1], i - n)]);
      };
      const outside = ([x, y]) => x < b.x || x > b.x + b.w || y < b.y || y > b.y + b.h;
      let show = o.show ?? Math.max(0, firstMove(d) - from - 0.25);
      while (o.show == null && show < d.dur - from && outside(tip(show))) show += 1 / d.fps;
      return {
        xy, tip,
        at(t) {
          const v = view(from + t), z = v.z;
          zoomer.style.transform = `translate(${(b.w / 2 - v.x * k * z).toFixed(3)}px,${(b.h / 2 - v.y * k * z).toFixed(3)}px) scale(${z.toFixed(5)})`;
          if (!cursor) return;
          const [x, y] = tip(t), clicks = d.events.filter(e => e.do === "click" && e.t <= from + t);
          const p = clicks.length ? (from + t - clicks[clicks.length - 1].t) / RING_S : 1, ring = cursor.querySelector("i");
          cursor.style.opacity = clamp((t - show) / 0.25, 0, 1);
          cursor.style.transform = `translate(${x.toFixed(2)}px,${y.toFixed(2)}px)`;
          ring.style.opacity = p < 1 ? 1 - p : 0;
          ring.style.transform = `scale(${0.25 + 0.75 * ease(p)})`;
        },
      };
    },
  };
})();
