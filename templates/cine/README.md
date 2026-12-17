# `templates/cine/`: la plantilla del modo cine (vertical 9:16, 30 fps)

Este es el "cascarón" que copia cada episodio con `modo: cine` (en `series/estilo.yaml` o en el front matter del guion).
Las reglas de diseño completas están en `docs/cine.md`; las del gancho y la historia, en `docs/ganchos.md`.
Esta carpeta es del motor: recibe arreglos con cada `/actualizar`. No la edites para un episodio; edita la copia en `videos/EP/`.

Línea de tiempo de demostración (`index.html`): gancho 0–3.6 · callout 3.6–7.4 · glass_stat 7.4–11.4 · cta 11.4–17.4 · subtítulos 0–17.4.

## Qué copia `/make-video` (paso 0)
Después de `HF init videos/EP --skip-skills`:

| De `templates/cine/` | A `videos/EP/` | Notas |
|---|---|---|
| `index.html` `<head>` completo | `index.html` | El primer bloque de estilos tiene los tokens base (con valores de respaldo); luego vienen la escala tipográfica `--v-*`, las clases compartidas (`.cn-hook-*`, `.cn-callout`, `.cn-stats`, `.cn-glass`, `.cn-scrim-*`, `.cn-guia`, `.cn-rim-*`, `.cn-cshadow`, `.cn-broll`) y la guía de depuración |
| `index.html`: el cascarón `#root` | `index.html` | `#bg`, `#cn-vig`, `#cn-grain`, el host de subtítulos (z 50) y `#cn-guide`, con `data-fps="30"`. Después va un host por escena en la pista 1 |
| `compositions/hook.html` | `compositions/s01.html` | Receta del gancho |
| `compositions/callout.html`, `glass_stat.html` | Una por escena, según haga falta | Son recetas. Si conviven dos copias, renombra los prefijos de id (`co-`, `gs-`) |
| `compositions/cta.html` | Última escena | Mantén el mismo diseño en todos los episodios |

Los assets **no se copian a mano**. Los copia `python -m tools.estilo apply --project videos/EP --modo cine`, que además inyecta tu look (paleta, fuentes, fondo y subtítulos) al final del primer bloque de estilos de `index.html`:
- `assets/cine.js` y `assets/cine3d.js`: los helpers 2D (`CINE.*`) y 3D (`CINE3D.*`). Se reemplazan en cada apply para que recibas los arreglos.
- `assets/vendor/three-r184.min.js`: three.js r184 + `RoundedBoxGeometry` + `RoomEnvironment` en un solo IIFE (`window.THREE`). Es un archivo local, así que el render nunca necesita red para el 3D.
- `assets/shot_hook.js`: el mundo 3D del gancho. Se copia **solo si el episodio no tiene uno**, así que tu versión del episodio nunca se pisa.

## Por episodio: edita solo datos (y el mundo 3D)
- **Gancho** (`hook.html` + `shot_hook.js`):
  - El título: 6 palabras o menos, con la palabra clave en `<span class="cn-calido">`.
  - El texto del teléfono, en `HOOK_SCREEN` (arriba de `shot_hook.js`).
  - El mundo, dentro de `build()`.
  - Las llaves de cámara, en `path`. Las llaves 0 y `MOVE_AT` deben ser idénticas y llevar `hold: true`, para que la portada quede quieta hasta los 0.4 s.
  - Frame 0 = portada: todo va con `tl.set` en 0, sin `CINE.enter`.
- **Callout**:
  - `CALLOUT`: eyebrow `0N / SECCIÓN`, título y subtítulo de 5 palabras o menos.
  - `T`: los tiempos de cada momento.
  - `UNIT`: la parte a la que apunta la línea guía.
  - El mundo y la ruta de cámara.
- **Glass/stat**:
  - `STATS`: 3 o menos (label, `{to, from, dec, pre, suf}`, unidad).
  - `BOXES`.
  - `T.stats`: el segundo exacto en que la voz dice cada número (segundos de la escena).
- **CTA**: el objeto `CTA` (`pestana`, `etiqueta`, `pregunta` de 8 palabras o menos, `handle`, `boton` y los tiempos `t`).
  - `/make-video` llena `handle` con `cta_pantalla` de `series/serie.yaml` (`oferta`). La voz dice `cta_hablado` y nunca el @.
  - Pega en `#cta-hook-title` el **mismo** título de `hook.html`.
  - Si `shot_hook.js` es el mundo del gancho del episodio, el loop no necesita nada más.
- En cada host de escena, `data-duration` = el espacio de la voz, y la constante `DUR` de la escena = el mismo número.

## API de los helpers
### `CINE` (assets/cine.js, 2D sobre GSAP; `F` = 1 frame a 30 fps)
| Llamada | Qué hace |
|---|---|
| `CINE.enter(tl, sel, o)` | Frame 0 de una escena: visible, se asienta desde escala 1.03 (9 F, expo.out). Seguro en los cortes |
| `CINE.exit(tl, sel, dur, o)` | Últimos 5 F: sigue empujando hasta 1.04, con opacidad mínima .85. Seguro en los cortes |
| `CINE.whip(tl, out, inn, t, o)` | Barrido con blur de 6 F o menos (3 F de salida + 3 F de entrada). Entre escenas: la saliente usa `whip(tl,"#stage",null,DUR-3*F)` y la entrante `whip(tl,null,"#stage",0)`. `o: {dir, dist=220, blur=22}` |
| `CINE.callout(tl, sel, t, o)` | El eyebrow aparece en barrido (0–4 F), el título (2–8 F), el subtítulo (3–8 F), la línea se dibuja (2–8 F) y el punto aparece. `o.leader` y `o.dot` si viven fuera de la caja; `o.out` = cuándo sale (5 F) |
| `CINE.stat(tl, sel, values, times, o)` | 3 contadores o menos. Cada columna aterriza 2 F antes de su palabra y el número rueda 0.5 s (power3.out) |
| `CINE.count(tl, el, v, t, d)` | Un número rodando (también sirve para el número de remate). Respeta `dec` para decimales |
| `CINE.glass(tl, sel, t, o)` | Aparición de caja de vidrio: escala `o.from=.9` → 1 con back.out, brillo de borde `--cn-glow` 0 → 1, y `.cn-sheen` cruza una vez. `o.stagger` |
| `CINE.scrim(tl, sel, t, o)` | Fundido del velo oscuro (`o.to`, `o.d`; `o.d=0` = set) |
| `CINE.push(tl, sel, t, dur, scale, o)` | Empuje lento de cámara sobre una capa 2D (1.08 como máximo, sine.inOut) |
| `CINE.punch(tl, sel, t, o)` | Golpe de aterrizaje del 4 % (2 F arriba, 6 F de vuelta). Nunca sobre el elemento al que le haces `push` |
| `CINE.draw(tl, sel, t, d)` | Dibuja un trazo SVG (`pathLength="1"`) |
| `CINE.C`, `CINE.font(kind)`, `CINE.cssVar`, `CINE.cssHex` | Paleta `--cn-*` y familias tipográficas leídas de tus variables CSS. Úsalas solo para dibujar en canvas; en HTML/SVG usa `var(--cn-*)` |

### `CINE3D` (assets/cine3d.js, three.js)
- **Funciones base:**
  - `stage(canvas, o)`: 1080×1920, ACES, entorno de estudio oscuro (PMREM con 3 franjas), luz principal + contraluz `frio` + hemisférica, y niebla exponencial. `o.rimDir` = el lado del que viene el contraluz. En cada `stage()`, `CINE3D.COL` se relee de tus variables `--cn-*`.
  - `path(keys)`: recorrido de cámara Catmull-Rom con mapeo de tiempo monótono (continuo por las llaves del medio; `hold:true` se detiene).
  - `apply(st, pose)` · `lerpPose(a, b, k)` · `drive(tl, st, dur, render, key, extraPromises)`.
  - `project(st, v3)`: píxeles enteros, para líneas guía y etiquetas.
  - Utilidades: `rng(seed)` · `ease.{inOut,out,in}` · `seg(t,a,b)` · `mixHex(a,b,k)`.
- **Constructores:**
  - Materiales: `mat.{graphite,metal,emissive,basic}` · `rbox`.
  - `server`: frente perforado, LED `frio` + brillo, puntos de estado, `setLit(k)`.
  - `rack`: gabinete abierto, `units[]`, `anchor(i, fx)`.
  - `phone`: pantalla redondeada dibujada desde un canvas 2D con `draw(ctx,w,h)`; llama `redraw()` cuando carguen las fuentes.
  - Red: `packet` · `node` · `tube` (enlace con `reveal(k)` y `curve` para los paquetes).
  - Ambiente: `glassPanel` · `floor` (charco de luz) · `shadow` (sombra de contacto) · `halo` · `glowStrip`.

## Cómo se conecta una escena 3D (`callout.html` es la referencia)
```html
<canvas id="sNN-gl" class="cn-gl" width="1080" height="1920"></canvas>   <!-- dentro del stage .clip de la escena -->
```
```js
const st = CINE3D.stage(q("#sNN-gl"), { fov: 28, rimDir: [4, 3, -2.5] });
/* construir: st.scene.add(...) */
const path = CINE3D.path([{ t: 0, pos: [...], look: [...] }, { t: DUR, pos: [...], look: [...] }]);
function render(t) { CINE3D.apply(st, path.at(t)); /* mueve objetos solo a partir de t */ st.draw(); }
const tl = gsap.timeline({ paused: true });
CINE3D.drive(tl, st, DUR, render, "sNN");          // tween proxy: el reloj de la escena ES el reloj de la composición
```

## Reglas de determinismo (HyperFrames renderiza frames fuera de orden, en varios workers)
- Cada frame 3D es una función pura del tiempo de la escena: un tween proxy de GSAP llama a `render(t)`.
- Aleatoriedad solo con `CINE3D.rng(seed)`. Nunca uses `Math.random`, `requestAnimationFrame`, `THREE.Clock`, `Date` ni `performance.now`.
- El canvas usa `preserveDrawingBuffer`. Lo asíncrono (fuentes para texturas de canvas) va detrás de `window.__hf.buildReady[key]`.
- Sin shadow maps, bloom ni post-proceso: los brillos y las sombras de contacto son texturas de canvas horneadas.
- Nada de `repeat:-1` ni de loops de respiración o flotación. El grano es estático.

## Reglas de diseño del modo cine (resumen de `docs/cine.md`)
- **Frío = tecnología, cálido = personas y el punto.**
  - `--cn-frio` (tu `acento_2`) va en bordes de vidrio, paquetes, contadores y eyebrows.
  - `--cn-calido` (tu `acento`) es **un solo elemento cálido por frame** además de la palabra del subtítulo. Por ejemplo: la palabra clave del gancho, la caja "tú" o el botón del CTA.
  - "La respuesta" se resalta con `.cn-frio`, o con `--accent-2` en tamaño de remate.
- **Banda segura:** el contenido legible va en x 120–888, y 288–1248. Los subtítulos ocupan y ~1150–1220. El 3D y el video llenan todo el cuadro. Nada legible por debajo de 30 px, y unas 8 palabras en pantalla como máximo (sin contar subtítulos).
- **Callouts numerados:** eyebrow mono `0N / SECCIÓN`, título, subtítulo `suave` de 5 palabras o menos y una línea guía fina hasta la parte. Entran en 8 F y salen en 5.
- **Contadores que se llenan:** 3 columnas como máximo, cada valor rueda sobre su palabra hablada.
- **Vidrio:** cajas redondeadas que se apilan y se multiplican para mostrar "muchos dentro de uno". Es el único lugar donde se permite brillo (12 px o menos).
- **Un cambio visual cada 1–2 s:** algo nuevo llega sobre una palabra hablada y, cuando aterriza, se queda quieto. La cámara puede seguir derivando lento.
- **Un solo recorrido continuo:** prefiere los movimientos de cámara a los cortes. Si hace falta cortar, usa un *match cut*: la forma saliente cae donde empieza la entrante.
- **Transiciones, en orden de preferencia:** movimiento de cámara, match cut, zoom-through y barrido con blur de 6 F o menos. Nunca fundidos de más de 8 F.
- **Velo sobre video:** todo texto sobre video o 3D con detalle lleva `.cn-scrim-top` o `.cn-scrim-bottom` detrás.
- **Frame 0 = portada:** el título del gancho ya está puesto en el primer frame (6 palabras o menos, 96–120 px). Debe leerse a 360 px de ancho y sin sonido.
- Cada escena después del gancho empieza visible (whip-in o `CINE.enter`) y termina visible (whip-out o `CINE.exit`).

## Personaje guía (opcional)
La plantilla no trae personaje. `callout.html` y `cta.html` tienen un hueco vacío: `<div class="cn-guia cn-rim-r" id="co-guia"></div>`.
- **Con personaje:** pega ahí tu SVG o `<img>`.
- **Sin personaje:** borra el div y su `.cn-cshadow`. Mientras el div esté vacío, ni el hueco ni la sombra se ven.

Reglas:
- **Solo en momentos clave**, unas 4–8 escenas por episodio: el gancho, el fallo, la revelación, tu línea personal y el CTA. Nunca en todas las escenas.
- **Tamaño:** 270–420 px de ancho, con los pies en y ≤ 1130, dentro de la banda segura.
- **Contraluz:** pon `.cn-rim-r` o `.cn-rim-l` en el lado que mira al objeto. Es un borde `frio` que integra un personaje plano al mundo oscuro.
- **Sombra:** el `.cn-cshadow` va bajo sus pies, para que quede parado *en* la escena y no flotando.

## Subtítulos
Hay un solo host sobre todo el video, por encima del viñeteado y del grano (`z-index: 50`). `compositions/captions.html` lo genera `python -m tools.captions --project videos/EP --schedule … --total …` y nunca se edita a mano.
- **Modo y límites:** la herramienta toma el modo del episodio (`script.json`) y en cine aplica grupos más cortos (4 palabras y 22 caracteres como máximo).
- **Estilo:** fuente, tamaño, color y resaltado salen de tus `subtitulos` en `series/estilo.yaml`. La palabra activa usa tu `acento`, el mismo color que `--cn-calido`.

## Capa de B-roll (TOMA `broll` / `mix`)
Los clips viven en `assets/broll/<nombre>.mp4`. Los consigue y les aplica la corrección de color `python -m tools.broll` (stock, local o generado; los generados son de pago y necesitan tu aprobación). Nunca uses filtros CSS sobre el video. En la escena:
```html
<div class="clip cn-stage" id="sNN-stage" data-start="0" data-duration="2.4" data-track-index="1">
  <div class="cn-stage" id="sNN-plate">                     <!-- envoltura sin tiempo: el empuje de cámara va aquí -->
    <video id="sNN-broll" class="clip cn-broll" src="assets/broll/pasillo.mp4" data-start="0" data-duration="2.4"
           data-track-index="0" muted playsinline></video>
  </div>
  <div class="cn-scrim-top"></div>                           <!-- velo detrás de cualquier texto sobre video -->
  …callout / título…
</div>
```
Reglas del `<video>`:
- **Tiempo:** el `data-start`/`data-duration` va en el `<video>` mismo, nunca en su envoltura.
- **Atributos:**
  - siempre `muted`: la música y los efectos van en `<audio>` aparte;
  - sin `play()`/`pause()` y sin `crossorigin`;
  - `object-fit: cover` (ya viene en `.cn-broll`);
  - la ruta empieza con `assets/…`, sin barra inicial.
- **Movimiento:** empuja la cámara con `CINE.push(tl, "#sNN-plate", 0, dur, 1.05)` y sostén cada clip 1.2–3 s.
- **Gancho con video:** si el gancho es B-roll en el frame 0, agrega `poster="assets/broll/<nombre>_f0.jpg"` (ver el comentario en `hook.html`).
- **Imágenes generadas con IA:** si el clip o la imagen fotorrealista se hizo con IA, marca la publicación con la etiqueta de contenido IA de la plataforma.

## Final en loop (`cta.html`)
El CTA dibuja el mundo del gancho (`SHOT_HOOK.build`) en su propio canvas:
- **Cámara:** durante el CTA deriva entre dos poses amplias. En los últimos 0.5 s, `CINE3D.lerpPose(deriva, hookPath.at(0), k)` lleva `k = ease.inOut` sobre `[DUR-0.5, DUR-1F]`, así que el último frame usa exactamente la pose del frame 0.
- **Paquetes:** corren en tiempo de mundo `w = t - (DUR - 1F)`. En el último frame `w = 0`, igual que en el frame 0 del gancho.
- **Capas:** la capa del CTA sale en 6 F, el oscurecido se levanta y el `.cn-hook-title` compartido vuelve a su lugar 2 F antes del final.
- **Resultado:** el último frame se ve igual al primero, así que la repetición no tiene costura. `tools.qa_render` compara ambos frames en modo cine.
- **Aviso esperado:** `check` avisa `line_unread` sobre ese título. Es lo esperado: continúa en el frame 0 al repetirse.

## Bloques del registro de HyperFrames
Se revisaron `exploded-stack`, `camera-dolly-zoom`, `zoom-through-transition` y `product-turntable` con `catalog`/`add`. Ninguno viene montado: son demos 1920×1080 de tema claro que cargan three desde un CDN.
- **Patrones reutilizados:**
  - De `exploded-stack`: el reloj por proxy de GSAP, `buildReady` y las líneas guía proyectadas con redondeo a píxel entero (de ahí `CINE3D.drive`, `CINE3D.project` y la línea del callout).
  - De `product-turntable`: el entorno PMREM oscuro y la sombra de contacto horneada (de ahí el estudio de `stage()` y `CINE3D.shadow`).
- **Disponibles cuando un episodio los necesite** (`HF add <nombre>`): `camera-dolly-zoom` (d·tan(fov/2)=constante) y `zoom-through-transition`.

## Depuración
- **Guía de banda segura:** `data-guide="on"` en `<html>`. Nunca la publiques encendida.
- **Sin grano:** `data-grain="off"`.
- **Comandos:** `HF check --safe-zone reels` · `HF snapshot --at …` · `HF render --quality draft`.
- **Rendimiento:** con WebGL por hardware el render es rápido. Si cae a SwiftShader (`--no-browser-gpu`, CI, Docker), espera varias veces más lento y mantén las mallas simples.
