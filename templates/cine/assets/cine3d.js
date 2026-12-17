/* CINE3D: seekable three.js helpers for modo cine (docs/cine.md, TOMA `3d`). Global CINE3D.*.
   Needs window.THREE from assets/vendor/three-r184.min.js (vendored: no network at render), GSAP, and assets/cine.js
   (CINE.cssHex reads the palette). Load order in index.html: gsap, three, cine.js, cine3d.js.

   DETERMINISM (HyperFrames renders frames out of order, in several workers):
   - Every frame is drawn by render(t) from the scene-local time t alone. CINE3D.drive() wires render(t) to the scene's
     paused GSAP timeline through a proxy tween (same pattern as the HyperFrames registry's exploded-stack block), so the scene clock
     IS the composition clock. Never use requestAnimationFrame, THREE.Clock, Date or performance.now.
   - Randomness: CINE3D.rng(seed) (mulberry32). Never Math.random.
   - Async setup (fonts for canvas textures, PMREM) registers window.__hf.buildReady[key]; render() is called again when
     it resolves. The canvas uses preserveDrawingBuffer so the capture always reads the last drawn frame.
   - No shadow maps, no bloom, no post: contact shadows and glows are baked canvas textures. Cheap and identical per frame.

   PALETTE: CINE3D.COL is refreshed in place from the CSS variables (--cn-*) every time stage() runs, so 3D lights,
   fog, packets and glows follow the creator's look from series/estilo.yaml. Keep a reference to CINE3D.COL (not a
   copy) and read it after stage(). graphite is a neutral material colour, not a palette token.

   API (st = a stage object)
   CINE3D.stage(canvas, o)            renderer 1080x1920 (pixelRatio 1, ACES, sRGB), scene, perspective camera, dark studio
                                      environment and product-shot lights. o: {fov=30, fog=0.07 (exp2 density, 0=off),
                                      env=0.45 (environmentIntensity), exposure=1.05, key=2.4, rim=3.2, fill=0.55,
                                      rimDir=[3,2,-4] (where the frio rim comes from), clear=0 (alpha; 0 = transparent canvas
                                      so #bg shows through)}. Returns st = {T, renderer, scene, camera, W, H, lights, draw()}.
   CINE3D.path(keys)                  camera journey: keys [{t, pos:[x,y,z], look:[x,y,z], fov?, hold?}]. Positions and look
                                      targets are centripetal Catmull-Rom curves through the keys; time -> curve parameter is a
                                      monotone cubic, so the camera eases out of the first key, keeps moving through the middle
                                      keys (one continuous journey) and eases into the last. hold:true = the camera stops there.
                                      Returns {at(t) -> {pos, look, fov}}. Before the first key / after the last it holds.
   CINE3D.apply(st, pose)             put the camera at a pose from path.at(t) (or any {pos, look, fov}).
   CINE3D.lerpPose(a, b, k)           blend two poses (k 0..1): the CTA uses it to return to the frame-0 pose.
   CINE3D.drive(tl, st, dur, render, key, extra)  call render(t) for every seek of tl in [0, dur]; draws frame 0 now;
                                      registers __hf.buildReady[key] = Promise.all(extra promises) then redraws.
   CINE3D.project(st, v3)             world point -> [x, y] canvas px, rounded to whole px (labels / leader lines).
   CINE3D.rng(seed)                   seeded PRNG () -> [0, 1).
   CINE3D.ease.{inOut, out, in}(x)    clamped cubic eases for hand-driven 3D tweens; CINE3D.seg(t, a, b) = clamp((t-a)/(b-a)).

   Builders (all return plain objects with .group added to nothing: you add them to st.scene)
   CINE3D.mat.graphite(o) / .metal(hex, o) / .emissive(hex, intensity) / .basic(hex, o)
   CINE3D.rbox(w, h, d, r, mat)       rounded box mesh.
   CINE3D.server(o)                   1U/2U server slab: graphite body, perforated face, frio LED strip + glow, 2 status dots.
                                      o: {w=.8, h=.14, d=.7, led=COL.frio, lit=1}. Returns {group, led, glow, dots, setLit(k)}.
   CINE3D.rack(o)                     open cabinet with o.n=9 servers. Returns {group, units:[server], anchor(i) -> world
                                      Vector3 at the front-left of unit i (for callout leaders)}.
   CINE3D.phone(o)                    phone slab with an unlit screen drawn by o.draw(ctx, w, h) on a canvas texture.
                                      Returns {group, screen, ctx, tex, redraw()}. Call redraw() after fonts load.
   CINE3D.packet(o)                   glowing data packet: core sphere + additive halo. o: {r=.05, color, halo=.5}.
   CINE3D.node(o)                     network node (smaller packet with a ring).
   CINE3D.tube(points, o)             thin glowing link along a Catmull-Rom through points. Returns {mesh, curve, reveal(k)}:
                                      reveal draws the link on from its start (k 0..1). Packets ride curve.getPoint(k).
   CINE3D.glassPanel(w, h, o)         rounded glass panel: 8 % white fill + 2 px-feel frio edge ring (emissive). o: {r, edge}.
   CINE3D.floor(o)                    big floor disc: superficie light pool under the subject fading to noche. o: {size=24, y=0}.
   CINE3D.shadow(w, d, o)             soft contact shadow (noche at o.opacity=.6) to put under any object.
   CINE3D.halo(hex, size, o)          additive radial glow sprite (keep it on the brightest points only).
*/
(function () {
  "use strict";
  var T = window.THREE;
  if (!T) throw new Error("CINE3D: load assets/vendor/three-r184.min.js before cine3d.js");
  var W = 1080, H = 1920;
  if (!window.CINE) throw new Error("CINE3D: load assets/cine.js before cine3d.js");
  var COL = { graphite: "#1A222E" };
  /* Mutates COL in place (shot builders hold a reference). Fallbacks = the `noche` preset. */
  function readPalette() {
    var C = window.CINE.C, h = window.CINE.cssHex;
    COL.noche = h("--cn-noche", C.noche);
    COL.fondo = h("--cn-fondo", C.fondo);
    COL.superficie = h("--cn-superficie", C.superficie);
    COL.texto = h("--cn-texto", C.texto);
    COL.suave = h("--cn-suave", C.suave);
    COL.frio = h("--cn-frio", C.frio);
    COL.calido = h("--cn-calido", C.calido);
    COL.ok = h("--cn-ok", C.ok);
  }
  readPalette();

  function clamp01(x) { return x < 0 ? 0 : x > 1 ? 1 : x; }
  var ease = {
    inOut: function (x) { x = clamp01(x); return x < 0.5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2; },
    out: function (x) { x = clamp01(x); return 1 - Math.pow(1 - x, 3); },
    in: function (x) { x = clamp01(x); return x * x * x; },
  };
  function seg(t, a, b) { return clamp01((t - a) / (b - a)); }
  function v3(a) { return new T.Vector3(a[0], a[1], a[2]); }

  function canvasTex(w, h, draw) {
    var c = document.createElement("canvas");
    c.width = w; c.height = h;
    var ctx = c.getContext("2d");
    draw(ctx, w, h);
    var tex = new T.CanvasTexture(c);
    tex.colorSpace = T.SRGBColorSpace;
    tex.anisotropy = 4;
    return { canvas: c, ctx: ctx, tex: tex };
  }
  function radial(ctx, w, h, stops) {
    var g = ctx.createRadialGradient(w / 2, h / 2, 0, w / 2, h / 2, Math.min(w, h) / 2);
    stops.forEach(function (s) { g.addColorStop(s[0], s[1]); });
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, w, h);
  }
  function rgba(hex, a) {
    var n = parseInt(hex.slice(1), 16);
    return "rgba(" + (n >> 16) + "," + ((n >> 8) & 255) + "," + (n & 255) + "," + a + ")";
  }
  /* a + (b - a) * k per channel, as #rrggbb: intermediate tones derived from the palette instead of fixed hexes */
  function mixHex(a, b, k) {
    var x = parseInt(a.slice(1), 16), y = parseInt(b.slice(1), 16);
    function ch(sh) { var p = (x >> sh) & 255, q2 = (y >> sh) & 255; return Math.round(p + (q2 - p) * k); }
    return "#" + ((1 << 24) | (ch(16) << 16) | (ch(8) << 8) | ch(0)).toString(16).slice(1);
  }

  /* Dark studio environment: a near-black box with three soft strips (cool key softbox, frio rim strip, dim fill).
     Reflections on graphite/metal come from here; turn nothing per frame (the camera moves, highlights sweep). */
  function studioEnv(renderer) {
    var s = new T.Scene();
    var box = new T.Mesh(new T.BoxGeometry(20, 12, 20), new T.MeshBasicMaterial({ color: "#05080F", side: T.BackSide }));
    s.add(box);
    function strip(w, h, hex, k, pos, look) {
      var m = new T.Mesh(new T.PlaneGeometry(w, h), new T.MeshBasicMaterial({ color: new T.Color(hex).multiplyScalar(k), side: T.DoubleSide }));
      m.position.set(pos[0], pos[1], pos[2]);
      m.lookAt(look[0], look[1], look[2]);
      s.add(m);
    }
    strip(6, 2.2, "#DCE8FF", 3.2, [-3, 5.5, 4], [0, 0, 0]);   // key softbox, front-left above
    strip(1.2, 8, COL.frio, 4.0, [7, 2, -6], [0, 1, 0]);      // frio rim strip, back-right
    strip(1.0, 6, "#3A5A8C", 1.2, [-8, 2, -2], [0, 1, 0]);    // dim cool fill, left
    var pm = new T.PMREMGenerator(renderer);
    var rt = pm.fromScene(s, 0.04);
    pm.dispose();
    return rt.texture;
  }

  var CINE3D = {
    T: T, W: W, H: H, COL: COL, ease: ease, seg: seg, mixHex: mixHex,

    rng: function (seed) {
      var a = seed >>> 0;
      return function () {
        a = (a + 0x6d2b79f5) >>> 0;
        var t = a;
        t = Math.imul(t ^ (t >>> 15), t | 1);
        t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
        return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
      };
    },

    stage: function (canvas, o) {
      o = o || {};
      readPalette();
      var renderer = new T.WebGLRenderer({ canvas: canvas, antialias: true, alpha: true, preserveDrawingBuffer: true, powerPreference: "high-performance" });
      renderer.setPixelRatio(1);
      renderer.setSize(W, H, false);
      renderer.outputColorSpace = T.SRGBColorSpace;
      renderer.toneMapping = T.ACESFilmicToneMapping;
      renderer.toneMappingExposure = o.exposure != null ? o.exposure : 1.05;
      renderer.setClearColor(COL.noche, o.clear != null ? o.clear : 0);
      var scene = new T.Scene();
      scene.environment = studioEnv(renderer);
      scene.environmentIntensity = o.env != null ? o.env : 0.45;
      if (o.fog !== 0) scene.fog = new T.FogExp2(COL.fondo, o.fog != null ? o.fog : 0.07);
      var camera = new T.PerspectiveCamera(o.fov || 30, W / H, 0.05, 200);
      var key = new T.DirectionalLight("#EAF2FF", o.key != null ? o.key : 2.4);
      key.position.set(-3, 4.5, 4);
      var rd = o.rimDir || [3, 2, -4];
      var rim = new T.DirectionalLight(COL.frio, o.rim != null ? o.rim : 3.2);
      rim.position.set(rd[0], rd[1], rd[2]);
      var fill = new T.HemisphereLight("#2A3E5E", "#04060B", o.fill != null ? o.fill : 0.55);
      scene.add(key, rim, fill);
      var st = { T: T, renderer: renderer, scene: scene, camera: camera, W: W, H: H, lights: { key: key, rim: rim, fill: fill } };
      st.draw = function () { renderer.render(scene, camera); };
      return st;
    },

    path: function (keys) {
      var n = keys.length;
      var P = new T.CatmullRomCurve3(keys.map(function (k) { return v3(k.pos); }), false, "centripetal");
      var L = new T.CatmullRomCurve3(keys.map(function (k) { return v3(k.look); }), false, "centripetal");
      var ts = keys.map(function (k) { return k.t; });
      // monotone cubic (Fritsch-Carlson) for time -> key index; zero slope at the ends and at hold keys
      var d = [];
      for (var i = 0; i < n - 1; i++) d.push(1 / (ts[i + 1] - ts[i]));
      var m = keys.map(function (k, i) {
        if (i === 0 || i === n - 1 || k.hold) return 0;
        var s = 2 / (ts[i + 1] - ts[i - 1]);
        return Math.min(s, 3 * d[i - 1], 3 * d[i]);
      });
      function u(t) {
        if (n === 1 || t <= ts[0]) return 0;
        if (t >= ts[n - 1]) return n - 1;
        var i = 0;
        while (t > ts[i + 1]) i++;
        var h = ts[i + 1] - ts[i], s = (t - ts[i]) / h, s2 = s * s, s3 = s2 * s;
        return (2 * s3 - 3 * s2 + 1) * i + (s3 - 2 * s2 + s) * h * m[i] + (-2 * s3 + 3 * s2) * (i + 1) + (s3 - s2) * h * m[i + 1];
      }
      return {
        keys: keys,
        at: function (t) {
          var k = u(t), r = n > 1 ? k / (n - 1) : 0;
          var i = Math.min(n - 2, Math.floor(k)), f = k - i;
          var fa = keys[Math.max(0, i)].fov, fb = keys[Math.min(n - 1, i + 1)].fov;
          return { pos: n > 1 ? P.getPoint(r) : v3(keys[0].pos), look: n > 1 ? L.getPoint(r) : v3(keys[0].look),
            fov: fa != null && fb != null ? fa + (fb - fa) * f : fa };
        },
      };
    },

    apply: function (st, pose) {
      st.camera.position.copy(pose.pos);
      if (pose.fov && pose.fov !== st.camera.fov) { st.camera.fov = pose.fov; st.camera.updateProjectionMatrix(); }
      st.camera.lookAt(pose.look);
      st.camera.updateMatrixWorld();
    },

    lerpPose: function (a, b, k) {
      return { pos: a.pos.clone().lerp(b.pos, k), look: a.look.clone().lerp(b.look, k),
        fov: a.fov != null && b.fov != null ? a.fov + (b.fov - a.fov) * k : a.fov || b.fov };
    },

    drive: function (tl, st, dur, render, key, extra) {
      var clock = { t: 0 };
      tl.fromTo(clock, { t: 0 }, { t: dur, duration: dur, ease: "none", onUpdate: function () { render(clock.t); } }, 0);
      render(0);
      window.__hf = window.__hf || {};
      window.__hf.buildReady = window.__hf.buildReady || {};
      window.__hf.buildReady[key] = Promise.all(extra || []).then(function () { render(clock.t); });
      return clock;
    },

    project: function (st, v) {
      var p = v.clone().project(st.camera);
      return [Math.round((p.x * 0.5 + 0.5) * W), Math.round((-p.y * 0.5 + 0.5) * H)];
    },

    /* ---------- materials ---------- */
    mat: {
      graphite: function (o) {
        o = o || {};
        return new T.MeshStandardMaterial({ color: o.color || COL.graphite, metalness: o.metal != null ? o.metal : 0.55, roughness: o.rough != null ? o.rough : 0.48 });
      },
      metal: function (hex, o) {
        o = o || {};
        return new T.MeshStandardMaterial({ color: hex, metalness: 0.85, roughness: o.rough != null ? o.rough : 0.45 });
      },
      emissive: function (hex, k) {
        return new T.MeshStandardMaterial({ color: "#000000", emissive: hex, emissiveIntensity: k != null ? k : 2.2, roughness: 0.4 });
      },
      basic: function (hex, o) {
        o = o || {};
        return new T.MeshBasicMaterial({ color: hex, transparent: o.opacity != null, opacity: o.opacity != null ? o.opacity : 1,
          toneMapped: false, depthWrite: o.depthWrite != null ? o.depthWrite : true, fog: o.fog != null ? o.fog : true });
      },
    },

    rbox: function (w, h, d, r, mat) {
      return new T.Mesh(new T.RoundedBoxGeometry(w, h, d, 3, r), mat);
    },

    halo: function (hex, size, o) {
      o = o || {};
      var tx = canvasTex(128, 128, function (ctx, w, h) {
        radial(ctx, w, h, [[0, rgba(hex, 0.9)], [0.25, rgba(hex, 0.35)], [0.6, rgba(hex, 0.08)], [1, rgba(hex, 0)]]);
      });
      var sp = new T.Sprite(new T.SpriteMaterial({ map: tx.tex, transparent: true, depthWrite: false, blending: T.AdditiveBlending,
        opacity: o.opacity != null ? o.opacity : 0.8, toneMapped: false, fog: true }));
      sp.scale.set(size, size * (o.aspect || 1), 1);
      return sp;
    },

    glowStrip: function (w, h, hex, k) {
      var tx = canvasTex(256, 64, function (ctx, cw, ch) {
        var g = ctx.createLinearGradient(0, 0, 0, ch);
        g.addColorStop(0, rgba(hex, 0)); g.addColorStop(0.5, rgba(hex, 0.75)); g.addColorStop(1, rgba(hex, 0));
        ctx.fillStyle = g; ctx.fillRect(0, 0, cw, ch);
        var m = ctx.createLinearGradient(0, 0, cw, 0);
        m.addColorStop(0, "rgba(0,0,0,1)"); m.addColorStop(0.12, "rgba(0,0,0,0)"); m.addColorStop(0.88, "rgba(0,0,0,0)"); m.addColorStop(1, "rgba(0,0,0,1)");
        ctx.globalCompositeOperation = "destination-out"; ctx.fillStyle = m; ctx.fillRect(0, 0, cw, ch);
      });
      return new T.Mesh(new T.PlaneGeometry(w, h), new T.MeshBasicMaterial({ map: tx.tex, transparent: true, depthWrite: false,
        blending: T.AdditiveBlending, opacity: k != null ? k : 0.7, toneMapped: false }));
    },

    shadow: function (w, d, o) {
      o = o || {};
      var tx = canvasTex(256, 256, function (ctx, cw, ch) {
        radial(ctx, cw, ch, [[0, rgba(COL.noche, 1)], [0.45, rgba(COL.noche, 0.7)], [1, rgba(COL.noche, 0)]]);
      });
      var m = new T.Mesh(new T.PlaneGeometry(w, d), new T.MeshBasicMaterial({ map: tx.tex, transparent: true, depthWrite: false,
        opacity: o.opacity != null ? o.opacity : 0.6, toneMapped: false }));
      m.rotation.x = -Math.PI / 2;
      m.position.y = (o.y || 0) + 0.003;
      return m;
    },

    floor: function (o) {
      o = o || {};
      var size = o.size || 24;
      var tx = canvasTex(1024, 1024, function (ctx, cw, ch) {
        radial(ctx, cw, ch, [[0, COL.superficie], [0.18, mixHex(COL.superficie, COL.fondo, 0.5)], [0.45, COL.fondo], [1, COL.noche]]);
      });
      var m = new T.Mesh(new T.CircleGeometry(size / 2, 96), new T.MeshStandardMaterial({ map: tx.tex, roughness: 0.32, metalness: 0.4,
        envMapIntensity: 0.6 }));
      m.rotation.x = -Math.PI / 2;
      m.position.y = o.y || 0;
      return m;
    },

    server: function (o) {
      o = o || {};
      var w = o.w || 0.8, h = o.h || 0.14, d = o.d || 0.7, led = o.led || COL.frio;
      var g = new T.Group();
      var body = CINE3D.rbox(w, h, d, Math.min(0.018, h / 5), CINE3D.mat.graphite({ color: "#202A38" }));
      g.add(body);
      // perforated face: deterministic dot grid + a darker drive-bay block on the right
      var tx = canvasTex(512, Math.round(512 * h / w), function (ctx, cw, ch) {
        ctx.fillStyle = "#1B2431"; ctx.fillRect(0, 0, cw, ch);
        ctx.fillStyle = "#0A0F17";
        var s = Math.max(6, Math.round(ch / 7));
        for (var y = s; y < ch - s / 2; y += s) for (var x = Math.round(cw * 0.42); x < cw * 0.97; x += s) {
          ctx.beginPath(); ctx.arc(x, y, s * 0.28, 0, Math.PI * 2); ctx.fill();
        }
        ctx.fillStyle = "#121923"; ctx.fillRect(cw * 0.04, ch * 0.62, cw * 0.32, ch * 0.22);
        ctx.strokeStyle = "#3A475A"; ctx.lineWidth = 2; ctx.strokeRect(1, 1, cw - 2, ch - 2);
      });
      var face = new T.Mesh(new T.PlaneGeometry(w * 0.97, h * 0.82), new T.MeshStandardMaterial({ map: tx.tex, roughness: 0.55, metalness: 0.5 }));
      face.position.z = d / 2 + 0.002;
      g.add(face);
      var ledMat = CINE3D.mat.emissive(led, 2.4);
      var strip = new T.Mesh(new T.BoxGeometry(w * 0.32, Math.max(0.008, h * 0.09), 0.006), ledMat);
      strip.position.set(-w * 0.29, h * 0.14, d / 2 + 0.006);
      g.add(strip);
      var glow = CINE3D.glowStrip(w * 0.46, h * 0.9, led, 0.55);
      glow.position.set(-w * 0.29, h * 0.14, d / 2 + 0.012);
      g.add(glow);
      var dots = [COL.ok, led].map(function (c, i) {
        var m = new T.Mesh(new T.SphereGeometry(Math.max(0.006, h * 0.055), 12, 8), CINE3D.mat.emissive(c, 2.6));
        m.position.set(w * 0.4 - i * w * 0.045, -h * 0.2, d / 2 + 0.006);
        g.add(m);
        return m;
      });
      var s = { group: g, body: body, face: face, led: strip, glow: glow, dots: dots, w: w, h: h, d: d };
      s.setLit = function (k) { ledMat.emissiveIntensity = 0.3 + 2.1 * k; glow.material.opacity = 0.55 * k; };
      return s;
    },

    rack: function (o) {
      o = o || {};
      var n = o.n || 9, uw = o.w || 0.8, uh = o.h || 0.14, ud = o.d || 0.7, gap = o.gap != null ? o.gap : 0.035;
      var g = new T.Group();
      var innerH = n * uh + (n - 1) * gap;
      var fw = uw + 0.16, fh = innerH + 0.26, fd = ud + 0.12;
      var frame = CINE3D.mat.graphite({ color: o.frame || "#263346", rough: 0.36 });
      var t = 0.06;
      [[-fw / 2 + t / 2, fh / 2, t, fh], [fw / 2 - t / 2, fh / 2, t, fh]].forEach(function (p) {
        var m = CINE3D.rbox(p[2], p[3], fd, 0.02, frame); m.position.set(p[0], p[1], 0); g.add(m);
      });
      [[fh - t / 2], [t / 2]].forEach(function (p) {
        var m = CINE3D.rbox(fw, t, fd, 0.02, frame); m.position.set(0, p[0], 0); g.add(m);
      });
      var back = new T.Mesh(new T.PlaneGeometry(fw - 2 * t, fh - 2 * t), new T.MeshStandardMaterial({ color: "#070B12", roughness: 0.9 }));
      back.position.set(0, fh / 2, -fd / 2 + 0.01); g.add(back);
      // thin frio edge on the frame's front pillars: reads as "lit machine" from far away
      [-1, 1].forEach(function (sx) {
        var e = new T.Mesh(new T.BoxGeometry(0.008, fh * 0.92, 0.004), CINE3D.mat.emissive(COL.frio, 0.9));
        e.position.set(sx * (fw / 2 - t - 0.004), fh / 2, fd / 2 + 0.004); g.add(e);
      });
      var units = [];
      for (var i = 0; i < n; i++) {
        var u = CINE3D.server({ w: uw, h: uh, d: ud, led: o.led });
        u.group.position.set(0, 0.13 + uh / 2 + (n - 1 - i) * (uh + gap), 0);
        g.add(u.group);
        units.push(u);
      }
      return {
        group: g, units: units, height: fh, width: fw, depth: fd,
        anchor: function (i, fx) {
          var u = units[i];
          var p = new T.Vector3(-uw / 2 + uw * (fx != null ? fx : 0.1), 0, ud / 2 + 0.01);
          return u.group.localToWorld(p);
        },
      };
    },

    phone: function (o) {
      o = o || {};
      var w = o.w || 0.72, h = o.h || 1.5, d = o.d || 0.075;
      var g = new T.Group();
      var body = CINE3D.rbox(w, h, d, 0.09, CINE3D.mat.metal(o.body || "#5A6A80", { rough: 0.32 }));
      g.add(body);
      var bezel = CINE3D.rbox(w - 0.02, h - 0.02, 0.004, 0.08, new T.MeshStandardMaterial({ color: "#05070B", roughness: 0.15, metalness: 0.2 }));
      bezel.position.z = d / 2;
      g.add(bezel);
      var px = o.px || 720;
      var bz = o.bezel != null ? o.bezel : 0.032;
      var cw = px, ch = Math.round(px * (h - bz) / (w - bz));
      var draw = o.draw || function (ctx, W2, H2) { ctx.fillStyle = "#0B1220"; ctx.fillRect(0, 0, W2, H2); };
      var tx = canvasTex(cw, ch, draw);
      // rounded screen: ShapeGeometry with UVs mapped to the canvas
      var sw = w - bz, sh = h - bz, r = 0.075;
      var shape = new T.Shape();
      shape.moveTo(-sw / 2 + r, -sh / 2); shape.lineTo(sw / 2 - r, -sh / 2); shape.quadraticCurveTo(sw / 2, -sh / 2, sw / 2, -sh / 2 + r);
      shape.lineTo(sw / 2, sh / 2 - r); shape.quadraticCurveTo(sw / 2, sh / 2, sw / 2 - r, sh / 2);
      shape.lineTo(-sw / 2 + r, sh / 2); shape.quadraticCurveTo(-sw / 2, sh / 2, -sw / 2, sh / 2 - r);
      shape.lineTo(-sw / 2, -sh / 2 + r); shape.quadraticCurveTo(-sw / 2, -sh / 2, -sw / 2 + r, -sh / 2);
      var geo = new T.ShapeGeometry(shape, 8);
      var pos = geo.attributes.position, uv = geo.attributes.uv;
      for (var i = 0; i < pos.count; i++) uv.setXY(i, (pos.getX(i) + sw / 2) / sw, (pos.getY(i) + sh / 2) / sh);
      var screen = new T.Mesh(geo, new T.MeshBasicMaterial({ map: tx.tex, toneMapped: false }));
      screen.position.z = d / 2 + 0.004;
      g.add(screen);
      var ph = { group: g, screen: screen, ctx: tx.ctx, tex: tx.tex, cw: cw, ch: ch, w: w, h: h, d: d };
      ph.redraw = function () { draw(tx.ctx, cw, ch); tx.tex.needsUpdate = true; };
      return ph;
    },

    packet: function (o) {
      o = o || {};
      var c = o.color || COL.frio, r = o.r || 0.05;
      var g = new T.Group();
      var core = new T.Mesh(new T.SphereGeometry(r, 20, 14), CINE3D.mat.basic(mixHex(c, "#FFFFFF", 0.85)));
      var h = CINE3D.halo(c, r * (o.halo || 10), { opacity: 0.9 });
      g.add(h, core);
      return { group: g, core: core, halo: h };
    },

    node: function (o) {
      o = o || {};
      var c = o.color || COL.frio, r = o.r || 0.045;
      var g = new T.Group();
      var core = new T.Mesh(new T.SphereGeometry(r, 18, 12), CINE3D.mat.emissive(c, 1.6));
      var ring = new T.Mesh(new T.RingGeometry(r * 1.9, r * 2.2, 40), CINE3D.mat.basic(c, { opacity: 0.55, depthWrite: false }));
      ring.material.side = T.DoubleSide;
      var h = CINE3D.halo(c, r * 9, { opacity: 0.5 });
      g.add(h, core, ring);
      return { group: g, core: core, ring: ring, halo: h };
    },

    tube: function (points, o) {
      o = o || {};
      var curve = new T.CatmullRomCurve3(points.map(v3), false, "centripetal");
      var segs = o.segs || 96, radial = 6;
      var geo = new T.TubeGeometry(curve, segs, o.r || 0.006, radial, false);
      var mesh = new T.Mesh(geo, CINE3D.mat.basic(o.color || COL.frio, { opacity: o.opacity != null ? o.opacity : 0.55, depthWrite: false }));
      var total = geo.index.count;
      return {
        mesh: mesh, curve: curve,
        reveal: function (k) {
          var n = Math.round(clamp01(k) * segs) * radial * 6;
          geo.setDrawRange(0, Math.min(total, n));
          mesh.visible = n > 0;
        },
      };
    },

    glassPanel: function (w, h, o) {
      o = o || {};
      var r = o.r != null ? o.r : 0.06, e = o.edge || 0.012;
      function rr(sw, sh, rad) {
        var s = new T.Shape();
        s.moveTo(-sw / 2 + rad, -sh / 2); s.lineTo(sw / 2 - rad, -sh / 2); s.quadraticCurveTo(sw / 2, -sh / 2, sw / 2, -sh / 2 + rad);
        s.lineTo(sw / 2, sh / 2 - rad); s.quadraticCurveTo(sw / 2, sh / 2, sw / 2 - rad, sh / 2);
        s.lineTo(-sw / 2 + rad, sh / 2); s.quadraticCurveTo(-sw / 2, sh / 2, -sw / 2, sh / 2 - rad);
        s.lineTo(-sw / 2, -sh / 2 + rad); s.quadraticCurveTo(-sw / 2, -sh / 2, -sw / 2 + rad, -sh / 2);
        return s;
      }
      var g = new T.Group();
      var fill = new T.Mesh(new T.ShapeGeometry(rr(w, h, r), 8), new T.MeshBasicMaterial({ color: "#FFFFFF", transparent: true,
        opacity: o.fill != null ? o.fill : 0.08, depthWrite: false, side: T.DoubleSide, toneMapped: false }));
      var ring = rr(w, h, r);
      ring.holes.push(rr(w - 2 * e, h - 2 * e, Math.max(0.001, r - e)));
      var edge = new T.Mesh(new T.ShapeGeometry(ring, 8), CINE3D.mat.basic(o.color || COL.frio, { opacity: 0.95, depthWrite: false }));
      edge.material.side = T.DoubleSide;
      g.add(fill, edge);
      return { group: g, fill: fill, edge: edge };
    },
  };
  window.CINE3D = CINE3D;
})();
