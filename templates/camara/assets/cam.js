/* CAM: the filmed person as layers, framed from where their face is, so things can be drawn BEHIND them.
   Everything is a function of the scene timeline. Data: assets/cam/track.js (python -m tools.footage picture).
   HTML (written by python -m tools.footage scenes): #sNN-cam.cam > .cam-crop > .cam-z > video(s), div.behind, video fg

   CAM.box("#s01-cam", state)               first layout          state = preset name or { x, y, w, h, r, crop: [cx, cy, cw] }
   CAM.move(tl, "#s01-cam", t, state, dur)  glide to a layout (crop = what part of the 1080x1920 shot shows: centre and width)
   CAM.cut(tl, "#s01-cam", t, state)        the same in one frame
        presets: full · close (tighter on the face) · pip (small, bottom right) · pipL (bottom left) · top (slab in the upper
        half) · half (bottom 900 px) · under (bottom 820 px, below a filmed page). All but full centre themselves on the face.
   CAM.punch(tl, "s01", [z0, z1, ...])      zoom per piece between jump cuts (default alternates 1, 1.1): hides the cuts. Values >= 1.
   CAM.push(tl, "s01", t, dur, from, to)    slow push-in on the face (instead of a punch in that stretch)
   CAM.dark0("s01", v) / CAM.dark(tl, "s01", t, dur, v)   the dark plate behind the person: 1 = dark, 0 = as filmed
   CAM.follow(el, "s01", t, k)              call it on every frame: what is drawn behind moves with the hand-held camera
   CAM.head("s01", t) -> { x, top, l, r }   the head in shot px (x centre, top of the hair, left, right)
   CAM.face("s01", t) -> { x, y, w, h }     the face, CAM.eyes -> { x, y }, CAM.mouth -> { x, y, w, h }: never cover the last two
   CAM.each(tl, dur, fn)                    fn(t) on every frame of the scene, forwards or backwards */
(function () {
  "use strict";
  const W = 1080, H = 1920, FPS = window.CAM_FPS || 30, SOFT = "power3.inOut";
  // face: where the middle of the face sits inside the box (shares of its width and height)
  const PRESETS = {
    full: { x: 0, y: 0, w: W, h: H, r: 0, crop: [540, 960, 1080] },
    close: { x: 0, y: 0, w: W, h: H, r: 0, crop: [540, 930, 900], face: [0.5, 0.4] },
    pip: { x: 568, y: 880, w: 320, h: 400, r: 48, crop: [540, 830, 820], face: [0.5, 0.5] },
    pipL: { x: 120, y: 880, w: 320, h: 400, r: 48, crop: [540, 830, 820], face: [0.5, 0.5] },
    top: { x: 60, y: 250, w: 960, h: 620, r: 48, crop: [540, 800, 1000], face: [0.5, 0.5] },
    half: { x: 0, y: 1020, w: W, h: 900, r: 0, crop: [540, 800, 1080], face: [0.5, 0.45] },
    under: { x: 0, y: 1100, w: W, h: 820, r: 0, crop: [540, 800, 1080], face: [0.5, 0.5] },
  };
  const q = s => typeof s === "string" ? document.querySelector(s) : s;
  const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
  const median = a => [...a].sort((x, y) => x - y)[Math.floor(a.length / 2)];
  const sceneOf = e => e.id.replace(/-cam$/, "");
  const track = k => (window.CAM_TRACK || {})[k];

  /* a layout = where the box is, and how the shot is scaled and moved inside it. The shot always fills the box. */
  function layout(state, k) {
    const s = typeof state === "string" ? PRESETS[state] : state;
    const crop = [...(s.crop || [540, 960, Math.min(W, H * s.w / s.h)])];
    const z = s.w / crop[2], tall = s.h / z, seen = track(k) && track(k).face;
    if (s.face && seen && seen.length) {
      crop[0] = median(seen.map(f => f[0])) + (0.5 - s.face[0]) * crop[2];
      crop[1] = median(seen.map(f => f[1])) + (0.5 - s.face[1]) * tall;
    }
    const left = clamp(crop[0] - crop[2] / 2, 0, W - crop[2]), top = clamp(crop[1] - tall / 2, 0, H - tall);
    return {
      box: { left: s.x, top: s.y, width: s.w, height: s.h, borderRadius: s.r || 0 },
      crop: { x: -left * z, y: -top * z, scale: z },
    };
  }
  /* a value of the track between two frames */
  function at(k, name, t) {
    const rows = track(k)[name], x = clamp(t * FPS, 0, rows.length - 1.001), i = Math.floor(x);
    const a = rows[i], b = rows[Math.min(i + 1, rows.length - 1)];
    return a.map((v, j) => v + (b[j] - v) * (x - i));
  }
  function zoom(k, z, t) {
    const h = at(k, "head", t || 0), cx = clamp(h[0], 400, 680), cy = h[1] + 560;
    return { scale: z, x: clamp(W / 2 - cx * z + (cx - W / 2), W - W * z, 0), y: clamp(cy - cy * z, H - H * z, 0) };
  }

  window.CAM = {
    PRESETS,
    box(sel, state) { const e = q(sel), l = layout(state, sceneOf(e)); gsap.set(e, l.box); gsap.set(e.querySelector(".cam-crop"), l.crop); },
    move(tl, sel, t, state, d = 0.5) {
      const e = q(sel), l = layout(state, sceneOf(e)), how = { duration: d, ease: SOFT };
      tl.to(e, { ...l.box, ...how }, t); tl.to(e.querySelector(".cam-crop"), { ...l.crop, ...how }, t);
    },
    cut(tl, sel, t, state) {
      const e = q(sel), l = layout(state, sceneOf(e)), when = Math.max(0, t - 0.01); // a hair early: never one old frame
      tl.set(e, l.box, when); tl.set(e.querySelector(".cam-crop"), l.crop, when);
    },
    punch(tl, k, zooms) {
      const el = `#${k}-cam .cam-z`;
      track(k).cuts.forEach((c, i) => {
        const s = zoom(k, zooms && zooms[i] != null ? zooms[i] : i % 2 ? 1.1 : 1, c + 0.2);
        i ? tl.set(el, s, c - 0.01) : gsap.set(el, s);
      });
    },
    push(tl, k, t, d, from, to) {
      tl.fromTo(`#${k}-cam .cam-z`, zoom(k, from, t), { ...zoom(k, to, t + d), duration: d, ease: "none", immediateRender: false }, t);
    },
    dark0(k, v) { gsap.set(`#${k}-noche`, { opacity: v }); },
    dark(tl, k, t, d, v) { tl.to(`#${k}-noche`, { opacity: v, duration: d, ease: "none" }, t); },
    follow(el, k, t, amount = 1) { const s = at(k, "shake", t); q(el).style.translate = `${(s[0] * amount).toFixed(2)}px ${(s[1] * amount).toFixed(2)}px`; },
    head(k, t) { const [x, top, l, r] = at(k, "head", t); return { x, top, l, r }; },
    face(k, t) { const [x, y, w, h] = at(k, "face", t); return { x, y, w, h }; },
    eyes(k, t) { const [x, y] = at(k, "eyes", t); return { x, y }; },
    mouth(k, t) { const [x, y, w, h] = at(k, "mouth", t); return { x, y, w, h }; },
    each(tl, dur, fn) { const now = { t: 0 }; tl.fromTo(now, { t: 0 }, { t: dur, duration: dur, ease: "none", onUpdate: () => fn(now.t) }, 0); fn(0); },
  };
})();
