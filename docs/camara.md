# Con tu cámara: tú en el video

Escenai también edita videos donde sales tú. Te grabas con el celular y Claude hace el resto: elige las mejores tomas, quita silencios y errores, limpia el sonido, empareja el color, te recorta del fondo para poner gráficos **detrás** de ti y arma los subtítulos con los tiempos reales de tu voz.

## Qué se queda en tu computador y qué sale

Tu video y tu audio se procesan **en tu computador**: no se suben a ningún lado, y git los ignora, igual que la lista de todo lo que dijiste entre tomas. Esto es lo que sí sale:

- **Lo que dijiste y cuadros sueltos, a Claude.** Para editar y revisar, Claude lee el texto de tus tomas y mira imágenes quietas del video, donde se ve tu cara. El texto lo necesita para trabajar. Las imágenes no: si no quieres que las vea, dile *"no abras imágenes donde salgo yo"* y revisa tú los cuadros.
- **Datos de uso, a Google.** MediaPipe, el programa que encuentra tu cara en `picture` y `check`, manda datos de rendimiento y de uso. Según Google, [nunca imágenes](https://goo.gle/mediapipe-privacy). No trae un botón para apagarlo. Si no quieres mandarlos, corre tú esos dos pasos con el internet apagado: después de la primera vez, que descarga los modelos, funcionan igual.
- **Datos de uso, a HyperFrames.** El programa que arma y revisa el video manda estadísticas de uso. Se apagan una sola vez con `npx -y hyperframes telemetry disable`.
- **El guion terminado, a GitHub, solo si tú lo subes.** Las palabras del video final y sus tiempos (`lines.json`, `words.txt`, `audio_meta.json`, `captions.json`) sí quedan guardados en git. Si subes tu copia a un repositorio público, cualquiera las puede leer.

## Instalar (una sola vez)

```
python3 tools/setup.py --camara
```

En Windows: `python tools/setup.py --camara`. O dile a Claude: *"instala lo de la cámara"*. La primera vez que lo uses descarga el modelo que entiende tu voz (528 MB).

| Tu computador | Qué obtienes |
|---|---|
| Mac con chip Apple y macOS 15 o más nuevo | Todo, con la mejor calidad: usa el aislamiento de voz y el recorte de personas de Apple |
| Windows, Linux | Lo mismo, y el recorte de la persona es más lento y menos fino en el pelo |
| Mac con macOS 14 o anterior, o con chip Intel | Solo tomas, corte, voz (con un filtro más sencillo) y filmar páginas web. El color, el recorte y la revisión final no: el programa que encuentra tu cara no funciona en esos Mac, así que ahí **no se termina el video** |

## Cómo grabarte

- **Vertical, del pecho hacia arriba, con aire sobre la cabeza.** Ese aire es donde van los títulos.
- **iPhone:** 4K a 24 o 30 cuadros, **HDR apagado** (si se te olvida, el corte convierte los colores) y "Bloquear exposición" (deja el dedo sobre tu cara hasta que diga AE/AF).
- **Deja la cámara grabando.** Si te equivocas, haz una pausa y repite **la frase completa**: el programa encuentra todas las tomas y propone la mejor.
- **Puedes decir "corte"** para marcar que lo anterior no sirve.
- Luz de frente (una ventana). El fondo con color distinto al de tu pelo se recorta mejor.

## El camino

1. **Tomas.** `python -m tools.footage takes VIDEO --project videos/EP` escucha la grabación (si son varios videos, dale **la carpeta**: los une en el orden en que los grabaste), la compara con tu guion y escribe `takes.md` para que lo leas. Lo que dijiste distinto al guion queda marcado: tú decides cuál va.
2. **Corte.** `python -m tools.footage cut --project videos/EP` corta al cuadro exacto y limpia la voz.
3. **Imagen.** `python -m tools.footage picture --project videos/EP` empareja luz y color. Con `--person` además te recorta y hace el fondo oscuro, para dibujar detrás de ti.
4. **Escenas.** `python -m tools.footage scenes --project videos/EP` crea una página por escena con tus colores y tus fuentes (`series/estilo.yaml`). Si vas a mostrar una página web, fílmala antes de este paso (más abajo) y agrega `--screens s02=inicio`.
5. **Subtítulos.** `python -m tools.captions … --phrases` parte las líneas donde las partiría una persona. Con `--bottom 410 s02=700` bajan para no taparte la boca, y en la escena 2, donde hay una pantalla arriba, quedan en su lugar.
6. **Revisión.** `python -m tools.footage check output/EP/final_v1.mp4 --project videos/EP` revisa que se entienda cada palabra, que la música no tape la voz, que ningún subtítulo tape tu boca y que no haya cuadros en blanco.

No tienes que memorizar nada: `/make-video` corre estos pasos y se detiene donde necesita tu sí.

**Tu piel se queda como es.** El color corrige el tinte de la luz (la lámpara amarilla, el cielo azul), nunca aclara ni oscurece a nadie.

**Nombres que escribe mal** (marcas, tu apellido): agrégalos en `config.yaml` → `footage: glossary: [...]`.

## Mostrar una página web o tu app

Grabar la pantalla deja tirones y letras borrosas. `tools.screen` filma la página **cuadro por cuadro**, nítida al acercarse, y guarda el camino del mouse para dibujarlo aparte. Escribes el recorrido en un archivo `videos/EP/screens/demo.yaml`:

```yaml
url: https://ejemplo.com
size: [640, 600]        # tamaño de celular: la letra se lee en el Reel
scale: 3                # cuánto se puede acercar sin perder nitidez
fps: 30                 # los mismos cuadros que tu cámara: 24 si grabas a 24
hide: ["#ventas"]       # lo que nunca se dibuja, tampoco en las páginas que se abran. Solo selectores CSS
never: [contraseña, proveedor]   # si alguna de estas palabras aparece, deja de filmar
shots:
  inicio:
    - { wait: 1 }
    - { move: "#comprar", seconds: 1 }
    - { click: "#comprar" }
    - { wait: 2 }
```

```
python -m tools.screen videos/EP/screens/demo.yaml --project videos/EP --stills
python -m tools.footage scenes --project videos/EP --screens s02=inicio
```

- Las tomas que empiezan con `_` pasan sin cámara: sirven para llegar a la parte que quieres mostrar.
- **Antes de publicar mira cada pantalla.** `never` lee textos, campos de formularios e iframes, pero no lo que está dentro de imágenes o videos. Si algo de `hide` no se puede ocultar, deja de filmar y te dice por qué; si nunca apareció, te avisa para que revises cómo lo escribiste. Nada de datos de clientes, llaves ni precios de proveedores.
- Si un botón queda más abajo de lo que se ve, primero baja con `- { scroll: 600 }`.
- La pantalla toma la forma de tu `size`. Los GIF van a su propio ritmo: usa un video.
- Filma solo páginas tuyas o que tengas permiso de mostrar. Usa una cuenta de prueba: no necesita tu contraseña.
- Necesita Google Chrome instalado.
