# Con tu cámara: tú en el video

Escenai también edita videos donde sales tú. Te grabas con el celular y Claude hace el resto: elige las mejores tomas, quita silencios y errores, limpia el sonido, empareja el color, te recorta del fondo para poner gráficos **detrás** de ti y arma los subtítulos con los tiempos reales de tu voz.

Todo pasa **en tu computador**. Tu video, tu cara y tu voz no se suben a ningún lado, y git ignora esas carpetas.

## Instalar (una sola vez)

```
python3 tools/setup.py --camara
```

En Windows: `python tools/setup.py --camara`. O dile a Claude: *"instala lo de la cámara"*. La primera vez que lo uses descarga el modelo que entiende tu voz (528 MB).

| Tu computador | Qué obtienes |
|---|---|
| Mac con chip Apple y macOS 15 o más nuevo | Todo, con la mejor calidad: usa el aislamiento de voz y el recorte de personas de Apple |
| Mac con chip Apple y macOS 14 o anterior | Igual, pero la voz se limpia con un filtro más sencillo: graba en un lugar tranquilo |
| Windows, Linux | Lo mismo, y el recorte de la persona es más lento y menos fino en el pelo |
| Mac con chip Intel | Tomas, corte, voz y pantallas. El color, el recorte y la revisión final no: falta un paquete para estos Mac |

## Cómo grabarte

- **Vertical, del pecho hacia arriba, con aire sobre la cabeza.** Ese aire es donde van los títulos.
- **iPhone:** 4K a 24 o 30 cuadros, **HDR apagado** y "Bloquear exposición" (deja el dedo sobre tu cara hasta que diga AE/AF).
- **Deja la cámara grabando.** Si te equivocas, haz una pausa y repite **la frase completa**: el programa encuentra todas las tomas y propone la mejor.
- **Puedes decir "corte"** para marcar que lo anterior no sirve.
- Luz de frente (una ventana). El fondo con color distinto al de tu pelo se recorta mejor.

## El camino

1. **Tomas.** `python -m tools.footage takes VIDEO --project videos/EP` escucha la grabación, la compara con tu guion y escribe `takes.md` para que lo leas. Lo que dijiste distinto al guion queda marcado: tú decides cuál va.
2. **Corte.** `python -m tools.footage cut --project videos/EP` corta al cuadro exacto y limpia la voz.
3. **Imagen.** `python -m tools.footage picture --project videos/EP` empareja luz y color. Con `--person` además te recorta; con `--places noche` hace el fondo oscuro para dibujar detrás de ti.
4. **Escenas.** `python -m tools.footage scenes --project videos/EP` crea una página por escena con tus colores y tus fuentes (`series/estilo.yaml`).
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
hide: ["#ventas"]       # lo que nunca se dibuja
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
- **Antes de publicar mira cada pantalla.** `hide` y `never` ayudan, pero `never` no lee texto dentro de imágenes o videos. Nada de datos de clientes, llaves ni precios de proveedores.
- Filma solo páginas tuyas o que tengas permiso de mostrar. Usa una cuenta de prueba: no necesita tu contraseña.
- Necesita Google Chrome instalado.
