/* DEMO hook shot (per episode: rewrite the world, keep the shape). A phone whose screen shows HOOK_SCREEN, a thin
   frio link rising out of it through network nodes to a far server, packets riding the link.

   Shared by compositions/hook.html (frame 0 = the cover) and compositions/cta.html (the loop: the CTA renders the SAME
   world and returns to the frame-0 camera pose in its last 0.5 s). Keep every frame-0 decision here so both match.
   `tools.estilo apply --modo cine` copies this file only if the episode has none, so your rewrite is never replaced.

   SHOT_HOOK.build(canvas) -> {st, path, render(t, o), ready}
     render(t, o): t = hook-local seconds for the camera path; o.pose overrides the camera; o.w = world time for the
     packets (default t). World time 0 must look identical in both scenes: the packets are periodic in w.
     ready: a Promise that resolves once the screen was redrawn with the loaded fonts (pass it to CINE3D.drive). */
(function () {
  "use strict";

  /* ================= EPISODE DATA: what the phone screen says (the scene of your hook) ================= */
  var HOOK_SCREEN = { app: "Tu app", titulo: "Mensaje nuevo", linea: "Cambia esto por la escena de tu gancho" };
  /* ===================================================================================================== */

  var K = CINE3D, C = CINE3D.COL;
  var PERIOD = 1.6; // s between packets on the link
  var MOVE_AT = 0.4; // camera starts moving (hook rule: title landed at 0, motion from ~0.4 s)

  /* greedy word wrap for canvas text: returns the lines that fit in maxW */
  function wrap(ctx, text, maxW) {
    var lines = [], cur = "";
    text.split(/\s+/).forEach(function (w) {
      var next = cur ? cur + " " + w : w;
      if (cur && ctx.measureText(next).width > maxW) { lines.push(cur); cur = w; } else cur = next;
    });
    if (cur) lines.push(cur);
    return lines;
  }

  /* Neutral placeholder UI: status bar, app name, a notification card with the title and one line, and a frio
     "loading" pill (cool = technology: the request the video is about). Colours and fonts come from the creator's look. */
  function drawScreen(ctx, w, h) {
    var display = CINE.font("display"), body = CINE.font("body"), mono = CINE.font("mono");
    var g = ctx.createLinearGradient(0, 0, 0, h);
    g.addColorStop(0, C.superficie); g.addColorStop(1, C.fondo);
    ctx.fillStyle = g; ctx.fillRect(0, 0, w, h);
    ctx.textBaseline = "alphabetic";
    ctx.fillStyle = C.suave; ctx.font = "700 30px " + mono;
    ctx.fillText("9:41", 60, 86);
    ctx.fillStyle = C.suave; ctx.font = "700 32px " + mono;
    ctx.fillText(HOOK_SCREEN.app.toUpperCase(), 60, 230);
    // notification card
    var cy = 290, ch = 560;
    ctx.fillStyle = K.mixHex(C.superficie, C.texto, 0.08);
    ctx.beginPath(); ctx.roundRect(44, cy, w - 88, ch, 44); ctx.fill();
    ctx.fillStyle = C.frio;
    ctx.beginPath(); ctx.arc(120, cy + 92, 36, 0, Math.PI * 2); ctx.fill();
    ctx.fillStyle = C.texto; ctx.font = "800 72px " + display;
    wrap(ctx, HOOK_SCREEN.titulo, w - 260).slice(0, 2).forEach(function (l, i) { ctx.fillText(l, 180, cy + 118 + i * 78); });
    ctx.fillStyle = C.suave; ctx.font = "500 44px " + body;
    wrap(ctx, HOOK_SCREEN.linea, w - 176).slice(0, 4).forEach(function (l, i) { ctx.fillText(l, 88, cy + 300 + i * 58); });
    // placeholder rows: the rest of the app, deliberately abstract
    ctx.fillStyle = K.mixHex(C.superficie, C.texto, 0.05);
    [0, 1, 2].forEach(function (i) { ctx.beginPath(); ctx.roundRect(44, 900 + i * 150, w - 88, 120, 30); ctx.fill(); });
    // "loading" pill
    ctx.fillStyle = K.mixHex(C.fondo, C.frio, 0.18);
    ctx.beginPath(); ctx.roundRect(60, h - 190, 360, 72, 36); ctx.fill();
    ctx.fillStyle = C.frio; ctx.font = "700 28px " + mono; ctx.fillText("CARGANDO…", 96, h - 143);
  }

  function build(canvas) {
    var st = K.stage(canvas, { fov: 30, fog: 0.1, rimDir: [4, 3, -3], key: 2.4, rim: 4.0, env: 0.6 });
    var S = st.scene;

    var phone = K.phone({ w: 0.72, h: 1.5, draw: drawScreen });
    phone.group.position.set(0.12, -0.12, 0.4);
    phone.group.rotation.set(-0.42, -0.28, -0.1);
    S.add(phone.group);
    var under = K.halo(C.frio, 2.6, { opacity: 0.16 }); // faint cool spill behind the phone: separates it from the night
    under.position.set(0.1, 0.25, -0.6); S.add(under);

    // the far server the question is about: a small rack, dim, deep in the fog
    var rack = K.rack({ n: 7, w: 0.8, h: 0.14, d: 0.7 });
    rack.group.position.set(1.5, 1.7, -10); rack.group.rotation.y = -0.6;
    S.add(rack.group);

    // the link: phone top -> nodes -> server
    var pts = [[0.2, 0.52, 0.25], [0.62, 1.05, -0.9], [-0.1, 1.6, -2.6], [0.75, 2.1, -5.2], [1.45, 2.45, -9.6]];
    var link = K.tube(pts, { r: 0.007, opacity: 0.6 });
    S.add(link.mesh);
    var nodes = pts.slice(1, 4).map(function (p) { var n = K.node(); n.group.position.set(p[0], p[1], p[2]); S.add(n.group); return n; });
    // side branches: other devices / other services, dimmer (the network is bigger than this one request)
    var R = K.rng(7);
    [[-1.4, 2.6, -3.2], [1.8, 1.4, -2.8], [-0.9, 3.4, -5.6], [2.2, 3.1, -5.0]].forEach(function (p, i) {
      var from = pts[1 + (i % 3)];
      var mid = [(from[0] + p[0]) / 2 + (R() - 0.5) * 0.4, (from[1] + p[1]) / 2 + 0.2, (from[2] + p[2]) / 2];
      S.add(K.tube([from, mid, p], { r: 0.004, opacity: 0.22 }).mesh);
      var n = K.node({ r: 0.03 }); n.group.position.set(p[0], p[1], p[2]); S.add(n.group);
    });

    var packets = [0, 1, 2].map(function () { var p = K.packet({ r: 0.035, halo: 9 }); S.add(p.group); return p; });

    var path = K.path([
      { t: 0, pos: [0.05, 0.55, 4.4], look: [0.2, 1.15, 0], fov: 30 },
      { t: MOVE_AT, pos: [0.05, 0.55, 4.4], look: [0.2, 1.15, 0], fov: 30, hold: true },
      { t: 2.2, pos: [0.35, 1.0, 2.9], look: [0.4, 1.7, -2.0], fov: 30 },
      { t: 3.6, pos: [0.7, 1.6, 1.4], look: [0.9, 2.3, -5.5], fov: 32 },
    ]);

    function render(t, o) {
      o = o || {};
      K.apply(st, o.pose || path.at(t));
      var w = o.w != null ? o.w : t;
      packets.forEach(function (p, i) {
        var ph = ((((w + 0.55 + i * PERIOD) % (3 * PERIOD)) + 3 * PERIOD) % (3 * PERIOD)) / (3 * PERIOD); // 0..1 along the link
        p.group.position.copy(link.curve.getPoint(ph));
        var fade = Math.min(1, ph / 0.06, (1 - ph) / 0.08);
        p.core.material.opacity = 1; p.halo.material.opacity = 0.9 * fade;
        p.group.scale.setScalar(0.35 + 0.65 * fade);
      });
      nodes.forEach(function (n) { n.ring.lookAt(st.camera.position); });
      st.draw();
    }
    // the screen is a canvas texture: redraw it once the creator's fonts are loaded (render() is then called again)
    var ready = document.fonts ? Promise.all([
      document.fonts.load("800 72px " + CINE.font("display")),
      document.fonts.load("500 44px " + CINE.font("body")),
      document.fonts.load("700 28px " + CINE.font("mono")),
    ]).then(function () { phone.redraw(); }) : Promise.resolve();
    return { st: st, path: path, render: render, ready: ready, phone: phone, MOVE_AT: MOVE_AT };
  }

  window.SHOT_HOOK = { build: build };
})();
